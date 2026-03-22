"""机器学习异常检测模块测试"""

import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock, patch
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.ml.feature_engineering import FeatureEngineering, FeatureVector, FeatureMatrix
from src.ml.statistical_anomaly import (
    StatisticalAnomalyDetector, ZScoreDetector, IQRDetector,
    DetectionMethod, StatisticalAnomalyRecord, StatisticalAnomalyResult
)
from src.ml.isolation_forest import (
    IsolationForestDetector, IsolationForestRecord, IsolationForestResult,
    PredictionMode
)


# ===== 测试数据准备 =====

def create_mock_interval_record(record_id: Any, min_int: float = 60,
                                 max_int: float = 3600, avg_int: float = 300,
                                 short_count: int = 0, long_count: int = 0,
                                 anomaly_score: float = 0.2) -> MagicMock:
    """创建模拟的时间间隔记录"""
    record = MagicMock()
    record.record_id = record_id
    record.min_interval = min_int
    record.max_interval = max_int
    record.avg_interval = avg_int
    record.short_interval_count = short_count
    record.long_interval_count = long_count
    record.anomaly_score = anomaly_score
    record.intervals = [min_int, avg_int, max_int]
    return record


def create_mock_duration_record(record_id: Any, total_dur: float = 1800,
                                  is_short: bool = False, is_short_baseline: bool = False,
                                  char_count: Optional[int] = 500,
                                  writing_speed: Optional[float] = 5.0,
                                  anomaly_score: float = 0.2) -> MagicMock:
    """创建模拟的书写时长记录"""
    record = MagicMock()
    record.record_id = record_id
    record.total_duration = total_dur
    record.is_too_short = is_short
    record.is_too_short_baseline = is_short_baseline
    record.char_count = char_count
    record.writing_speed = writing_speed
    record.anomaly_score = anomaly_score
    return record


def create_mock_sequence_record(record_id: Any, total_ops: int = 10,
                                  rapid_count: int = 0, rapid_ratio: float = 0.0,
                                  consec_groups: int = 0, max_consec: int = 0,
                                  repeated_patterns: int = 0, pos_change_ratio: float = 0.5,
                                  anomaly_score: float = 0.1) -> MagicMock:
    """创建模拟的操作序列记录"""
    record = MagicMock()
    record.record_id = record_id
    record.total_operations = total_ops
    record.rapid_save_count = rapid_count
    record.rapid_save_ratio = rapid_ratio
    record.consecutive_rapid_groups = consec_groups
    record.max_consecutive_rapid = max_consec
    record.repeated_pattern_count = repeated_patterns
    record.position_change_ratio = pos_change_ratio
    record.anomaly_score = anomaly_score
    return record


def create_mock_distribution_record(record_id: Any, total_ops: int = 10,
                                      night_count: int = 0, weekend_count: int = 0,
                                      night_ratio: float = 0.0, weekend_ratio: float = 0.0,
                                      early_morning_count: int = 0, working_hours_count: int = 8,
                                      anomaly_score: float = 0.1) -> MagicMock:
    """创建模拟的时间分布记录"""
    record = MagicMock()
    record.record_id = record_id
    record.total_operations = total_ops
    record.night_count = night_count
    record.weekend_count = weekend_count
    record.night_ratio = night_ratio
    record.weekend_ratio = weekend_ratio
    record.early_morning_count = early_morning_count
    record.working_hours_count = working_hours_count
    record.anomaly_score = anomaly_score
    return record


def create_mock_result(records: List) -> MagicMock:
    """创建模拟的分析结果"""
    result = MagicMock()
    result.records = records
    return result


def create_test_feature_matrix(num_samples: int = 10) -> FeatureMatrix:
    """创建测试用特征矩阵"""
    # 正常样本
    normal_data = np.random.randn(num_samples // 2, len(FeatureEngineering.FEATURE_NAMES)) * 0.5 + 0.5
    normal_data = np.clip(normal_data, 0, None)  # 确保非负

    # 异常样本（某些特征值极高）
    anomaly_data = np.random.randn(num_samples // 2, len(FeatureEngineering.FEATURE_NAMES)) * 2 + 3
    anomaly_data = np.clip(anomaly_data, 0, None)

    # 合并
    all_data = np.vstack([normal_data, anomaly_data])
    record_ids = [f"REC_{i:03d}" for i in range(num_samples)]

    vectors = []
    for i, (rid, row) in enumerate(zip(record_ids, all_data)):
        vectors.append(FeatureVector(
            record_id=rid,
            features=row,
            feature_names=FeatureEngineering.FEATURE_NAMES,
            raw_data={}
        ))

    return FeatureMatrix(
        vectors=vectors,
        matrix=all_data,
        feature_names=FeatureEngineering.FEATURE_NAMES,
        record_ids=record_ids
    )


# ===== FeatureEngineering 测试 =====

class TestFeatureEngineering:
    """FeatureEngineering 测试类"""

    def test_feature_names_defined(self):
        """测试特征名称列表已定义"""
        assert len(FeatureEngineering.FEATURE_NAMES) > 0
        assert "interval_min" in FeatureEngineering.FEATURE_NAMES
        assert "duration_total" in FeatureEngineering.FEATURE_NAMES
        assert "op_rapid_ratio" in FeatureEngineering.FEATURE_NAMES
        assert "dist_night_ratio" in FeatureEngineering.FEATURE_NAMES

    def test_build_feature_matrix_with_mock_data(self):
        """测试使用模拟数据构建特征矩阵"""
        # 创建模拟分析结果
        interval_result = create_mock_result([
            create_mock_interval_record("REC_001", min_int=10, max_int=7200, anomaly_score=0.8),
            create_mock_interval_record("REC_002", min_int=60, max_int=3600, anomaly_score=0.1),
        ])
        duration_result = create_mock_result([
            create_mock_duration_record("REC_001", total_dur=300, is_short=True, anomaly_score=0.7),
            create_mock_duration_record("REC_002", total_dur=1800, is_short=False, anomaly_score=0.1),
        ])
        sequence_result = create_mock_result([
            create_mock_sequence_record("REC_001", total_ops=20, rapid_count=5, rapid_ratio=0.25, anomaly_score=0.6),
            create_mock_sequence_record("REC_002", total_ops=10, rapid_count=0, rapid_ratio=0.0, anomaly_score=0.0),
        ])
        distribution_result = create_mock_result([
            create_mock_distribution_record("REC_001", total_ops=20, night_count=15, night_ratio=0.75, anomaly_score=0.8),
            create_mock_distribution_record("REC_002", total_ops=10, night_count=1, night_ratio=0.1, anomaly_score=0.1),
        ])

        # 构建特征工程
        fe = FeatureEngineering(
            interval_result=interval_result,
            duration_result=duration_result,
            sequence_result=sequence_result,
            distribution_result=distribution_result,
        )

        # 构建特征矩阵
        fm = fe.build_feature_matrix()

        assert len(fm.vectors) == 2
        assert fm.matrix.shape[0] == 2
        assert len(fm.feature_names) == len(FeatureEngineering.FEATURE_NAMES)
        assert "REC_001" in fm.record_ids
        assert "REC_002" in fm.record_ids

    def test_build_feature_matrix_empty_results(self):
        """测试使用空结果构建特征矩阵"""
        fe = FeatureEngineering()
        fm = fe.build_feature_matrix()
        assert len(fm.vectors) == 0
        assert fm.matrix.shape[0] == 0

    def test_handle_missing_values(self):
        """测试缺失值处理"""
        matrix = np.array([
            [1.0, 2.0, np.nan],
            [np.nan, 3.0, 4.0],
            [5.0, np.nan, 6.0],
        ])

        # 测试均值填充
        filled = FeatureEngineering.handle_missing_values(matrix, strategy="mean")
        assert not np.any(np.isnan(filled))
        assert filled[0, 2] == pytest.approx(5.0, rel=0.1)  # (4+6)/2

        # 测试零填充
        filled_zero = FeatureEngineering.handle_missing_values(matrix, strategy="zero")
        assert not np.any(np.isnan(filled_zero))

    def test_normalize_features(self):
        """测试特征标准化"""
        matrix = np.array([
            [1.0, 2.0, 3.0],
            [4.0, 5.0, 6.0],
            [7.0, 8.0, 9.0],
        ])

        # Z-score 标准化
        normalized, scaler = FeatureEngineering.normalize_features(matrix, method="standard")
        assert normalized.shape == matrix.shape
        # 标准化后每列均值应接近 0，标准差应接近 1
        assert np.allclose(np.mean(normalized, axis=0), 0, atol=1e-10)

        # MinMax 标准化
        normalized_minmax, _ = FeatureEngineering.normalize_features(matrix, method="minmax")
        assert np.min(normalized_minmax) >= 0
        assert np.max(normalized_minmax) <= 1

    def test_get_feature_dataframe(self):
        """测试获取特征 DataFrame"""
        fe = FeatureEngineering()
        fm = fe.build_feature_matrix()
        df = fe.get_feature_dataframe()
        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns


# ===== StatisticalAnomalyDetector 测试 =====

class TestStatisticalAnomalyDetector:
    """统计异常检测器测试类"""

    def test_zscore_detection(self):
        """测试 Z-score 异常检测"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = StatisticalAnomalyDetector(fm, zscore_threshold=2.0)
        result = detector.detect(method=DetectionMethod.ZSCORE)

        assert isinstance(result, StatisticalAnomalyResult)
        assert len(result.records) == 10
        assert 0 <= result.overall_anomaly_ratio <= 1.0

    def test_iqr_detection(self):
        """测试 IQR 异常检测"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = StatisticalAnomalyDetector(fm, iqr_multiplier=1.5)
        result = detector.detect(method=DetectionMethod.IQR)

        assert isinstance(result, StatisticalAnomalyResult)
        assert len(result.records) == 10

    def test_combined_detection(self):
        """测试综合异常检测"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = StatisticalAnomalyDetector(fm)
        result = detector.detect(method=DetectionMethod.COMBINED)

        assert isinstance(result, StatisticalAnomalyResult)
        # 综合检测应返回结果
        assert len(result.records) == 10

        # 检查综合分数
        for record in result.records:
            assert 0 <= record.combined_score <= 1.0

    def test_get_anomaly_records(self):
        """测试获取异常记录"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = StatisticalAnomalyDetector(fm)
        anomalies = detector.get_anomaly_records(method=DetectionMethod.COMBINED, min_score=0.5)

        # 异常记录应该有有效的分数
        for record in anomalies:
            assert record.is_anomaly
            assert record.combined_score >= 0.5

    def test_to_dataframe(self):
        """测试转换为 DataFrame"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = StatisticalAnomalyDetector(fm)
        df = detector.to_dataframe(method=DetectionMethod.ZSCORE)

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "is_anomaly" in df.columns
        assert "combined_score" in df.columns


class TestZScoreDetector:
    """ZScoreDetector 测试类"""

    def test_zscore_detector(self):
        """测试 ZScoreDetector 专用类"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = ZScoreDetector(fm, threshold=2.5)
        result = detector.detect()

        assert result.method_used == DetectionMethod.ZSCORE
        assert len(result.records) == 10


class TestIQRDetector:
    """IQRDetector 测试类"""

    def test_iqr_detector(self):
        """测试 IQRDetector 专用类"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = IQRDetector(fm, multiplier=1.5)
        result = detector.detect()

        assert result.method_used == DetectionMethod.IQR
        assert len(result.records) == 10


# ===== IsolationForestDetector 测试 =====

class TestIsolationForestDetector:
    """IsolationForest 异常检测器测试类"""

    def test_init(self):
        """测试初始化"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            n_estimators=50,
            random_state=42
        )

        assert detector.contamination == 0.2
        assert detector.n_estimators == 50
        assert detector.random_state == 42

    def test_fit_predict(self):
        """测试训练和预测"""
        fm = create_test_feature_matrix(num_samples=20)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            random_state=42
        )

        result = detector.fit_predict(fm)

        assert isinstance(result, IsolationForestResult)
        assert len(result.records) == 20
        assert 0 <= result.overall_anomaly_ratio <= 1.0

    def test_predict_modes(self):
        """测试不同预测模式"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            random_state=42
        )
        detector.fit()

        # ISOLATION 模式
        is_anomaly = detector.predict(fm, mode=PredictionMode.ISOLATION)
        assert isinstance(is_anomaly, list)
        assert all(isinstance(x, (bool, np.bool_)) for x in is_anomaly)

        # SCORE 模式
        scores = detector.predict(fm, mode=PredictionMode.SCORE)
        assert isinstance(scores, list)
        assert all(0 <= s <= 1 for s in scores)

        # FULL 模式
        full_result = detector.predict(fm, mode=PredictionMode.FULL)
        assert isinstance(full_result, IsolationForestResult)

    def test_get_anomaly_records(self):
        """测试获取异常记录"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.3,
            random_state=42
        )

        anomalies = detector.get_anomaly_records(fm, min_score=0.5)

        for record in anomalies:
            assert record.is_anomaly
            assert record.anomaly_score >= 0.5

    def test_to_dataframe(self):
        """测试转换为 DataFrame"""
        fm = create_test_feature_matrix(num_samples=10)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            random_state=42
        )

        df = detector.to_dataframe(fm)

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "is_anomaly" in df.columns
        assert "anomaly_score" in df.columns

    def test_feature_importance(self):
        """测试特征重要性计算"""
        fm = create_test_feature_matrix(num_samples=20)
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            random_state=42
        )

        result = detector.fit_predict(fm)

        # 特征重要性应该是字典
        assert isinstance(result.feature_importance, dict)
        # 所有重要性值应该为正
        for v in result.feature_importance.values():
            assert v >= 0


# ===== 集成测试 =====

class TestMLModuleIntegration:
    """ML 模块集成测试"""

    def test_full_pipeline(self):
        """测试完整的机器学习异常检测流程"""
        # 1. 创建模拟分析结果
        interval_result = create_mock_result([
            create_mock_interval_record("REC_001", min_int=5, max_int=86400, anomaly_score=0.9),
            create_mock_interval_record("REC_002", min_int=60, max_int=3600, anomaly_score=0.1),
            create_mock_interval_record("REC_003", min_int=30, max_int=7200, anomaly_score=0.3),
        ])
        duration_result = create_mock_result([
            create_mock_duration_record("REC_001", total_dur=120, is_short=True, anomaly_score=0.9),
            create_mock_duration_record("REC_002", total_dur=1800, is_short=False, anomaly_score=0.1),
            create_mock_duration_record("REC_003", total_dur=600, is_short=False, anomaly_score=0.2),
        ])
        sequence_result = create_mock_result([
            create_mock_sequence_record("REC_001", total_ops=30, rapid_count=15, rapid_ratio=0.5, anomaly_score=0.8),
            create_mock_sequence_record("REC_002", total_ops=10, rapid_count=0, rapid_ratio=0.0, anomaly_score=0.0),
            create_mock_sequence_record("REC_003", total_ops=15, rapid_count=2, rapid_ratio=0.13, anomaly_score=0.2),
        ])
        distribution_result = create_mock_result([
            create_mock_distribution_record("REC_001", total_ops=30, night_count=25, night_ratio=0.83, anomaly_score=0.9),
            create_mock_distribution_record("REC_002", total_ops=10, night_count=1, night_ratio=0.1, anomaly_score=0.1),
            create_mock_distribution_record("REC_003", total_ops=15, night_count=3, night_ratio=0.2, anomaly_score=0.2),
        ])

        # 2. 特征工程
        fe = FeatureEngineering(
            interval_result=interval_result,
            duration_result=duration_result,
            sequence_result=sequence_result,
            distribution_result=distribution_result,
        )
        fm = fe.build_feature_matrix()

        assert fm.matrix.shape[0] == 3

        # 3. 统计异常检测
        stat_detector = StatisticalAnomalyDetector(fm)
        stat_result = stat_detector.detect(method=DetectionMethod.COMBINED)

        # REC_001 是明显异常的
        rec_001_record = next(r for r in stat_result.records if r.record_id == "REC_001")
        assert rec_001_record.combined_score > 0

        # 4. IsolationForest 异常检测
        if_detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.3,
            random_state=42
        )
        if_result = if_detector.fit_predict(fm)

        assert len(if_result.records) == 3
        assert 0 <= if_result.overall_anomaly_ratio <= 1.0

        # 5. 获取异常记录
        stat_anomalies = stat_detector.get_anomaly_records(min_score=0.3)
        if_anomalies = if_detector.get_anomaly_records(min_score=0.5)

        print(f"Statistical anomalies: {len(stat_anomalies)}")
        print(f"IsolationForest anomalies: {len(if_anomalies)}")

    def test_end_to_end_with_synthetic_data(self):
        """使用合成数据测试端到端流程"""
        # 创建有明确异常的合成数据
        num_normal = 20
        num_anomaly = 5
        total = num_normal + num_anomaly

        # 正常数据：标准正态分布偏移
        normal_data = np.random.randn(num_normal, len(FeatureEngineering.FEATURE_NAMES)) * 0.5 + 0.5
        normal_data = np.clip(normal_data, 0, None)

        # 异常数据：某些特征极高
        anomaly_data = np.random.randn(num_anomaly, len(FeatureEngineering.FEATURE_NAMES)) * 3 + 5
        anomaly_data = np.clip(anomaly_data, 0, None)

        # 合并
        all_data = np.vstack([normal_data, anomaly_data])
        record_ids = [f"NORMAL_{i}" for i in range(num_normal)] + [f"ANOMALY_{i}" for i in range(num_anomaly)]

        vectors = []
        for rid, row in zip(record_ids, all_data):
            vectors.append(FeatureVector(
                record_id=rid,
                features=row,
                feature_names=FeatureEngineering.FEATURE_NAMES,
                raw_data={}
            ))

        fm = FeatureMatrix(
            vectors=vectors,
            matrix=all_data,
            feature_names=FeatureEngineering.FEATURE_NAMES,
            record_ids=record_ids
        )

        # 使用 IsolationForest 检测
        detector = IsolationForestDetector(
            feature_matrix=fm,
            contamination=0.2,
            random_state=42
        )
        result = detector.fit_predict(fm)

        # 应该能检测到部分异常
        detected_count = sum(1 for r in result.records if r.is_anomaly)
        print(f"Detected {detected_count} anomalies out of {num_anomaly} injected")

        # 统计方法检测
        stat_detector = StatisticalAnomalyDetector(fm, zscore_threshold=2.5)
        stat_result = stat_detector.detect()

        stat_detected = sum(1 for r in stat_result.records if r.is_anomaly)
        print(f"Statistical method detected {stat_detected} anomalies")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
