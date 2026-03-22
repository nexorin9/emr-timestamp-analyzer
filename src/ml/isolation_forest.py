"""IsolationForest 异常检测模块 - 基于 sklearn IsolationForest 的无监督异常检测"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Union
from enum import Enum

import numpy as np
import pandas as pd

from .feature_engineering import FeatureEngineering, FeatureMatrix


class PredictionMode(Enum):
    """预测模式"""
    ISOLATION = "isolation"       # 仅返回是否异常
    SCORE = "score"                # 返回异常分数
    FULL = "full"                 # 返回完整结果


@dataclass
class IsolationForestRecord:
    """单条记录的 IsolationForest 检测结果"""
    record_id: Any
    feature_vector: np.ndarray
    is_anomaly: bool
    anomaly_score: float          # 异常分数（0-1，越高越异常）
    decision_score: float         # 原始决策函数值
    tree_paths: Optional[Dict[str, int]] = None  # 各特征在树中的路径深度
    primary_factors: List[str] = field(default_factory=list)


@dataclass
class IsolationForestResult:
    """IsolationForest 异常检测结果"""
    records: List[IsolationForestRecord]
    overall_anomaly_ratio: float
    contamination: float
    n_estimators: int
    feature_names: List[str]
    model_params: Dict[str, Any]
    feature_importance: Dict[str, float]
    summary: Dict[str, Any]


class IsolationForestDetector:
    """IsolationForest 无监督异常检测器

    使用 sklearn 的 IsolationForest 算法进行异常检测。
    支持模型训练、预测、持久化等功能。
    """

    DEFAULT_CONTAMINATION = 0.1    # 预期异常比例
    DEFAULT_N_ESTIMATORS = 100     # 树的数量
    DEFAULT_MAX_SAMPLES = "auto"   # 最大采样数

    def __init__(
        self,
        feature_matrix: Optional[FeatureMatrix] = None,
        contamination: float = DEFAULT_CONTAMINATION,
        n_estimators: int = DEFAULT_N_ESTIMATORS,
        max_samples: Union[int, str] = DEFAULT_MAX_SAMPLES,
        random_state: Optional[int] = None,
        normalize: bool = True,
        normalization_method: str = "standard",
    ):
        """
        初始化 IsolationForest 检测器

        Args:
            feature_matrix: 特征矩阵（训练时需要）
            contamination: 污染比例，即预期异常比例
            n_estimators: 基学习器数量
            max_samples: 最大采样数
            random_state: 随机种子
            normalize: 是否自动标准化特征
            normalization_method: 标准化方法，"standard" 或 "minmax"
        """
        self.feature_matrix = feature_matrix
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.random_state = random_state
        self.normalize = normalize
        self.normalization_method = normalization_method

        # 模型实例
        self._model = None
        self._scaler = None
        self._feature_names = feature_matrix.feature_names if feature_matrix else []
        self._trained = False

        if feature_matrix is not None:
            self._init_model()

    def _init_model(self):
        """初始化 IsolationForest 模型"""
        try:
            from sklearn.ensemble import IsolationForest
        except ImportError:
            raise ImportError("scikit-learn is required for IsolationForestDetector")

        self._model = IsolationForest(
            contamination=self.contamination,
            n_estimators=self.n_estimators,
            max_samples=self.max_samples,
            random_state=self.random_state,
            n_jobs=-1,
        )

    def fit(self, feature_matrix: Optional[FeatureMatrix] = None) -> "IsolationForestDetector":
        """
        训练模型

        Args:
            feature_matrix: 特征矩阵（如果初始化时未提供）

        Returns:
            self
        """
        if feature_matrix is not None:
            self.feature_matrix = feature_matrix
            self._feature_names = feature_matrix.feature_names
            self._init_model()

        if self._model is None:
            raise ValueError("No feature matrix provided")

        matrix = self.feature_matrix.matrix.copy()

        # 处理缺失值
        matrix = FeatureEngineering.handle_missing_values(matrix, strategy="mean")

        # 标准化
        if self.normalize:
            matrix, scaler = FeatureEngineering.normalize_features(
                matrix, method=self.normalization_method
            )
            self._scaler = scaler

        # 训练
        self._model.fit(matrix)
        self._trained = True

        return self

    def predict(
        self,
        feature_matrix: Optional[FeatureMatrix] = None,
        mode: Union[PredictionMode, str] = PredictionMode.FULL,
    ) -> Union[List[bool], List[float], IsolationForestResult]:
        """
        预测异常

        Args:
            feature_matrix: 特征矩阵（如果使用新数据）
            mode: 预测模式

        Returns:
            根据 mode 返回不同类型的结果
        """
        if isinstance(mode, str):
            mode = PredictionMode(mode)

        if feature_matrix is not None:
            self.feature_matrix = feature_matrix
            self._feature_names = feature_matrix.feature_names

        if not self._trained:
            self.fit()

        matrix = self.feature_matrix.matrix.copy()

        # 处理缺失值
        matrix = FeatureEngineering.handle_missing_values(matrix, strategy="mean")

        # 标准化
        if self.normalize and self._scaler is not None:
            matrix = self._scaler.transform(matrix)

        # 预测
        predictions = self._model.predict(matrix)
        decision_scores = self._model.decision_function(matrix)

        # 将决策分数转换为异常分数（0-1，越高越异常）
        # IsolationForest 的 decision_function 值越小越异常
        # 通过转换使其与直觉一致
        anomaly_scores = self._normalize_scores(decision_scores)

        # 构建结果
        records = []
        anomaly_count = 0

        for i, (vec, record_id) in enumerate(zip(
            self.feature_matrix.vectors,
            self.feature_matrix.record_ids
        )):
            is_anomaly = predictions[i] == -1
            score = anomaly_scores[i]

            if is_anomaly:
                anomaly_count += 1

            # 计算主要异常因素（基于特征重要性）
            primary_factors = self._identify_factors(
                vec.features, decision_scores[i]
            )

            records.append(IsolationForestRecord(
                record_id=record_id,
                feature_vector=vec.features,
                is_anomaly=is_anomaly,
                anomaly_score=score,
                decision_score=decision_scores[i],
                primary_factors=primary_factors,
            ))

        overall_ratio = anomaly_count / len(records) if records else 0.0

        # 计算特征重要性（近似）
        feature_importance = self._compute_feature_importance()

        summary = {
            "total_records": len(records),
            "anomaly_count": anomaly_count,
            "anomaly_ratio": overall_ratio,
            "contamination": self.contamination,
            "n_estimators": self.n_estimators,
        }

        result = IsolationForestResult(
            records=records,
            overall_anomaly_ratio=overall_ratio,
            contamination=self.contamination,
            n_estimators=self.n_estimators,
            feature_names=self._feature_names,
            model_params=self._get_model_params(),
            feature_importance=feature_importance,
            summary=summary,
        )

        if mode == PredictionMode.ISOLATION:
            return [r.is_anomaly for r in records]
        elif mode == PredictionMode.SCORE:
            return [r.anomaly_score for r in records]
        else:
            return result

    def _normalize_scores(self, scores: np.ndarray) -> np.ndarray:
        """
        将 IsolationForest 决策分数转换为 0-1 的异常分数

        决策函数值越小越异常，转换为 1-score 形式
        """
        # 找到最小和最大分数
        min_score = np.min(scores)
        max_score = np.max(scores)

        # 如果范围太小，直接返回 0.5 或根据方向判断
        if max_score - min_score < 1e-10:
            # 所有分数相同，转换为 0.5
            return np.ones_like(scores) * 0.5

        # 线性转换：min -> 1, max -> 0
        normalized = 1.0 - (scores - min_score) / (max_score - min_score)

        return normalized

    def _identify_factors(
        self,
        feature_vector: np.ndarray,
        decision_score: float
    ) -> List[str]:
        """
        识别主要异常因素

        通过移除每个特征并观察决策分数变化来识别重要特征

        Args:
            feature_vector: 特征向量
            decision_score: 原始决策分数

        Returns:
            主要异常因素描述列表
        """
        if self._scaler is None or len(self._feature_names) == 0:
            return []

        # 使用简化的方法：直接用标准化后的特征值的绝对大小作为参考
        # 较大的绝对值表示该特征偏离正常
        try:
            scaled = self._scaler.transform(feature_vector.reshape(1, -1))[0]
            abs_scaled = np.abs(scaled)

            # 找出偏离最大的特征
            top_indices = np.argsort(abs_scaled)[::-1][:3]  # 取前3个

            factors = []
            for idx in top_indices:
                if idx < len(self._feature_names) and abs_scaled[idx] > 0.5:
                    factors.append(
                        f"{self._feature_names[idx]}: {feature_vector[idx]:.2f}"
                    )

            return factors
        except Exception:
            return []

    def _compute_feature_importance(self) -> Dict[str, float]:
        """
        近似计算特征重要性

        通过多次采样计算每个特征对决策分数的影响

        Returns:
            特征重要性字典
        """
        if self._model is None:
            return {}

        # IsolationForest 没有直接的 feature_importances_
        # 使用代理方法：计算每个特征在异常样本和正常样本中的分布差异
        try:
            X = self.feature_matrix.matrix.copy()
            X = FeatureEngineering.handle_missing_values(X, strategy="mean")

            if self.normalize and self._scaler is not None:
                X_scaled = self._scaler.transform(X)
            else:
                X_scaled = X

            predictions = self._model.predict(X)
            anomaly_mask = predictions == -1

            if np.sum(anomaly_mask) == 0 or np.sum(~anomaly_mask) == 0:
                # 没有异常或没有正常样本，返回均匀分布
                return {fname: 1.0 / len(self._feature_names) for fname in self._feature_names}

            # 计算每个特征在异常和正常样本中的均值差异
            anomaly_mean = np.mean(X_scaled[anomaly_mask], axis=0)
            normal_mean = np.mean(X_scaled[~anomaly_mask], axis=0)
            diff = np.abs(anomaly_mean - normal_mean)

            # 归一化
            total = np.sum(diff) + 1e-10
            importance = diff / total

            return {
                fname: float(importance[i]) if i < len(importance) else 0.0
                for i, fname in enumerate(self._feature_names)
            }
        except Exception:
            return {}

    def _get_model_params(self) -> Dict[str, Any]:
        """获取模型参数"""
        if self._model is None:
            return {}
        return {
            "contamination": self._model.contamination,
            "n_estimators": self._model.n_estimators,
            "max_samples": self._model.max_samples,
            "random_state": self._model.random_state,
        }

    def fit_predict(
        self,
        feature_matrix: Optional[FeatureMatrix] = None,
    ) -> IsolationForestResult:
        """
        训练并预测

        Args:
            feature_matrix: 特征矩阵

        Returns:
            检测结果
        """
        self.fit(feature_matrix)
        return self.predict(mode=PredictionMode.FULL)

    def get_anomaly_records(
        self,
        feature_matrix: Optional[FeatureMatrix] = None,
        min_score: float = 0.5,
    ) -> List[IsolationForestRecord]:
        """
        获取异常记录

        Args:
            feature_matrix: 特征矩阵
            min_score: 最低分数阈值

        Returns:
            异常记录列表
        """
        result = self.predict(feature_matrix, mode=PredictionMode.FULL)
        return [r for r in result.records if r.is_anomaly and r.anomaly_score >= min_score]

    def to_dataframe(
        self,
        feature_matrix: Optional[FeatureMatrix] = None,
    ) -> pd.DataFrame:
        """
        将检测结果转换为 DataFrame

        Args:
            feature_matrix: 特征矩阵

        Returns:
            结果 DataFrame
        """
        result = self.predict(feature_matrix, mode=PredictionMode.FULL)

        data = []
        for record in result.records:
            row = {
                "record_id": record.record_id,
                "is_anomaly": record.is_anomaly,
                "anomaly_score": record.anomaly_score,
                "decision_score": record.decision_score,
                "primary_factors": "; ".join(record.primary_factors) if record.primary_factors else "",
            }

            # 添加特征值
            for j, fname in enumerate(result.feature_names):
                if j < len(record.feature_vector):
                    row[fname] = record.feature_vector[j]

            data.append(row)

        return pd.DataFrame(data)

    def save_model(self, path: str) -> None:
        """
        保存模型到文件

        Args:
            path: 保存路径
        """
        import pickle

        if not self._trained:
            raise ValueError("Model not trained yet")

        model_data = {
            "model": self._model,
            "scaler": self._scaler,
            "contamination": self.contamination,
            "n_estimators": self.n_estimators,
            "max_samples": self.max_samples,
            "random_state": self.random_state,
            "feature_names": self._feature_names,
            "normalize": self.normalize,
            "normalization_method": self.normalization_method,
        }

        with open(path, "wb") as f:
            pickle.dump(model_data, f)

    @classmethod
    def load_model(cls, path: str) -> "IsolationForestDetector":
        """
        从文件加载模型

        Args:
            path: 模型路径

        Returns:
            加载的检测器实例
        """
        import pickle

        with open(path, "rb") as f:
            model_data = pickle.load(f)

        detector = cls(
            feature_matrix=None,
            contamination=model_data["contamination"],
            n_estimators=model_data["n_estimators"],
            max_samples=model_data["max_samples"],
            random_state=model_data["random_state"],
            normalize=model_data["normalize"],
            normalization_method=model_data["normalization_method"],
        )

        detector._model = model_data["model"]
        detector._scaler = model_data["scaler"]
        detector._feature_names = model_data["feature_names"]
        detector._trained = True

        return detector
