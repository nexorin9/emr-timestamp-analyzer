"""综合异常评分引擎 - 整合各维度分析结果，计算综合异常分数"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum

import pandas as pd
import numpy as np

from ..config import config


class AnomalyLevel(Enum):
    """异常级别"""
    NORMAL = "normal"
    SUSPECTED = "suspected"
    HIGHLY_SUSPECTED = "highly_suspected"


@dataclass
class DimensionScore:
    """单维度分数"""
    dimension: str                           # 维度名称
    score: float                            # 原始分数 0-1
    weight: float                           # 权重
    weighted_score: float                   # 加权分数
    label: str                              # 维度标签描述
    details: Dict[str, Any] = field(default_factory=dict)  # 详细分数项


@dataclass
class RecordAnomalyReport:
    """单份病历的异常报告"""
    record_id: Any
    # 综合分数
    overall_score: float                    # 综合异常分数 0-1
    anomaly_level: AnomalyLevel             # 异常级别
    # 各维度分数
    interval_score: Optional[DimensionScore] = None
    duration_score: Optional[DimensionScore] = None
    sequence_score: Optional[DimensionScore] = None
    distribution_score: Optional[DimensionScore] = None
    # 辅助信息
    is_suspicious: bool = False             # 是否可疑
    primary_factors: List[str] = field(default_factory=list)  # 主要可疑因素
    details: Dict[str, Any] = field(default_factory=dict)     # 其他详细信息
    # 来自各分析器的原始记录引用
    interval_record: Any = None
    duration_record: Any = None
    sequence_record: Any = None
    distribution_record: Any = None


@dataclass
class ScorerResult:
    """综合评分结果"""
    reports: List[RecordAnomalyReport]      # 每份病历的异常报告
    overall_anomaly_score: float            # 整体异常分数（所有病历平均）
    dimension_summary: Dict[str, Dict[str, float]]  # 各维度分数统计
    level_distribution: Dict[str, int]      # 各异常级别分布
    summary: Dict[str, Any]                 # 汇总信息
    weights_used: Dict[str, float]          # 使用的权重


class AnomalyScorer:
    """综合异常评分引擎

    整合多维度分析结果，计算综合异常分数：
    - 时间间隔分析分数
    - 书写时长分析分数
    - 操作序列分析分数
    - 时间分布分析分数

    支持自定义权重和阈值配置。
    """

    def __init__(
        self,
        df: pd.DataFrame,
        weights: Optional[Dict[str, float]] = None,
        thresholds: Optional[Dict[str, float]] = None,
        record_id_column: Optional[str] = None,
        # 各分析器结果（可选，如果已分析则传入避免重复计算）
        interval_result: Any = None,
        duration_result: Any = None,
        sequence_result: Any = None,
        distribution_result: Any = None,
    ):
        """
        初始化综合评分引擎

        Args:
            df: 包含时间戳数据的 DataFrame
            weights: 各维度权重字典，默认使用配置中的权重
            thresholds: 异常阈值字典，默认使用配置中的阈值
            record_id_column: 病历记录ID列名（用于分组）
            interval_result: IntervalResult 实例（可选）
            duration_result: DurationResult 实例（可选）
            sequence_result: SequenceResult 实例（可选）
            distribution_result: TimeDistributionResult 实例（可选）
        """
        self.df = df.copy()
        self.record_id_column = record_id_column

        # 加载权重
        default_weights = config.DEFAULT_WEIGHTS
        self.weights = weights or {
            "interval": default_weights.get("interval", 0.25),
            "duration": default_weights.get("duration", 0.25),
            "sequence": default_weights.get("sequence", 0.25),
            "distribution": default_weights.get("distribution", 0.25),
        }

        # 加载阈值
        self.thresholds = thresholds or {
            "normal": config.ANOMALY_THRESHOLDS.get("normal", 0.3),
            "suspected": config.ANOMALY_THRESHOLDS.get("suspected", 0.6),
        }

        # 存储各分析器结果
        self.interval_result = interval_result
        self.duration_result = duration_result
        self.sequence_result = sequence_result
        self.distribution_result = distribution_result

    def score(self) -> ScorerResult:
        """
        执行综合评分

        Returns:
            ScorerResult: 综合评分结果
        """
        # 收集各维度分数
        interval_scores = self._collect_interval_scores()
        duration_scores = self._collect_duration_scores()
        sequence_scores = self._collect_sequence_scores()
        distribution_scores = self._collect_distribution_scores()

        # 获取所有记录ID
        all_record_ids = self._get_all_record_ids(
            interval_scores, duration_scores,
            sequence_scores, distribution_scores
        )

        # 生成每份病历的异常报告
        reports = []
        for record_id in all_record_ids:
            report = self._create_report(
                record_id,
                interval_scores.get(record_id),
                duration_scores.get(record_id),
                sequence_scores.get(record_id),
                distribution_scores.get(record_id)
            )
            reports.append(report)

        # 计算整体分数和分布
        overall_score = np.mean([r.overall_score for r in reports]) if reports else 0.0

        dimension_summary = self._compute_dimension_summary(
            interval_scores, duration_scores,
            sequence_scores, distribution_scores
        )

        level_distribution = self._compute_level_distribution(reports)

        summary = self._create_summary(reports, overall_score, dimension_summary)

        return ScorerResult(
            reports=reports,
            overall_anomaly_score=round(overall_score, 4),
            dimension_summary=dimension_summary,
            level_distribution=level_distribution,
            summary=summary,
            weights_used=self.weights.copy()
        )

    def _collect_interval_scores(self) -> Dict[Any, DimensionScore]:
        """收集时间间隔分数"""
        scores = {}
        if self.interval_result is None:
            return scores

        for record in self.interval_result.records:
            dim_score = DimensionScore(
                dimension="interval",
                score=record.anomaly_score,
                weight=self.weights.get("interval", 0.25),
                weighted_score=record.anomaly_score * self.weights.get("interval", 0.25),
                label="时间间隔异常",
                details={
                    "min_interval": record.min_interval,
                    "max_interval": record.max_interval,
                    "avg_interval": record.avg_interval,
                    "short_interval_count": record.short_interval_count,
                    "long_interval_count": record.long_interval_count,
                }
            )
            scores[record.record_id] = dim_score

        return scores

    def _collect_duration_scores(self) -> Dict[Any, DimensionScore]:
        """收集书写时长分数"""
        scores = {}
        if self.duration_result is None:
            return scores

        for record in self.duration_result.records:
            dim_score = DimensionScore(
                dimension="duration",
                score=record.anomaly_score,
                weight=self.weights.get("duration", 0.25),
                weighted_score=record.anomaly_score * self.weights.get("duration", 0.25),
                label="书写时长异常",
                details={
                    "total_duration": record.total_duration,
                    "duration_formatted": record.duration_formatted,
                    "is_too_short": record.is_too_short,
                    "is_too_short_baseline": record.is_too_short_baseline,
                    "char_count": record.char_count,
                    "writing_speed": record.writing_speed,
                }
            )
            scores[record.record_id] = dim_score

        return scores

    def _collect_sequence_scores(self) -> Dict[Any, DimensionScore]:
        """收集操作序列分数"""
        scores = {}
        if self.sequence_result is None:
            return scores

        for record in self.sequence_result.records:
            dim_score = DimensionScore(
                dimension="sequence",
                score=record.anomaly_score,
                weight=self.weights.get("sequence", 0.25),
                weighted_score=record.anomaly_score * self.weights.get("sequence", 0.25),
                label="操作序列异常",
                details={
                    "rapid_save_count": record.rapid_save_count,
                    "rapid_save_ratio": record.rapid_save_ratio,
                    "consecutive_rapid_groups": record.consecutive_rapid_groups,
                    "repeated_pattern_count": record.repeated_pattern_count,
                    "position_change_ratio": record.position_change_ratio,
                }
            )
            scores[record.record_id] = dim_score

        return scores

    def _collect_distribution_scores(self) -> Dict[Any, DimensionScore]:
        """收集时间分布分数"""
        scores = {}
        if self.distribution_result is None:
            return scores

        for record in self.distribution_result.records:
            dim_score = DimensionScore(
                dimension="distribution",
                score=record.anomaly_score,
                weight=self.weights.get("distribution", 0.25),
                weighted_score=record.anomaly_score * self.weights.get("distribution", 0.25),
                label="时间分布异常",
                details={
                    "night_count": record.night_count,
                    "night_ratio": record.night_ratio,
                    "weekend_count": record.weekend_count,
                    "weekend_ratio": record.weekend_ratio,
                    "is_night_anomaly": record.is_night_anomaly,
                    "is_weekend_anomaly": record.is_weekend_anomaly,
                }
            )
            scores[record.record_id] = dim_score

        return scores

    def _get_all_record_ids(
        self,
        interval_scores: Dict,
        duration_scores: Dict,
        sequence_scores: Dict,
        distribution_scores: Dict
    ) -> List[Any]:
        """获取所有记录ID的并集"""
        all_ids = set()
        all_ids.update(interval_scores.keys())
        all_ids.update(duration_scores.keys())
        all_ids.update(sequence_scores.keys())
        all_ids.update(distribution_scores.keys())

        # 如果为空，尝试从 df 中获取
        if not all_ids and self.record_id_column and self.record_id_column in self.df.columns:
            all_ids = self.df[self.record_id_column].unique().tolist()
        elif not all_ids:
            # 假设是单记录模式
            all_ids = ["single_record"]

        return list(all_ids)

    def _create_report(
        self,
        record_id: Any,
        interval_score: Optional[DimensionScore],
        duration_score: Optional[DimensionScore],
        sequence_score: Optional[DimensionScore],
        distribution_score: Optional[DimensionScore]
    ) -> RecordAnomalyReport:
        """为单份病历创建异常报告"""

        # 计算加权总分
        total_weighted_score = 0.0
        total_weight = 0.0
        available_dimensions = []

        dimension_scores_list = [
            interval_score, duration_score,
            sequence_score, distribution_score
        ]

        for ds in dimension_scores_list:
            if ds is not None:
                total_weighted_score += ds.weighted_score
                total_weight += ds.weight
                available_dimensions.append(ds.dimension)

        # 归一化（如果权重不完整）
        if total_weight > 0:
            overall_score = total_weighted_score / total_weight
        else:
            overall_score = 0.0

        # 确定异常级别
        if overall_score >= self.thresholds["suspected"]:
            anomaly_level = AnomalyLevel.HIGHLY_SUSPECTED
        elif overall_score >= self.thresholds["normal"]:
            anomaly_level = AnomalyLevel.SUSPECTED
        else:
            anomaly_level = AnomalyLevel.NORMAL

        # 分析可疑因素
        primary_factors = []
        is_suspicious = overall_score >= self.thresholds["normal"]

        if interval_score and interval_score.score >= self.thresholds["suspected"]:
            primary_factors.append("时间间隔异常（可能存在快速编辑或长时间中断）")
        elif interval_score and interval_score.score >= self.thresholds["normal"]:
            primary_factors.append("时间间隔存在轻微异常")

        if duration_score and duration_score.score >= self.thresholds["suspected"]:
            primary_factors.append("书写时长异常（可能存在后补病历）")
        elif duration_score and duration_score.score >= self.thresholds["normal"]:
            primary_factors.append("书写时长存在轻微异常")

        if sequence_score and sequence_score.score >= self.thresholds["suspected"]:
            primary_factors.append("操作序列异常（可能存在复制粘贴）")
        elif sequence_score and sequence_score.score >= self.thresholds["normal"]:
            primary_factors.append("操作序列存在轻微异常")

        if distribution_score and distribution_score.score >= self.thresholds["suspected"]:
            primary_factors.append("时间分布异常（可能在非工作时间书写）")
        elif distribution_score and distribution_score.score >= self.thresholds["normal"]:
            primary_factors.append("时间分布存在轻微异常")

        # 收集原始记录引用
        interval_record = None
        duration_record = None
        sequence_record = None
        distribution_record = None

        if self.interval_result:
            for r in self.interval_result.records:
                if r.record_id == record_id:
                    interval_record = r
                    break

        if self.duration_result:
            for r in self.duration_result.records:
                if r.record_id == record_id:
                    duration_record = r
                    break

        if self.sequence_result:
            for r in self.sequence_result.records:
                if r.record_id == record_id:
                    sequence_record = r
                    break

        if self.distribution_result:
            for r in self.distribution_result.records:
                if r.record_id == record_id:
                    distribution_record = r
                    break

        # 详细信息
        details = {
            "dimensions_analyzed": available_dimensions,
            "total_weight_used": round(total_weight, 4),
            "total_weighted_score": round(total_weighted_score, 4),
        }

        return RecordAnomalyReport(
            record_id=record_id,
            overall_score=round(overall_score, 4),
            anomaly_level=anomaly_level,
            interval_score=interval_score,
            duration_score=duration_score,
            sequence_score=sequence_score,
            distribution_score=distribution_score,
            is_suspicious=is_suspicious,
            primary_factors=primary_factors,
            details=details,
            interval_record=interval_record,
            duration_record=duration_record,
            sequence_record=sequence_record,
            distribution_record=distribution_record,
        )

    def _compute_dimension_summary(
        self,
        interval_scores: Dict,
        duration_scores: Dict,
        sequence_scores: Dict,
        distribution_scores: Dict
    ) -> Dict[str, Dict[str, float]]:
        """计算各维度分数统计"""
        summary = {}

        for dim_name, scores_dict in [
            ("interval", interval_scores),
            ("duration", duration_scores),
            ("sequence", sequence_scores),
            ("distribution", distribution_scores),
        ]:
            if not scores_dict:
                continue

            scores = [s.score for s in scores_dict.values()]
            weighted_scores = [s.weighted_score for s in scores_dict.values()]

            summary[dim_name] = {
                "count": len(scores),
                "mean_score": round(np.mean(scores), 4),
                "max_score": round(max(scores), 4),
                "min_score": round(min(scores), 4),
                "mean_weighted_score": round(np.mean(weighted_scores), 4),
                "weight": self.weights.get(dim_name, 0.25),
            }

        return summary

    def _compute_level_distribution(
        self,
        reports: List[RecordAnomalyReport]
    ) -> Dict[str, int]:
        """计算异常级别分布"""
        distribution = {
            "normal": 0,
            "suspected": 0,
            "highly_suspected": 0,
        }

        for report in reports:
            if report.anomaly_level == AnomalyLevel.NORMAL:
                distribution["normal"] += 1
            elif report.anomaly_level == AnomalyLevel.SUSPECTED:
                distribution["suspected"] += 1
            else:
                distribution["highly_suspected"] += 1

        return distribution

    def _create_summary(
        self,
        reports: List[RecordAnomalyReport],
        overall_score: float,
        dimension_summary: Dict
    ) -> Dict[str, Any]:
        """创建汇总信息"""
        total = len(reports)
        suspicious_count = sum(1 for r in reports if r.is_suspicious)
        highly_suspected_count = sum(
            1 for r in reports
            if r.anomaly_level == AnomalyLevel.HIGHLY_SUSPECTED
        )

        # 统计各维度高度可疑的记录数
        interval_high = sum(
            1 for r in reports
            if r.interval_score and r.interval_score.score >= self.thresholds["suspected"]
        )
        duration_high = sum(
            1 for r in reports
            if r.duration_score and r.duration_score.score >= self.thresholds["suspected"]
        )
        sequence_high = sum(
            1 for r in reports
            if r.sequence_score and r.sequence_score.score >= self.thresholds["suspected"]
        )
        distribution_high = sum(
            1 for r in reports
            if r.distribution_score and r.distribution_score.score >= self.thresholds["suspected"]
        )

        summary = {
            "total_records": total,
            "suspicious_count": suspicious_count,
            "suspicious_ratio": round(suspicious_count / total, 4) if total > 0 else 0,
            "highly_suspected_count": highly_suspected_count,
            "overall_anomaly_score": round(overall_score, 4),
            "dimension_high_suspicion_counts": {
                "interval": interval_high,
                "duration": duration_high,
                "sequence": sequence_high,
                "distribution": distribution_high,
            },
            "thresholds_used": self.thresholds.copy(),
            "weights_used": self.weights.copy(),
        }

        return summary

    def get_anomaly_reports(
        self,
        level: Optional[AnomalyLevel] = None,
        min_score: Optional[float] = None
    ) -> List[RecordAnomalyReport]:
        """
        获取异常报告列表

        Args:
            level: 异常级别过滤（可选）
            min_score: 最低分数过滤（可选）

        Returns:
            符合条件的报告列表
        """
        result = self.score()
        filtered = result.reports

        if level is not None:
            filtered = [r for r in filtered if r.anomaly_level == level]

        if min_score is not None:
            filtered = [r for r in filtered if r.overall_score >= min_score]

        return filtered

    def to_dataframe(self) -> pd.DataFrame:
        """
        将评分结果转换为 DataFrame

        Returns:
            结果 DataFrame
        """
        result = self.score()

        data = []
        for report in result.reports:
            row = {
                "record_id": report.record_id,
                "overall_score": report.overall_score,
                "anomaly_level": report.anomaly_level.value,
                "is_suspicious": report.is_suspicious,
            }

            # 添加各维度分数
            if report.interval_score:
                row["interval_score"] = report.interval_score.score
                row["interval_weighted"] = report.interval_score.weighted_score
            else:
                row["interval_score"] = None
                row["interval_weighted"] = None

            if report.duration_score:
                row["duration_score"] = report.duration_score.score
                row["duration_weighted"] = report.duration_score.weighted_score
            else:
                row["duration_score"] = None
                row["duration_weighted"] = None

            if report.sequence_score:
                row["sequence_score"] = report.sequence_score.score
                row["sequence_weighted"] = report.sequence_score.weighted_score
            else:
                row["sequence_score"] = None
                row["sequence_weighted"] = None

            if report.distribution_score:
                row["distribution_score"] = report.distribution_score.score
                row["distribution_weighted"] = report.distribution_score.weighted_score
            else:
                row["distribution_score"] = None
                row["distribution_weighted"] = None

            # 添加可疑因素
            row["primary_factors"] = "; ".join(report.primary_factors) if report.primary_factors else ""

            data.append(row)

        return pd.DataFrame(data)

    def get_summary_report(self) -> Dict[str, Any]:
        """
        获取汇总报告

        Returns:
            汇总报告字典
        """
        result = self.score()

        return {
            "overall_anomaly_score": result.overall_anomaly_score,
            "total_records": len(result.reports),
            "level_distribution": result.level_distribution,
            "suspicious_records": [
                {
                    "record_id": r.record_id,
                    "score": r.overall_score,
                    "level": r.anomaly_level.value,
                    "factors": r.primary_factors
                }
                for r in result.reports
                if r.is_suspicious
            ],
            "dimension_summary": result.dimension_summary,
            "weights_used": result.weights_used,
        }
