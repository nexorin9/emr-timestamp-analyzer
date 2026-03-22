"""特征工程模块 - 将病历分析结果转化为机器学习特征向量"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple
import numpy as np
import pandas as pd

from ..analyzers.interval_analyzer import IntervalResult
from ..analyzers.duration_analyzer import DurationResult
from ..analyzers.sequence_analyzer import SequenceResult
from ..analyzers.time_distribution_analyzer import TimeDistributionResult


@dataclass
class FeatureVector:
    """单份病历的特征向量"""
    record_id: Any
    features: np.ndarray
    feature_names: List[str]
    raw_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FeatureMatrix:
    """特征矩阵"""
    vectors: List[FeatureVector]
    matrix: np.ndarray  # shape: (n_samples, n_features)
    feature_names: List[str]
    record_ids: List[Any]


class FeatureEngineering:
    """特征工程类

    将各分析器的结果转化为统一的特征向量，用于机器学习异常检测。

    特征维度：
    1. 时间间隔特征 (interval_*)
    2. 书写时长特征 (duration_*)
    3. 操作序列特征 (sequence_*)
    4. 时间分布特征 (distribution_*)
    """

    # 标准特征名称列表（按顺序）
    FEATURE_NAMES = [
        # 时间间隔特征
        "interval_min",
        "interval_max",
        "interval_avg",
        "interval_std",
        "interval_short_ratio",
        "interval_long_ratio",
        "interval_short_count",
        "interval_long_count",
        # 书写时长特征
        "duration_total",
        "duration_log",
        "duration_per_op",
        "duration_is_short",
        "duration_is_short_baseline",
        "char_count",
        "writing_speed",
        "writing_speed_log",
        # 操作序列特征
        "op_total",
        "op_rapid_ratio",
        "op_rapid_count",
        "op_consecutive_groups",
        "op_max_consecutive",
        "op_repeated_patterns",
        "op_position_change_ratio",
        # 时间分布特征
        "dist_night_ratio",
        "dist_weekend_ratio",
        "dist_night_count",
        "dist_weekend_count",
        "dist_early_morning_ratio",
        "dist_working_hours_ratio",
        "dist_total_ops",
        # 综合特征
        "total_anomaly_score_rule",
    ]

    def __init__(
        self,
        interval_result: Optional[IntervalResult] = None,
        duration_result: Optional[DurationResult] = None,
        sequence_result: Optional[SequenceResult] = None,
        distribution_result: Optional[TimeDistributionResult] = None,
    ):
        """
        初始化特征工程

        Args:
            interval_result: 时间间隔分析结果
            duration_result: 书写时长分析结果
            sequence_result: 操作序列分析结果
            distribution_result: 时间分布分析结果
        """
        self.interval_result = interval_result
        self.duration_result = duration_result
        self.sequence_result = sequence_result
        self.distribution_result = distribution_result

        # 建立 record_id -> 记录 的映射
        self._interval_map: Dict[Any, Any] = {}
        self._duration_map: Dict[Any, Any] = {}
        self._sequence_map: Dict[Any, Any] = {}
        self._distribution_map: Dict[Any, Any] = {}

        if interval_result:
            for r in interval_result.records:
                self._interval_map[r.record_id] = r
        if duration_result:
            for r in duration_result.records:
                self._duration_map[r.record_id] = r
        if sequence_result:
            for r in sequence_result.records:
                self._sequence_map[r.record_id] = r
        if distribution_result:
            for r in distribution_result.records:
                self._distribution_map[r.record_id] = r

        # 获取所有 record_id 的并集
        self._all_record_ids = set()
        self._all_record_ids.update(self._interval_map.keys())
        self._all_record_ids.update(self._duration_map.keys())
        self._all_record_ids.update(self._sequence_map.keys())
        self._all_record_ids.update(self._distribution_map.keys())

    def build_feature_matrix(self) -> FeatureMatrix:
        """
        构建特征矩阵

        Returns:
            FeatureMatrix: 包含所有特征向量的矩阵
        """
        vectors = []
        matrix = []
        record_ids = []

        for record_id in sorted(self._all_record_ids, key=str):
            vec = self._build_feature_vector(record_id)
            vectors.append(vec)
            matrix.append(vec.features)
            record_ids.append(record_id)

        # 确保矩阵是 2D 的，即使为空也有正确的列数
        if matrix:
            matrix_array = np.array(matrix)
        else:
            matrix_array = np.zeros((0, len(self.FEATURE_NAMES)))

        return FeatureMatrix(
            vectors=vectors,
            matrix=matrix_array,
            feature_names=self.FEATURE_NAMES,
            record_ids=record_ids,
        )

    def _build_feature_vector(self, record_id: Any) -> FeatureVector:
        """
        为单份病历构建特征向量

        Args:
            record_id: 病历记录ID

        Returns:
            FeatureVector: 特征向量
        """
        # 初始化特征值（使用 NaN 表示缺失）
        feature_values = {name: np.nan for name in self.FEATURE_NAMES}
        raw_data = {}

        # 1. 时间间隔特征
        interval_record = self._interval_map.get(record_id)
        if interval_record:
            raw_data["interval"] = {
                "min_interval": interval_record.min_interval,
                "max_interval": interval_record.max_interval,
                "avg_interval": interval_record.avg_interval,
                "short_interval_count": interval_record.short_interval_count,
                "long_interval_count": interval_record.long_interval_count,
                "anomaly_score": interval_record.anomaly_score,
            }

            n = len(interval_record.intervals) + 1 if interval_record.intervals else 1
            feature_values["interval_min"] = interval_record.min_interval
            feature_values["interval_max"] = interval_record.max_interval
            feature_values["interval_avg"] = interval_record.avg_interval
            feature_values["interval_std"] = np.std(interval_record.intervals) if interval_record.intervals else 0.0
            feature_values["interval_short_ratio"] = interval_record.short_interval_count / n if n > 0 else 0.0
            feature_values["interval_long_ratio"] = interval_record.long_interval_count / n if n > 0 else 0.0
            feature_values["interval_short_count"] = interval_record.short_interval_count
            feature_values["interval_long_count"] = interval_record.long_interval_count

        # 2. 书写时长特征
        duration_record = self._duration_map.get(record_id)
        if duration_record:
            raw_data["duration"] = {
                "total_duration": duration_record.total_duration,
                "is_too_short": duration_record.is_too_short,
                "is_too_short_baseline": duration_record.is_too_short_baseline,
                "char_count": duration_record.char_count,
                "writing_speed": duration_record.writing_speed,
                "anomaly_score": duration_record.anomaly_score,
            }

            total_dur = duration_record.total_duration
            feature_values["duration_total"] = total_dur
            feature_values["duration_log"] = np.log1p(total_dur) if total_dur > 0 else 0.0
            n_ops = len(interval_record.intervals) + 1 if interval_record and interval_record.intervals else 1
            feature_values["duration_per_op"] = total_dur / n_ops if n_ops > 0 else total_dur
            feature_values["duration_is_short"] = 1.0 if duration_record.is_too_short else 0.0
            feature_values["duration_is_short_baseline"] = 1.0 if duration_record.is_too_short_baseline else 0.0
            feature_values["char_count"] = duration_record.char_count if duration_record.char_count else 0.0
            feature_values["writing_speed"] = duration_record.writing_speed if duration_record.writing_speed else 0.0
            feature_values["writing_speed_log"] = np.log1p(duration_record.writing_speed) if duration_record.writing_speed else 0.0

        # 3. 操作序列特征
        sequence_record = self._sequence_map.get(record_id)
        if sequence_record:
            raw_data["sequence"] = {
                "total_operations": sequence_record.total_operations,
                "rapid_save_count": sequence_record.rapid_save_count,
                "rapid_save_ratio": sequence_record.rapid_save_ratio,
                "consecutive_rapid_groups": sequence_record.consecutive_rapid_groups,
                "max_consecutive_rapid": sequence_record.max_consecutive_rapid,
                "repeated_pattern_count": sequence_record.repeated_pattern_count,
                "position_change_ratio": sequence_record.position_change_ratio,
                "anomaly_score": sequence_record.anomaly_score,
            }

            total_ops = max(sequence_record.total_operations, 1)
            feature_values["op_total"] = total_ops
            feature_values["op_rapid_ratio"] = sequence_record.rapid_save_ratio
            feature_values["op_rapid_count"] = sequence_record.rapid_save_count
            feature_values["op_consecutive_groups"] = sequence_record.consecutive_rapid_groups
            feature_values["op_max_consecutive"] = sequence_record.max_consecutive_rapid
            feature_values["op_repeated_patterns"] = sequence_record.repeated_pattern_count
            feature_values["op_position_change_ratio"] = sequence_record.position_change_ratio

        # 4. 时间分布特征
        dist_record = self._distribution_map.get(record_id)
        if dist_record:
            raw_data["distribution"] = {
                "night_count": dist_record.night_count,
                "weekend_count": dist_record.weekend_count,
                "night_ratio": dist_record.night_ratio,
                "weekend_ratio": dist_record.weekend_ratio,
                "total_operations": dist_record.total_operations,
                "anomaly_score": dist_record.anomaly_score,
            }

            total_ops_dist = max(dist_record.total_operations, 1)
            feature_values["dist_night_ratio"] = dist_record.night_ratio
            feature_values["dist_weekend_ratio"] = dist_record.weekend_ratio
            feature_values["dist_night_count"] = dist_record.night_count
            feature_values["dist_weekend_count"] = dist_record.weekend_count
            feature_values["dist_early_morning_ratio"] = dist_record.early_morning_count / total_ops_dist
            feature_values["dist_working_hours_ratio"] = dist_record.working_hours_count / total_ops_dist
            feature_values["dist_total_ops"] = dist_record.total_operations

        # 5. 综合特征（基于规则的总分）
        rule_scores = []
        if interval_record:
            rule_scores.append(interval_record.anomaly_score)
        if duration_record:
            rule_scores.append(duration_record.anomaly_score)
        if sequence_record:
            rule_scores.append(sequence_record.anomaly_score)
        if dist_record:
            rule_scores.append(dist_record.anomaly_score)

        feature_values["total_anomaly_score_rule"] = np.mean(rule_scores) if rule_scores else 0.0

        # 转换为有序的特征向量
        features = np.array([feature_values[name] for name in self.FEATURE_NAMES])

        return FeatureVector(
            record_id=record_id,
            features=features,
            feature_names=self.FEATURE_NAMES,
            raw_data=raw_data,
        )

    def get_feature_dataframe(self) -> pd.DataFrame:
        """
        获取特征矩阵的 DataFrame 格式

        Returns:
            DataFrame: 特征矩阵
        """
        fm = self.build_feature_matrix()
        df = pd.DataFrame(fm.matrix, columns=fm.feature_names)
        df.insert(0, "record_id", fm.record_ids)
        return df

    @staticmethod
    def normalize_features(
        matrix: np.ndarray,
        method: str = "standard"
    ) -> Tuple[np.ndarray, Any]:
        """
        标准化特征矩阵

        Args:
            matrix: 原始特征矩阵
            method: 标准化方法，"standard"（Z-score）或 "minmax"

        Returns:
            (标准化后的矩阵, 标准化器)
        """
        from sklearn.preprocessing import StandardScaler, MinMaxScaler

        if method == "standard":
            scaler = StandardScaler()
        elif method == "minmax":
            scaler = MinMaxScaler()
        else:
            raise ValueError(f"Unknown normalization method: {method}")

        # 处理 NaN 值：先用列均值填充
        matrix_filled = np.where(np.isnan(matrix), np.nanmean(matrix, axis=0), matrix)
        matrix_normalized = scaler.fit_transform(matrix_filled)

        return matrix_normalized, scaler

    @staticmethod
    def handle_missing_values(
        matrix: np.ndarray,
        strategy: str = "mean"
    ) -> np.ndarray:
        """
        处理特征矩阵中的缺失值

        Args:
            matrix: 特征矩阵
            strategy: 填充策略，"mean"、"median" 或 "zero"

        Returns:
            填充后的矩阵
        """
        if strategy == "mean":
            fill_value = np.nanmean(matrix, axis=0)
        elif strategy == "median":
            fill_value = np.nanmedian(matrix, axis=0)
        elif strategy == "zero":
            fill_value = 0.0
        else:
            raise ValueError(f"Unknown fill strategy: {strategy}")

        # 将填充值转换为与 matrix 相同的形状
        fill_value = np.where(np.isnan(fill_value), 0.0, fill_value)
        matrix_filled = np.where(np.isnan(matrix), fill_value, matrix)

        return matrix_filled
