"""书写时长分析器 - 分析每份病历从开始编辑到提交的总时长"""

from dataclasses import dataclass
from typing import Optional, List, Dict, Any

import pandas as pd
import numpy as np

from ..config import config
from ..utils import detect_timestamp_column, format_duration, calculate_writing_speed


@dataclass
class DurationRecord:
    """单份病历的时长信息"""
    record_id: Any
    first_time: Optional[pd.Timestamp]  # 首次创建时间
    last_time: Optional[pd.Timestamp]   # 最后提交时间
    total_duration: float               # 总时长（秒）
    duration_formatted: str             # 格式化后的时长字符串
    char_count: Optional[int]          # 病历字数（如果有）
    writing_speed: Optional[float]      # 写作速度（字符/秒，如果有字数）
    is_too_short: bool                  # 是否时长过短
    is_too_short_baseline: bool        # 与基线对比是否过短
    anomaly_score: float               # 异常分数 0-1


@dataclass
class DurationResult:
    """书写时长分析结果"""
    records: List[DurationRecord]
    overall_anomaly_score: float
    baseline_stats: Dict[str, Any]      # 基线统计（同类病历时长分布）
    summary: Dict[str, Any]


class DurationAnalyzer:
    """书写时长分析器

    分析每份病历的编辑总时长，识别异常模式：
    - 异常短时长：可能表示后补病历或快速复制
    - 与同类病历基线对比：发现异常值
    - 结合字数计算写作速度：检测不合理速度
    """

    # 各类病历的参考时长基线（秒）
    # 来源：医院质控科经验值
    BASELINE_DURATIONS = {
        "入院记录": 1800,      # 30分钟
        "首次病程": 600,       # 10分钟
        "日常病程": 300,       # 5分钟
        "手术记录": 1200,      # 20分钟
        "出院记录": 900,       # 15分钟
        "死亡讨论": 1800,      # 30分钟
        "default": 600,        # 默认10分钟
    }

    # 各类病历的参考字数
    BASELINE_CHAR_COUNTS = {
        "入院记录": 2000,
        "首次病程": 500,
        "日常病程": 200,
        "手术记录": 800,
        "出院记录": 500,
        "死亡讨论": 1000,
        "default": 500,
    }

    def __init__(
        self,
        df: pd.DataFrame,
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        record_type_column: Optional[str] = None,
        char_count_column: Optional[str] = None,
        min_duration_threshold: float = None,
    ):
        """
        初始化书写时长分析器

        Args:
            df: 包含时间戳数据的 DataFrame
            timestamp_column: 时间戳列名（可选，自动检测）
            record_id_column: 病历记录ID列名（可选，用于分组）
            record_type_column: 病历类型列名（如：入院记录、手术记录等）
            char_count_column: 字数列名（可选）
            min_duration_threshold: 最小时长阈值（秒），低于此值视为异常短
        """
        self.df = df.copy()
        self.timestamp_column = timestamp_column or detect_timestamp_column(df)
        self.record_id_column = record_id_column
        self.record_type_column = record_type_column
        self.char_count_column = char_count_column

        # 设置阈值
        thresholds = config.DEFAULT_THRESHOLDS
        self.min_duration_threshold = min_duration_threshold or thresholds.get(
            "duration_min", 300
        )

        # 确保时间戳列是 datetime 类型
        if self.timestamp_column and self.timestamp_column in self.df.columns:
            self.df[self.timestamp_column] = pd.to_datetime(
                self.df[self.timestamp_column], errors="coerce"
            )
            self.df = self.df.sort_values(self.timestamp_column)

        # 字数列转换
        if self.char_count_column and self.char_count_column in self.df.columns:
            self.df[self.char_count_column] = pd.to_numeric(
                self.df[self.char_count_column], errors="coerce"
            )

    def analyze(self) -> DurationResult:
        """
        执行书写时长分析

        Returns:
            DurationResult: 分析结果
        """
        if self.record_id_column and self.record_id_column in self.df.columns:
            return self._analyze_grouped()
        else:
            return self._analyze_single()

    def _analyze_single(self) -> DurationResult:
        """分析单份病历（无record_id分组）"""
        ts_col = self.timestamp_column
        if ts_col is None or ts_col not in self.df.columns:
            return DurationResult(
                records=[],
                overall_anomaly_score=0.0,
                baseline_stats={},
                summary={"error": "时间戳列无效"}
            )

        timestamps = self.df[ts_col].dropna()
        if len(timestamps) < 2:
            record = self._create_duration_record(
                record_id="single_record",
                timestamps=pd.Series(dtype="datetime64[ns]"),
                char_count=None
            )
            return DurationResult(
                records=[record],
                overall_anomaly_score=0.0,
                baseline_stats={},
                summary={"total_records": 1}
            )

        first_time = timestamps.min()
        last_time = timestamps.max()
        record = self._create_duration_record(
            record_id="single_record",
            timestamps=timestamps,
            char_count=self._get_char_count_for_record(None)
        )

        overall_score = record.anomaly_score
        baseline_stats = self._compute_baseline_stats([record])

        return DurationResult(
            records=[record],
            overall_anomaly_score=overall_score,
            baseline_stats=baseline_stats,
            summary=self._create_summary([record])
        )

    def _analyze_grouped(self) -> DurationResult:
        """按记录ID分组分析"""
        ts_col = self.timestamp_column
        id_col = self.record_id_column

        if ts_col is None or id_col is None:
            return DurationResult(
                records=[],
                overall_anomaly_score=0.0,
                baseline_stats={},
                summary={"error": "时间戳列或记录ID列无效"}
            )

        if ts_col not in self.df.columns:
            return DurationResult(
                records=[],
                overall_anomaly_score=0.0,
                baseline_stats={},
                summary={"error": f"时间戳列 '{ts_col}' 不存在"}
            )

        if id_col not in self.df.columns:
            return DurationResult(
                records=[],
                overall_anomaly_score=0.0,
                baseline_stats={},
                summary={"error": f"记录ID列 '{id_col}' 不存在"}
            )

        records = []
        grouped = self.df.groupby(id_col, sort=False)

        for record_id, group in grouped:
            timestamps = group[ts_col].dropna().sort_values()
            if len(timestamps) < 2:
                records.append(DurationRecord(
                    record_id=record_id,
                    first_time=None,
                    last_time=None,
                    total_duration=0.0,
                    duration_formatted="0秒",
                    char_count=None,
                    writing_speed=None,
                    is_too_short=False,
                    is_too_short_baseline=False,
                    anomaly_score=0.0
                ))
                continue

            first_time = timestamps.min()
            last_time = timestamps.max()
            char_count = self._get_char_count_for_record(group)
            record = self._create_duration_record(record_id, timestamps, char_count)
            records.append(record)

        # 计算整体异常分数（加权平均）
        if records:
            overall_score = np.mean([r.anomaly_score for r in records])
        else:
            overall_score = 0.0

        baseline_stats = self._compute_baseline_stats(records)

        return DurationResult(
            records=records,
            overall_anomaly_score=round(overall_score, 4),
            baseline_stats=baseline_stats,
            summary=self._create_summary(records)
        )

    def _get_char_count_for_record(self, group: Optional[pd.DataFrame]) -> Optional[int]:
        """获取指定记录的病历字数"""
        if not self.char_count_column or self.char_count_column not in self.df.columns:
            return None

        if group is None:
            # 单记录模式，取第一行
            vals = self.df[self.char_count_column].dropna()
            return int(vals.iloc[0]) if len(vals) > 0 else None

        vals = group[self.char_count_column].dropna()
        return int(vals.iloc[0]) if len(vals) > 0 else None

    def _create_duration_record(
        self,
        record_id: Any,
        timestamps: pd.Series,
        char_count: Optional[int]
    ) -> DurationRecord:
        """创建时长记录并计算异常分数"""
        if len(timestamps) < 2:
            return DurationRecord(
                record_id=record_id,
                first_time=None,
                last_time=None,
                total_duration=0.0,
                duration_formatted="0秒",
                char_count=char_count,
                writing_speed=None,
                is_too_short=False,
                is_too_short_baseline=False,
                anomaly_score=0.0
            )

        first_time = timestamps.min()
        last_time = timestamps.max()
        total_duration = (last_time - first_time).total_seconds()
        duration_formatted = format_duration(total_duration)

        # 计算写作速度
        writing_speed = None
        if char_count and char_count > 0:
            writing_speed = calculate_writing_speed(char_count, total_duration)

        # 判断是否过短（绝对阈值）
        is_too_short = total_duration < self.min_duration_threshold

        # 与基线对比
        is_too_short_baseline = self._check_baseline_too_short(
            total_duration, char_count, record_id
        )

        # 计算异常分数
        anomaly_score = self._calculate_anomaly_score(
            total_duration, char_count, writing_speed,
            is_too_short, is_too_short_baseline
        )

        return DurationRecord(
            record_id=record_id,
            first_time=first_time,
            last_time=last_time,
            total_duration=round(total_duration, 2),
            duration_formatted=duration_formatted,
            char_count=char_count,
            writing_speed=round(writing_speed, 2) if writing_speed else None,
            is_too_short=is_too_short,
            is_too_short_baseline=is_too_short_baseline,
            anomaly_score=anomaly_score
        )

    def _check_baseline_too_short(
        self,
        duration: float,
        char_count: Optional[int],
        record_id: Any
    ) -> bool:
        """与基线对比，判断时长是否过短

        Args:
            duration: 当前病历时长（秒）
            char_count: 当前病历字数
            record_id: 记录ID（用于推断病历类型）

        Returns:
            是否比基线过短
        """
        # 尝试从record_id推断病历类型
        record_type = self._infer_record_type(record_id)
        baseline_duration = self.BASELINE_DURATIONS.get(
            record_type, self.BASELINE_DURATIONS["default"]
        )
        baseline_char_count = self.BASELINE_CHAR_COUNTS.get(
            record_type, self.BASELINE_CHAR_COUNTS["default"]
        )

        # 如果有字数，按字数比例调整基线
        if char_count and baseline_char_count:
            # 按字数比例调整期望时长
            adjusted_baseline = baseline_duration * (char_count / baseline_char_count)
            # 允许一定弹性（80%为合理下限）
            reasonable_min = adjusted_baseline * 0.8
            return duration < reasonable_min

        # 无字数时，直接与基线对比
        # 低于基线的50%视为异常
        return duration < baseline_duration * 0.5

    def _infer_record_type(self, record_id: Any) -> Optional[str]:
        """从记录ID推断病历类型

        Args:
            record_id: 记录ID

        Returns:
            病历类型字符串，未知返回 None
        """
        if record_id is None:
            return None

        rid_str = str(record_id).lower()

        # 根据关键词推断病历类型
        type_keywords = {
            "入院记录": ["入院", "admission", "adm"],
            "首次病程": ["首程", "first"],
            "日常病程": ["病程", "daily", "progress"],
            "手术记录": ["手术", "operation", "op"],
            "出院记录": ["出院", "discharge", "dc"],
            "死亡讨论": ["死亡", "death", "die"],
        }

        for record_type, keywords in type_keywords.items():
            for kw in keywords:
                if kw in rid_str:
                    return record_type

        return None

    def _calculate_anomaly_score(
        self,
        duration: float,
        char_count: Optional[int],
        writing_speed: Optional[float],
        is_too_short: bool,
        is_too_short_baseline: bool
    ) -> float:
        """
        计算异常分数

        分数计算考虑：
        1. 绝对时长过短（保证最低0.6分）
        2. 与基线对比过短（额外0.25）
        3. 写作速度异常

        Returns:
            异常分数 0-1
        """
        score = 0.0

        # 1. 绝对时长过短惩罚（保证至少0.6分）
        if is_too_short:
            ratio = duration / self.min_duration_threshold
            if ratio < 0.1:
                score += 0.7
            elif ratio < 0.3:
                score += 0.6
            elif ratio < 0.5:
                score += 0.4
            else:
                score += 0.3

        # 2. 与基线对比过短惩罚
        if is_too_short_baseline:
            score += 0.25

        # 3. 写作速度异常检测
        if writing_speed is not None:
            # 正常写作速度约为 5-20 字符/秒
            # 异常快（>50字符/秒）可能表示复制粘贴
            # 异常慢（<1字符/秒）可能是长时间停顿
            if writing_speed > 50:
                score += 0.3
            elif writing_speed > 30:
                score += 0.15
            elif writing_speed < 1:
                score += 0.1
            elif writing_speed < 2:
                score += 0.05

        # 4. 无字数但时长极短（可能有问题）
        if char_count is None and duration < 60:
            score += 0.15

        return round(min(1.0, score), 4)

    def _compute_baseline_stats(self, records: List[DurationRecord]) -> Dict[str, Any]:
        """计算基线统计数据

        Args:
            records: 时长记录列表

        Returns:
            基线统计字典
        """
        durations = [r.total_duration for r in records if r.total_duration > 0]
        if not durations:
            return {}

        char_counts = [r.char_count for r in records if r.char_count is not None]
        speeds = [r.writing_speed for r in records if r.writing_speed is not None]

        stats = {
            "count": len(durations),
            "mean_duration": round(np.mean(durations), 2),
            "median_duration": round(np.median(durations), 2),
            "std_duration": round(np.std(durations), 2),
            "min_duration": round(min(durations), 2),
            "max_duration": round(max(durations), 2),
        }

        if char_counts:
            stats["mean_char_count"] = round(np.mean(char_counts), 2)
            stats["median_char_count"] = round(np.median(char_counts), 2)

        if speeds:
            stats["mean_writing_speed"] = round(np.mean(speeds), 2)
            stats["median_writing_speed"] = round(np.median(speeds), 2)

        return stats

    def _create_summary(self, records: List[DurationRecord]) -> Dict[str, Any]:
        """创建分析摘要

        Args:
            records: 时长记录列表

        Returns:
            摘要字典
        """
        if not records:
            return {"total_records": 0}

        total = len(records)
        scores = [r.anomaly_score for r in records]
        durations = [r.total_duration for r in records]

        normal_count = sum(1 for s in scores if s < config.ANOMALY_THRESHOLDS["normal"])
        suspected_count = sum(
            1 for s in scores
            if config.ANOMALY_THRESHOLDS["normal"] <= s < config.ANOMALY_THRESHOLDS["suspected"]
        )
        highly_suspected_count = sum(
            1 for s in scores if s >= config.ANOMALY_THRESHOLDS["suspected"]
        )

        summary = {
            "total_records": total,
            "overall_avg_score": round(np.mean(scores), 4),
            "overall_max_score": round(max(scores), 4),
            "normal_count": normal_count,
            "suspected_count": suspected_count,
            "highly_suspected_count": highly_suspected_count,
            "min_duration_threshold": self.min_duration_threshold,
            "avg_duration": round(np.mean(durations), 2),
            "too_short_count": sum(1 for r in records if r.is_too_short),
            "baseline_too_short_count": sum(1 for r in records if r.is_too_short_baseline),
        }

        return summary

    def get_anomaly_records(self, threshold: float = None) -> List[DurationRecord]:
        """
        获取异常记录

        Args:
            threshold: 异常分数阈值（默认使用配置的阈值）

        Returns:
            异常记录列表
        """
        if threshold is None:
            threshold = config.ANOMALY_THRESHOLDS["suspected"]

        result = self.analyze()
        return [r for r in result.records if r.anomaly_score >= threshold]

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
                "first_time": record.first_time,
                "last_time": record.last_time,
                "total_duration": record.total_duration,
                "duration_formatted": record.duration_formatted,
                "is_too_short": record.is_too_short,
                "is_too_short_baseline": record.is_too_short_baseline,
            }
            if record.char_count is not None:
                row["char_count"] = record.char_count
            if record.writing_speed is not None:
                row["writing_speed"] = record.writing_speed
            data.append(row)

        return pd.DataFrame(data)
