"""统计异常检测模块 - 基于 Z-score 和 IQR 的统计方法进行异常检测"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Union
from enum import Enum

import numpy as np
import pandas as pd

from .feature_engineering import FeatureEngineering, FeatureMatrix


class DetectionMethod(Enum):
    """检测方法枚举"""
    ZSCORE = "zscore"
    IQR = "iqr"
    COMBINED = "combined"


@dataclass
class StatisticalAnomalyRecord:
    """单条记录的统计异常检测结果"""
    record_id: Any
    feature_vector: np.ndarray
    # Z-score 方法结果
    zscore_anomaly: bool
    zscore_scores: np.ndarray
    zscore_max_abs: float
    zscore_features_exceeding: List[int]  # 超出阈值的特征索引
    # IQR 方法结果
    iqr_anomaly: bool
    iqr_scores: np.ndarray
    iqr_features_exceeding: List[int]
    # 综合结果
    is_anomaly: bool
    combined_score: float
    anomaly_factors: List[str] = field(default_factory=list)


@dataclass
class StatisticalAnomalyResult:
    """统计异常检测结果"""
    records: List[StatisticalAnomalyRecord]
    overall_anomaly_ratio: float
    method_used: DetectionMethod
    zscore_threshold: float
    iqr_multiplier: float
    feature_names: List[str]
    summary: Dict[str, Any]


class StatisticalAnomalyDetector:
    """统计异常检测器

    提供基于统计学的异常检测方法：
    - Z-score：基于标准差的异常检测
    - IQR：基于四分位距的异常检测
    - Combined：综合两种方法的结果
    """

    DEFAULT_ZSCORE_THRESHOLD = 3.0  # Z-score 绝对值超过此值视为异常
    DEFAULT_IQR_MULTIPLIER = 1.5     # IQR 乘数，超过 Q3 + multiplier*IQR 或 Q1 - multiplier*IQR 视为异常

    def __init__(
        self,
        feature_matrix: FeatureMatrix,
        zscore_threshold: float = DEFAULT_ZSCORE_THRESHOLD,
        iqr_multiplier: float = DEFAULT_IQR_MULTIPLIER,
    ):
        """
        初始化统计异常检测器

        Args:
            feature_matrix: 特征矩阵
            zscore_threshold: Z-score 阈值（默认 3.0）
            iqr_multiplier: IQR 乘数（默认 1.5）
        """
        self.feature_matrix = feature_matrix
        self.zscore_threshold = zscore_threshold
        self.iqr_multiplier = iqr_multiplier

    def detect(
        self,
        method: Union[DetectionMethod, str] = DetectionMethod.COMBINED
    ) -> StatisticalAnomalyResult:
        """
        执行异常检测

        Args:
            method: 检测方法

        Returns:
            StatisticalAnomalyResult: 检测结果
        """
        if isinstance(method, str):
            method = DetectionMethod(method)

        matrix = self.feature_matrix.matrix
        feature_names = self.feature_matrix.feature_names
        records = []

        # 计算 Z-score
        zscore_scores = self._compute_zscore(matrix)

        # 计算 IQR
        iqr_scores = self._compute_iqr(matrix)

        anomaly_count = 0

        for i, (vec, record_id) in enumerate(zip(
            self.feature_matrix.vectors,
            self.feature_matrix.record_ids
        )):
            zscore_record = zscore_scores[i]
            iqr_record = iqr_scores[i]

            # Z-score 异常判断
            zscore_max_abs = np.max(np.abs(zscore_record))
            zscore_features_exceeding = [
                j for j, score in enumerate(zscore_record)
                if abs(score) > self.zscore_threshold and not np.isnan(score)
            ]
            zscore_anomaly = len(zscore_features_exceeding) > 0

            # IQR 异常判断
            iqr_features_exceeding = [
                j for j, score in enumerate(iqr_record)
                if score > 0 and not np.isnan(score)
            ]
            iqr_anomaly = len(iqr_features_exceeding) > 0

            # 综合判断
            if method == DetectionMethod.ZSCORE:
                is_anomaly = zscore_anomaly
                combined_score = min(1.0, zscore_max_abs / self.zscore_threshold)
            elif method == DetectionMethod.IQR:
                is_anomaly = iqr_anomaly
                combined_score = min(1.0, np.max(iqr_record) / 3.0)
            else:  # COMBINED
                is_anomaly = zscore_anomaly or iqr_anomaly
                combined_score = min(1.0, (
                    zscore_max_abs / self.zscore_threshold +
                    np.max(iqr_record) / 3.0
                ) / 2.0)

            if is_anomaly:
                anomaly_count += 1

            # 生成异常因素描述
            anomaly_factors = []
            if is_anomaly:
                if zscore_anomaly and zscore_features_exceeding:
                    for idx in zscore_features_exceeding[:3]:  # 最多3个
                        if idx < len(feature_names):
                            anomaly_factors.append(
                                f"Z-score异常: {feature_names[idx]} (z={zscore_record[idx]:.2f})"
                            )
                if iqr_anomaly and iqr_features_exceeding:
                    for idx in iqr_features_exceeding[:3]:
                        if idx < len(feature_names):
                            anomaly_factors.append(
                                f"IQR异常: {feature_names[idx]} (score={iqr_record[idx]:.2f})"
                            )

            records.append(StatisticalAnomalyRecord(
                record_id=record_id,
                feature_vector=vec.features,
                zscore_anomaly=zscore_anomaly,
                zscore_scores=zscore_record,
                zscore_max_abs=zscore_max_abs,
                zscore_features_exceeding=zscore_features_exceeding,
                iqr_anomaly=iqr_anomaly,
                iqr_scores=iqr_record,
                iqr_features_exceeding=iqr_features_exceeding,
                is_anomaly=is_anomaly,
                combined_score=combined_score,
                anomaly_factors=anomaly_factors,
            ))

        overall_ratio = anomaly_count / len(records) if records else 0.0

        summary = {
            "total_records": len(records),
            "anomaly_count": anomaly_count,
            "anomaly_ratio": overall_ratio,
            "zscore_threshold": self.zscore_threshold,
            "iqr_multiplier": self.iqr_multiplier,
        }

        return StatisticalAnomalyResult(
            records=records,
            overall_anomaly_ratio=overall_ratio,
            method_used=method,
            zscore_threshold=self.zscore_threshold,
            iqr_multiplier=self.iqr_multiplier,
            feature_names=feature_names,
            summary=summary,
        )

    def _compute_zscore(self, matrix: np.ndarray) -> np.ndarray:
        """
        计算 Z-score

        Args:
            matrix: 特征矩阵

        Returns:
            Z-score 矩阵 (n_samples, n_features)
        """
        # 处理 NaN 和常量列
        matrix_clean = FeatureEngineering.handle_missing_values(matrix, strategy="mean")
        mean = np.mean(matrix_clean, axis=0)
        std = np.std(matrix_clean, axis=0)

        # 避免除以零
        std = np.where(std == 0, 1.0, std)
        zscore = (matrix_clean - mean) / std

        return zscore

    def _compute_iqr(self, matrix: np.ndarray) -> np.ndarray:
        """
        计算 IQR 异常分数

        对于每个特征，如果值超出 [Q1 - multiplier*IQR, Q3 + multiplier*IQR]，
        则计算其偏离程度作为异常分数。

        Args:
            matrix: 特征矩阵

        Returns:
            IQR 异常分数矩阵 (n_samples, n_features)
        """
        # 处理 NaN
        matrix_clean = FeatureEngineering.handle_missing_values(matrix, strategy="median")

        q1 = np.percentile(matrix_clean, 25, axis=0)
        q3 = np.percentile(matrix_clean, 75, axis=0)
        iqr = q3 - q1

        # 避免 IQR 为零
        iqr = np.where(iqr == 0, 1.0, iqr)

        # 计算上下界
        lower_bound = q1 - self.iqr_multiplier * iqr
        upper_bound = q3 + self.iqr_multiplier * iqr

        # 计算偏离分数（使用 np.where 进行条件赋值，避免布尔索引问题）
        below_mask = matrix_clean < lower_bound
        above_mask = matrix_clean > upper_bound

        # 计算差值
        diff_below = lower_bound - matrix_clean
        diff_above = matrix_clean - upper_bound

        # 使用 np.where 条件赋值
        scores = np.where(
            below_mask,
            diff_below / iqr,
            np.where(
                above_mask,
                diff_above / iqr,
                0.0
            )
        )

        return scores

    def get_anomaly_records(
        self,
        method: Union[DetectionMethod, str] = DetectionMethod.COMBINED,
        min_score: float = 0.5
    ) -> List[StatisticalAnomalyRecord]:
        """
        获取异常记录

        Args:
            method: 检测方法
            min_score: 最低分数阈值

        Returns:
            异常记录列表
        """
        result = self.detect(method)
        return [r for r in result.records if r.is_anomaly and r.combined_score >= min_score]

    def to_dataframe(
        self,
        method: Union[DetectionMethod, str] = DetectionMethod.COMBINED
    ) -> pd.DataFrame:
        """
        将检测结果转换为 DataFrame

        Args:
            method: 检测方法

        Returns:
            结果 DataFrame
        """
        result = self.detect(method)

        data = []
        for record in result.records:
            row = {
                "record_id": record.record_id,
                "is_anomaly": record.is_anomaly,
                "combined_score": record.combined_score,
                "zscore_max_abs": record.zscore_max_abs,
                "zscore_anomaly": record.zscore_anomaly,
                "iqr_anomaly": record.iqr_anomaly,
                "anomaly_factors": "; ".join(record.anomaly_factors) if record.anomaly_factors else "",
            }

            # 添加各特征的 Z-score
            for j, fname in enumerate(result.feature_names):
                if j < len(record.zscore_scores):
                    row[f"z_{fname}"] = record.zscore_scores[j]

            data.append(row)

        return pd.DataFrame(data)


class ZScoreDetector(StatisticalAnomalyDetector):
    """Z-score 专用异常检测器"""

    def __init__(
        self,
        feature_matrix: FeatureMatrix,
        threshold: float = StatisticalAnomalyDetector.DEFAULT_ZSCORE_THRESHOLD,
    ):
        super().__init__(feature_matrix, zscore_threshold=threshold)
        self.method = DetectionMethod.ZSCORE

    def detect(self) -> StatisticalAnomalyResult:
        return super().detect(DetectionMethod.ZSCORE)


class IQRDetector(StatisticalAnomalyDetector):
    """IQR 专用异常检测器"""

    def __init__(
        self,
        feature_matrix: FeatureMatrix,
        multiplier: float = StatisticalAnomalyDetector.DEFAULT_IQR_MULTIPLIER,
    ):
        super().__init__(feature_matrix, iqr_multiplier=multiplier)
        self.method = DetectionMethod.IQR

    def detect(self) -> StatisticalAnomalyResult:
        return super().detect(DetectionMethod.IQR)
