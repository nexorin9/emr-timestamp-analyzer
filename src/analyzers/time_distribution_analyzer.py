"""时间分布异常检测器 - 分析病历书写时间是否符合正常工作时间分布"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

import pandas as pd
import numpy as np

from ..config import config
from ..utils import detect_timestamp_column


@dataclass
class TimeDistributionRecord:
    """单份病历的时间分布信息"""
    record_id: Any
    # 时间段分布
    night_count: int          # 深夜操作次数（22:00-06:00）
    early_morning_count: int  # 凌晨操作次数（06:00-08:00）
    working_hours_count: int   # 工作时间操作次数（08:00-18:00）
    evening_count: int        # 晚间操作次数（18:00-22:00）
    # 周末/工作日
    weekend_count: int        # 周末操作次数
    workday_count: int        # 工作日操作次数
    # 统计
    total_operations: int     # 总操作次数
    night_ratio: float        # 深夜操作比例
    weekend_ratio: float      # 周末操作比例
    # 异常检测结果
    is_night_anomaly: bool    # 深夜异常
    is_weekend_anomaly: bool  # 周末异常
    anomaly_score: float      # 异常分数 0-1
    # 各时段详细分布
    hour_distribution: Dict[int, int] = field(default_factory=dict)  # 小时 -> 次数


@dataclass
class TimeDistributionResult:
    """时间分布分析结果"""
    records: List[TimeDistributionRecord]
    overall_anomaly_score: float
    global_hour_distribution: Dict[int, int]  # 全局小时分布
    global_day_distribution: Dict[str, int]    # 全局星期分布
    department_baseline: Dict[str, Any]        # 科室基线
    summary: Dict[str, Any]


class TimeDistributionAnalyzer:
    """时间分布异常检测器

    分析病历书写时间是否符合正常工作时间分布，识别异常模式：
    - 深夜（22:00-06:00）大量书写：疑似后补病历
    - 凌晨（06:00-08:00）大量书写：作息异常
    - 周末/节假日书写比例异常：与正常工作模式不符
    - 小时分布与科室基线对比：发现个性化异常
    """

    # 夜间时段定义（22:00-06:00）
    NIGHT_START = 22
    NIGHT_END = 6

    # 凌晨时段定义（06:00-08:00）
    EARLY_MORNING_START = 6
    EARLY_MORNING_END = 8

    # 工作时段定义（08:00-18:00）
    WORK_START = 8
    WORK_END = 18

    # 晚间时段定义（18:00-22:00）
    EVENING_START = 18
    EVENING_END = 22

    # 各类科室的基线工作时间分布（小时 -> 期望比例）
    DEPARTMENT_BASELINES = {
        "急诊": {
            "working_hours_ratio": 0.3,  # 急诊科夜间工作比例高
            "weekend_ratio": 0.25,
            "night_tolerance": 0.4,
            "description": "急诊科夜间工作比例较高"
        },
        "ICU": {
            "working_hours_ratio": 0.35,
            "weekend_ratio": 0.25,
            "night_tolerance": 0.45,
            "description": "ICU 夜间工作比例高"
        },
        "内科": {
            "working_hours_ratio": 0.7,
            "weekend_ratio": 0.1,
            "night_tolerance": 0.1,
            "description": "内科以白天工作为主"
        },
        "外科": {
            "working_hours_ratio": 0.65,
            "weekend_ratio": 0.12,
            "night_tolerance": 0.15,
            "description": "外科手术可能影响时间分布"
        },
        "儿科": {
            "working_hours_ratio": 0.6,
            "weekend_ratio": 0.15,
            "night_tolerance": 0.2,
            "description": "儿科夜间急诊比例较高"
        },
        "妇产科": {
            "working_hours_ratio": 0.55,
            "weekend_ratio": 0.18,
            "night_tolerance": 0.25,
            "description": "妇产科分娩不受时间限制"
        },
        "default": {
            "working_hours_ratio": 0.7,
            "weekend_ratio": 0.1,
            "night_tolerance": 0.15,
            "description": "默认基线（以白天工作为主）"
        }
    }

    def __init__(
        self,
        df: pd.DataFrame,
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        department_column: Optional[str] = None,
        night_ratio_threshold: float = None,
        weekend_ratio_threshold: float = None,
    ):
        """
        初始化时间分布分析器

        Args:
            df: 包含时间戳数据的 DataFrame
            timestamp_column: 时间戳列名（可选，自动检测）
            record_id_column: 病历记录ID列名（可选，用于分组）
            department_column: 科室列名（可选，用于个性化基线对比）
            night_ratio_threshold: 深夜操作比例阈值，超过此值视为异常
            weekend_ratio_threshold: 周末操作比例阈值，超过此值视为异常
        """
        self.df = df.copy()
        self.timestamp_column = timestamp_column or detect_timestamp_column(df)
        self.record_id_column = record_id_column
        self.department_column = department_column

        # 设置阈值
        thresholds = config.DEFAULT_THRESHOLDS
        self.night_ratio_threshold = night_ratio_threshold or thresholds.get(
            "night_ratio", 0.2
        )
        self.weekend_ratio_threshold = weekend_ratio_threshold or thresholds.get(
            "weekend_ratio", 0.2
        )

        # 确保时间戳列是 datetime 类型
        if self.timestamp_column and self.timestamp_column in self.df.columns:
            self.df[self.timestamp_column] = pd.to_datetime(
                self.df[self.timestamp_column], errors="coerce"
            )
            self.df = self.df.sort_values(self.timestamp_column)

            # 提取辅助列
            self.df["_hour"] = self.df[self.timestamp_column].dt.hour
            self.df["_dayofweek"] = self.df[self.timestamp_column].dt.dayofweek

    def analyze(self) -> TimeDistributionResult:
        """
        执行时间分布分析

        Returns:
            TimeDistributionResult: 分析结果
        """
        if self.record_id_column and self.record_id_column in self.df.columns:
            return self._analyze_grouped()
        else:
            return self._analyze_single()

    def _analyze_single(self) -> TimeDistributionResult:
        """分析单份病历（无record_id分组）"""
        ts_col = self.timestamp_column
        if ts_col is None or ts_col not in self.df.columns:
            return TimeDistributionResult(
                records=[],
                overall_anomaly_score=0.0,
                global_hour_distribution={},
                global_day_distribution={},
                department_baseline={},
                summary={"error": "时间戳列无效"}
            )

        timestamps = self.df[ts_col].dropna()
        if len(timestamps) == 0:
            return TimeDistributionResult(
                records=[],
                overall_anomaly_score=0.0,
                global_hour_distribution={},
                global_day_distribution={},
                department_baseline={},
                summary={"total_records": 0}
            )

        record = self._create_distribution_record(
            record_id="single_record",
            group=self.df
        )

        global_hour_dist = self._compute_global_hour_distribution()
        global_day_dist = self._compute_global_day_distribution()
        dept_baseline = self._get_department_baseline()

        return TimeDistributionResult(
            records=[record],
            overall_anomaly_score=record.anomaly_score,
            global_hour_distribution=global_hour_dist,
            global_day_distribution=global_day_dist,
            department_baseline=dept_baseline,
            summary=self._create_summary([record])
        )

    def _analyze_grouped(self) -> TimeDistributionResult:
        """按记录ID分组分析"""
        ts_col = self.timestamp_column
        id_col = self.record_id_column

        if ts_col is None or id_col is None:
            return TimeDistributionResult(
                records=[],
                overall_anomaly_score=0.0,
                global_hour_distribution={},
                global_day_distribution={},
                department_baseline={},
                summary={"error": "时间戳列或记录ID列无效"}
            )

        if ts_col not in self.df.columns:
            return TimeDistributionResult(
                records=[],
                overall_anomaly_score=0.0,
                global_hour_distribution={},
                global_day_distribution={},
                department_baseline={},
                summary={"error": f"时间戳列 '{ts_col}' 不存在"}
            )

        if id_col not in self.df.columns:
            return TimeDistributionResult(
                records=[],
                overall_anomaly_score=0.0,
                global_hour_distribution={},
                global_day_distribution={},
                department_baseline={},
                summary={"error": f"记录ID列 '{id_col}' 不存在"}
            )

        records = []
        grouped = self.df.groupby(id_col, sort=False)

        for record_id, group in grouped:
            record = self._create_distribution_record(record_id, group)
            records.append(record)

        # 计算整体异常分数（加权平均）
        if records:
            overall_score = np.mean([r.anomaly_score for r in records])
        else:
            overall_score = 0.0

        global_hour_dist = self._compute_global_hour_distribution()
        global_day_dist = self._compute_global_day_distribution()
        dept_baseline = self._get_department_baseline()

        return TimeDistributionResult(
            records=records,
            overall_anomaly_score=round(overall_score, 4),
            global_hour_distribution=global_hour_dist,
            global_day_distribution=global_day_dist,
            department_baseline=dept_baseline,
            summary=self._create_summary(records)
        )

    def _create_distribution_record(
        self,
        record_id: Any,
        group: pd.DataFrame
    ) -> TimeDistributionRecord:
        """创建时间分布记录并计算异常分数"""
        ts_col = self.timestamp_column

        if ts_col not in group.columns:
            return TimeDistributionRecord(
                record_id=record_id,
                night_count=0,
                early_morning_count=0,
                working_hours_count=0,
                evening_count=0,
                weekend_count=0,
                workday_count=0,
                total_operations=0,
                night_ratio=0.0,
                weekend_ratio=0.0,
                is_night_anomaly=False,
                is_weekend_anomaly=False,
                anomaly_score=0.0,
                hour_distribution={}
            )

        timestamps = group[ts_col].dropna()
        total = len(timestamps)

        if total == 0:
            return TimeDistributionRecord(
                record_id=record_id,
                night_count=0,
                early_morning_count=0,
                working_hours_count=0,
                evening_count=0,
                weekend_count=0,
                workday_count=0,
                total_operations=0,
                night_ratio=0.0,
                weekend_ratio=0.0,
                is_night_anomaly=False,
                is_weekend_anomaly=False,
                anomaly_score=0.0,
                hour_distribution={}
            )

        # 提取小时和星期
        hours = timestamps.dt.hour
        dayofweek = timestamps.dt.dayofweek  # 0=周一，5=周六，6=周日

        # 统计各时段操作次数
        night_count = self._count_night_operations(hours)
        early_morning_count = self._count_early_morning_operations(hours)
        working_hours_count = self._count_working_hours_operations(hours)
        evening_count = self._count_evening_operations(hours)

        # 统计周末/工作日
        weekend_count = sum(1 for d in dayofweek if d >= 5)  # 周六、周日
        workday_count = total - weekend_count

        # 计算比例
        night_ratio = night_count / total
        weekend_ratio = weekend_count / total

        # 小时分布
        hour_distribution = {}
        for h in range(24):
            hour_distribution[h] = int(sum(1 for hour in hours if hour == h))

        # 异常检测
        is_night_anomaly = night_ratio > self.night_ratio_threshold
        is_weekend_anomaly = weekend_ratio > self.weekend_ratio_threshold

        # 计算异常分数
        anomaly_score = self._calculate_anomaly_score(
            night_ratio=night_ratio,
            weekend_ratio=weekend_ratio,
            total_operations=total,
            night_count=night_count,
            weekend_count=weekend_count,
        )

        return TimeDistributionRecord(
            record_id=record_id,
            night_count=night_count,
            early_morning_count=early_morning_count,
            working_hours_count=working_hours_count,
            evening_count=evening_count,
            weekend_count=weekend_count,
            workday_count=workday_count,
            total_operations=total,
            night_ratio=round(night_ratio, 4),
            weekend_ratio=round(weekend_ratio, 4),
            is_night_anomaly=is_night_anomaly,
            is_weekend_anomaly=is_weekend_anomaly,
            anomaly_score=round(anomaly_score, 4),
            hour_distribution=hour_distribution
        )

    def _count_night_operations(self, hours: pd.Series) -> int:
        """统计夜间操作次数（22:00-06:00）"""
        return sum(1 for h in hours if h >= self.NIGHT_START or h < self.NIGHT_END)

    def _count_early_morning_operations(self, hours: pd.Series) -> int:
        """统计凌晨操作次数（06:00-08:00）"""
        return sum(1 for h in hours if self.EARLY_MORNING_START <= h < self.EARLY_MORNING_END)

    def _count_working_hours_operations(self, hours: pd.Series) -> int:
        """统计工作时间操作次数（08:00-18:00）"""
        return sum(1 for h in hours if self.WORK_START <= h < self.WORK_END)

    def _count_evening_operations(self, hours: pd.Series) -> int:
        """统计晚间操作次数（18:00-22:00）"""
        return sum(1 for h in hours if self.EVENING_START <= h < self.EVENING_END)

    def _calculate_anomaly_score(
        self,
        night_ratio: float,
        weekend_ratio: float,
        total_operations: int,
        night_count: int,
        weekend_count: int,
    ) -> float:
        """
        计算异常分数

        分数计算考虑：
        1. 深夜操作比例（权重最高）
        2. 周末操作比例
        3. 绝对次数（次数多更可信）
        4. 极端情况加成

        Returns:
            异常分数 0-1
        """
        score = 0.0

        # 1. 深夜操作比例惩罚（主要指标）
        if night_ratio > 0:
            if night_ratio > 0.8:
                score += 0.6
            elif night_ratio > 0.5:
                score += 0.45
            elif night_ratio > 0.3:
                score += 0.3
            elif night_ratio > 0.2:
                score += 0.2
            elif night_ratio > 0.1:
                score += 0.1
            elif night_ratio > 0.05:
                score += 0.05

        # 2. 深夜操作次数加成（次数越多越可疑）
        if night_count >= 10:
            score += 0.15
        elif night_count >= 5:
            score += 0.1
        elif night_count >= 3:
            score += 0.05

        # 3. 周末操作比例惩罚
        if weekend_ratio > 0:
            if weekend_ratio > 0.6:
                score += 0.3
            elif weekend_ratio > 0.4:
                score += 0.2
            elif weekend_ratio > 0.3:
                score += 0.15
            elif weekend_ratio > 0.2:
                score += 0.1
            elif weekend_ratio > 0.1:
                score += 0.05

        # 4. 周末操作次数加成
        if weekend_count >= 15:
            score += 0.1
        elif weekend_count >= 8:
            score += 0.05

        # 5. 纯夜间+周末（高度可疑）
        if night_ratio > 0.5 and weekend_ratio > 0.3:
            score += 0.2

        # 6. 总操作次数过少但夜间比例高（更可疑）
        if total_operations < 5 and night_ratio > 0.3:
            score += 0.15

        return min(1.0, score)

    def _compute_global_hour_distribution(self) -> Dict[int, int]:
        """计算全局小时分布"""
        ts_col = self.timestamp_column
        if ts_col not in self.df.columns:
            return {}

        hours = self.df[ts_col].dropna().dt.hour
        return {h: int(sum(1 for hour in hours if hour == h)) for h in range(24)}

    def _compute_global_day_distribution(self) -> Dict[str, int]:
        """计算全局星期分布"""
        ts_col = self.timestamp_column
        if ts_col not in self.df.columns:
            return {}

        day_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        dayofweek = self.df[ts_col].dropna().dt.dayofweek

        return {day_names[d]: int(sum(1 for dw in dayofweek if dw == d)) for d in range(7)}

    def _get_department_baseline(self) -> Dict[str, Any]:
        """获取科室基线"""
        if self.department_column and self.department_column in self.df.columns:
            # 尝试从数据中推断科室
            departments = self.df[self.department_column].dropna().unique()
            if len(departments) > 0:
                dept = str(departments[0])
                # 匹配科室名称
                for key in self.DEPARTMENT_BASELINES:
                    if key != "default" and key in dept:
                        baseline = self.DEPARTMENT_BASELINES[key].copy()
                        baseline["matched_department"] = key
                        return baseline

        return self.DEPARTMENT_BASELINES["default"].copy()

    def _create_summary(self, records: List[TimeDistributionRecord]) -> Dict[str, Any]:
        """创建分析摘要"""
        if not records:
            return {"total_records": 0}

        total = len(records)
        scores = [r.anomaly_score for r in records]

        normal_count = sum(1 for s in scores if s < config.ANOMALY_THRESHOLDS["normal"])
        suspected_count = sum(
            1 for s in scores
            if config.ANOMALY_THRESHOLDS["normal"] <= s < config.ANOMALY_THRESHOLDS["suspected"]
        )
        highly_suspected_count = sum(
            1 for s in scores if s >= config.ANOMALY_THRESHOLDS["suspected"]
        )

        # 汇总夜间和周末统计
        total_night = sum(r.night_count for r in records)
        total_weekend = sum(r.weekend_count for r in records)
        total_ops = sum(r.total_operations for r in records)

        summary = {
            "total_records": total,
            "overall_avg_score": round(np.mean(scores), 4),
            "overall_max_score": round(max(scores), 4),
            "normal_count": normal_count,
            "suspected_count": suspected_count,
            "highly_suspected_count": highly_suspected_count,
            "night_ratio_threshold": self.night_ratio_threshold,
            "weekend_ratio_threshold": self.weekend_ratio_threshold,
            "total_night_operations": total_night,
            "total_weekend_operations": total_weekend,
            "total_operations": total_ops,
            "global_night_ratio": round(total_night / total_ops, 4) if total_ops > 0 else 0,
            "global_weekend_ratio": round(total_weekend / total_ops, 4) if total_ops > 0 else 0,
            "night_anomaly_count": sum(1 for r in records if r.is_night_anomaly),
            "weekend_anomaly_count": sum(1 for r in records if r.is_weekend_anomaly),
        }

        return summary

    def get_anomaly_records(
        self,
        threshold: float = None,
        night_only: bool = False,
        weekend_only: bool = False
    ) -> List[TimeDistributionRecord]:
        """
        获取异常记录

        Args:
            threshold: 异常分数阈值（默认使用配置的阈值）
            night_only: 仅返回夜间异常记录
            weekend_only: 仅返回周末异常记录

        Returns:
            异常记录列表
        """
        if threshold is None:
            threshold = config.ANOMALY_THRESHOLDS["suspected"]

        result = self.analyze()

        filtered = [r for r in result.records if r.anomaly_score >= threshold]

        if night_only:
            filtered = [r for r in filtered if r.is_night_anomaly]
        if weekend_only:
            filtered = [r for r in filtered if r.is_weekend_anomaly]

        return filtered

    def to_dataframe(self) -> pd.DataFrame:
        """
        将分析结果转换为 DataFrame

        Returns:
            结果 DataFrame
        """
        result = self.analyze()

        data = []
        for record in result.records:
            row = {
                "record_id": record.record_id,
                "anomaly_score": record.anomaly_score,
                "total_operations": record.total_operations,
                "night_count": record.night_count,
                "early_morning_count": record.early_morning_count,
                "working_hours_count": record.working_hours_count,
                "evening_count": record.evening_count,
                "weekend_count": record.weekend_count,
                "workday_count": record.workday_count,
                "night_ratio": record.night_ratio,
                "weekend_ratio": record.weekend_ratio,
                "is_night_anomaly": record.is_night_anomaly,
                "is_weekend_anomaly": record.is_weekend_anomaly,
            }
            data.append(row)

        return pd.DataFrame(data)

    def get_hour_distribution_chart_data(self) -> Dict[str, Any]:
        """
        获取小时分布图表数据（用于可视化）

        Returns:
            包含小时分布和时段统计的字典
        """
        result = self.analyze()

        return {
            "hour_distribution": result.global_hour_distribution,
            "day_distribution": result.global_day_distribution,
            "period_stats": {
                "night": sum(
                    result.global_hour_distribution.get(h, 0)
                    for h in range(self.NIGHT_START, 24)
                ) + sum(
                    result.global_hour_distribution.get(h, 0)
                    for h in range(0, self.NIGHT_END)
                ),
                "early_morning": sum(
                    result.global_hour_distribution.get(h, 0)
                    for h in range(self.EARLY_MORNING_START, self.EARLY_MORNING_END)
                ),
                "working_hours": sum(
                    result.global_hour_distribution.get(h, 0)
                    for h in range(self.WORK_START, self.WORK_END)
                ),
                "evening": sum(
                    result.global_hour_distribution.get(h, 0)
                    for h in range(self.EVENING_START, self.EVENING_END)
                ),
            },
            "department_baseline": result.department_baseline,
        }
