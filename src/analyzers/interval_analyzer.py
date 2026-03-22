"""时间间隔分析器 - 分析相邻编辑操作之间的时间间隔"""

from dataclasses import dataclass
from typing import Optional, List, Tuple, Dict, Any
from enum import Enum

import pandas as pd
import numpy as np

from ..config import config
from ..utils import detect_timestamp_column


class AnomalyLevel(Enum):
    """异常级别"""
    NORMAL = "normal"
    SUSPECTED = "suspected"
    HIGHLY_SUSPECTED = "highly_suspected"


@dataclass
class IntervalRecord:
    """单条记录的时间间隔信息"""
    record_id: Any
    intervals: List[float]  # 相邻间隔列表（秒）
    min_interval: float      # 最小间隔
    max_interval: float      # 最大间隔
    avg_interval: float      # 平均间隔
    short_interval_count: int  # 异常短间隔次数
    long_interval_count: int   # 异常长间隔次数
    anomaly_score: float    # 异常分数 0-1


@dataclass
class IntervalResult:
    """时间间隔分析结果"""
    records: List[IntervalRecord]
    overall_anomaly_score: float
    summary: Dict[str, Any]


class IntervalAnalyzer:
    """时间间隔分析器

    分析病历编辑操作的时间间隔分布，识别异常模式：
    - 异常短的间隔（<30秒）：可能表示快速复制粘贴
    - 异常长的间隔（>7天）：表示长期未编辑后突然提交
    """

    def __init__(
        self,
        df: pd.DataFrame,
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        min_interval_threshold: float = None,
        max_interval_threshold: float = None,
    ):
        """
        初始化时间间隔分析器

        Args:
            df: 包含时间戳数据的 DataFrame
            timestamp_column: 时间戳列名（可选，自动检测）
            record_id_column: 病历记录ID列名（可选，用于分组）
            min_interval_threshold: 最小间隔阈值（秒），低于此值视为异常短
            max_interval_threshold: 最大间隔阈值（秒），高于此值视为异常长
        """
        self.df = df.copy()
        self.timestamp_column = timestamp_column or detect_timestamp_column(df)
        self.record_id_column = record_id_column

        # 设置阈值
        thresholds = config.DEFAULT_THRESHOLDS
        self.min_interval_threshold = min_interval_threshold or thresholds.get(
            "interval_min", 30
        )
        self.max_interval_threshold = max_interval_threshold or thresholds.get(
            "interval_max", 604800  # 7天
        )

        # 确保时间戳列是 datetime 类型并排序
        if self.timestamp_column and self.timestamp_column in self.df.columns:
            self.df[self.timestamp_column] = pd.to_datetime(
                self.df[self.timestamp_column], errors="coerce"
            )
            self.df = self.df.sort_values(self.timestamp_column)

    def analyze(self) -> IntervalResult:
        """
        执行时间间隔分析

        Returns:
            IntervalResult: 分析结果
        """
        if self.record_id_column and self.record_id_column in self.df.columns:
            # 按记录ID分组分析
            return self._analyze_grouped()
        else:
            # 全局分析（单份病历）
            return self._analyze_single()

    def _analyze_single(self) -> IntervalResult:
        """分析单份病历（无record_id分组）"""
        ts_col = self.timestamp_column
        if ts_col is None or ts_col not in self.df.columns:
            return IntervalResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": "时间戳列无效"}
            )

        timestamps = self.df[ts_col].dropna().sort_values()
        intervals = self._calculate_intervals(timestamps)

        record = self._create_interval_record(
            record_id="single_record",
            intervals=intervals
        )

        overall_score = record.anomaly_score

        return IntervalResult(
            records=[record],
            overall_anomaly_score=overall_score,
            summary=self._create_summary([record])
        )

    def _analyze_grouped(self) -> IntervalResult:
        """按记录ID分组分析"""
        ts_col = self.timestamp_column
        id_col = self.record_id_column

        if ts_col is None or id_col is None:
            return IntervalResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": "时间戳列或记录ID列无效"}
            )

        # 检查列是否存在
        if ts_col not in self.df.columns:
            return IntervalResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": f"时间戳列 '{ts_col}' 不存在"}
            )

        if id_col not in self.df.columns:
            return IntervalResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": f"记录ID列 '{id_col}' 不存在"}
            )

        records = []
        grouped = self.df.groupby(id_col, sort=False)

        for record_id, group in grouped:
            # 按时间排序
            timestamps = group[ts_col].dropna().sort_values()
            if len(timestamps) < 2:
                # 单条记录无法计算间隔
                records.append(IntervalRecord(
                    record_id=record_id,
                    intervals=[],
                    min_interval=0.0,
                    max_interval=0.0,
                    avg_interval=0.0,
                    short_interval_count=0,
                    long_interval_count=0,
                    anomaly_score=0.0
                ))
                continue

            intervals = self._calculate_intervals(timestamps)
            record = self._create_interval_record(record_id, intervals)
            records.append(record)

        # 计算整体异常分数（加权平均）
        if records:
            overall_score = np.mean([r.anomaly_score for r in records])
        else:
            overall_score = 0.0

        return IntervalResult(
            records=records,
            overall_anomaly_score=overall_score,
            summary=self._create_summary(records)
        )

    def _calculate_intervals(self, timestamps: pd.Series) -> List[float]:
        """
        计算相邻时间戳之间的间隔（秒）

        Args:
            timestamps: 已排序的时间戳 Series

        Returns:
            间隔列表（秒）
        """
        if len(timestamps) < 2:
            return []

        # 计算差值（转为秒）
        diffs = timestamps.diff().dropna()
        intervals = (diffs / pd.Timedelta(seconds=1)).tolist()

        return intervals

    def _create_interval_record(
        self,
        record_id: Any,
        intervals: List[float]
    ) -> IntervalRecord:
        """
        创建间隔记录并计算异常分数

        Args:
            record_id: 记录ID
            intervals: 间隔列表

        Returns:
            IntervalRecord
        """
        if not intervals:
            return IntervalRecord(
                record_id=record_id,
                intervals=[],
                min_interval=0.0,
                max_interval=0.0,
                avg_interval=0.0,
                short_interval_count=0,
                long_interval_count=0,
                anomaly_score=0.0
            )

        min_interval = min(intervals)
        max_interval = max(intervals)
        avg_interval = np.mean(intervals)

        # 统计异常间隔次数
        short_count = sum(1 for i in intervals if i < self.min_interval_threshold)
        long_count = sum(1 for i in intervals if i > self.max_interval_threshold)

        # 计算异常分数
        anomaly_score = self._calculate_anomaly_score(
            intervals,
            short_count,
            long_count
        )

        return IntervalRecord(
            record_id=record_id,
            intervals=intervals,
            min_interval=min_interval,
            max_interval=max_interval,
            avg_interval=avg_interval,
            short_interval_count=short_count,
            long_interval_count=long_count,
            anomaly_score=anomaly_score
        )

    def _calculate_anomaly_score(
        self,
        intervals: List[float],
        short_count: int,
        long_count: int
    ) -> float:
        """
        计算异常分数

        分数计算考虑：
        1. 异常短间隔的比例
        2. 异常长间隔的比例
        3. 极端值的存在

        Returns:
            异常分数 0-1
        """
        if not intervals:
            return 0.0

        n = len(intervals)
        total_count = short_count + long_count

        # 基础分数：异常间隔占比
        base_score = total_count / n

        # 惩罚项：极端异常值
        penalty = 0.0

        # 极端短的间隔（<5秒）
        extreme_short = sum(1 for i in intervals if i < 5)
        if extreme_short > 0:
            penalty += (extreme_short / n) * 0.3

        # 极端长的间隔（>30天）
        extreme_long = sum(1 for i in intervals if i > 2592000)
        if extreme_long > 0:
            penalty += (extreme_long / n) * 0.3

        # 组合分数
        score = min(1.0, base_score + penalty)

        return round(score, 4)

    def _create_summary(self, records: List[IntervalRecord]) -> Dict[str, Any]:
        """
        创建分析摘要

        Args:
            records: 间隔记录列表

        Returns:
            摘要字典
        """
        if not records:
            return {"total_records": 0}

        total = len(records)
        scores = [r.anomaly_score for r in records]

        # 统计各异常级别的记录数
        normal_count = sum(1 for s in scores if s < config.ANOMALY_THRESHOLDS["normal"])
        suspected_count = sum(
            1 for s in scores
            if config.ANOMALY_THRESHOLDS["normal"] <= s < config.ANOMALY_THRESHOLDS["suspected"]
        )
        highly_suspected_count = sum(
            1 for s in scores if s >= config.ANOMALY_THRESHOLDS["suspected"]
        )

        # 所有间隔统计
        all_intervals = []
        for r in records:
            all_intervals.extend(r.intervals)

        summary = {
            "total_records": total,
            "overall_avg_score": round(np.mean(scores), 4),
            "overall_max_score": round(max(scores), 4),
            "normal_count": normal_count,
            "suspected_count": suspected_count,
            "highly_suspected_count": highly_suspected_count,
            "min_interval_threshold": self.min_interval_threshold,
            "max_interval_threshold": self.max_interval_threshold,
        }

        if all_intervals:
            summary.update({
                "global_min_interval": round(min(all_intervals), 2),
                "global_max_interval": round(max(all_intervals), 2),
                "global_avg_interval": round(np.mean(all_intervals), 2),
            })

        return summary

    def get_anomaly_records(
        self,
        threshold: float = None
    ) -> List[IntervalRecord]:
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

    def get_records_by_level(
        self,
        level: AnomalyLevel
    ) -> List[IntervalRecord]:
        """
        按异常级别获取记录

        Args:
            level: 异常级别

        Returns:
            该级别的记录列表
        """
        result = self.analyze()
        thresholds = config.ANOMALY_THRESHOLDS

        if level == AnomalyLevel.NORMAL:
            return [r for r in result.records if r.anomaly_score < thresholds["normal"]]
        elif level == AnomalyLevel.SUSPECTED:
            return [
                r for r in result.records
                if thresholds["normal"] <= r.anomaly_score < thresholds["suspected"]
            ]
        else:  # HIGHLY_SUSPECTED
            return [r for r in result.records if r.anomaly_score >= thresholds["suspected"]]

    def to_dataframe(self) -> pd.DataFrame:
        """
        将分析结果转换为 DataFrame

        Returns:
            结果 DataFrame
        """
        result = self.analyze()

        data = []
        for record in result.records:
            data.append({
                "record_id": record.record_id,
                "anomaly_score": record.anomaly_score,
                "min_interval": record.min_interval,
                "max_interval": record.max_interval,
                "avg_interval": record.avg_interval,
                "short_interval_count": record.short_interval_count,
                "long_interval_count": record.long_interval_count,
                "total_intervals": len(record.intervals),
            })

        return pd.DataFrame(data)