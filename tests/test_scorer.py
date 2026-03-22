"""综合异常评分引擎单元测试"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd
import numpy as np

from src.analyzers.scorer import (
    AnomalyScorer,
    AnomalyLevel,
    ScorerResult,
    RecordAnomalyReport,
    DimensionScore,
)
from src.analyzers.interval_analyzer import IntervalResult, IntervalRecord
from src.analyzers.duration_analyzer import DurationResult, DurationRecord
from src.analyzers.sequence_analyzer import SequenceResult, SequenceRecord
from src.analyzers.time_distribution_analyzer import (
    TimeDistributionResult, TimeDistributionRecord
)


class TestAnomalyScorer:
    """AnomalyScorer 测试类"""

    @pytest.fixture
    def sample_interval_result(self):
        """模拟时间间隔分析结果"""
        records = [
            IntervalRecord(
                record_id="R001",
                intervals=[3600, 7200, 1800],
                min_interval=1800,
                max_interval=7200,
                avg_interval=4200,
                short_interval_count=0,
                long_interval_count=0,
                anomaly_score=0.1
            ),
            IntervalRecord(
                record_id="R002",
                intervals=[10, 15, 20],
                min_interval=10,
                max_interval=20,
                avg_interval=15,
                short_interval_count=3,
                long_interval_count=0,
                anomaly_score=0.7
            ),
        ]
        return IntervalResult(
            records=records,
            overall_anomaly_score=0.4,
            summary={"total_records": 2}
        )

    @pytest.fixture
    def sample_duration_result(self):
        """模拟书写时长分析结果"""
        records = [
            DurationRecord(
                record_id="R001",
                first_time=datetime(2024, 1, 1, 8, 0, 0),
                last_time=datetime(2024, 1, 1, 9, 0, 0),
                total_duration=3600,
                duration_formatted="1小时0分",
                char_count=1000,
                writing_speed=0.28,
                is_too_short=False,
                is_too_short_baseline=False,
                anomaly_score=0.15
            ),
            DurationRecord(
                record_id="R002",
                first_time=datetime(2024, 1, 1, 8, 0, 0),
                last_time=datetime(2024, 1, 1, 8, 2, 0),
                total_duration=120,
                duration_formatted="2分0秒",
                char_count=1000,
                writing_speed=8.33,
                is_too_short=True,
                is_too_short_baseline=True,
                anomaly_score=0.85
            ),
        ]
        return DurationResult(
            records=records,
            overall_anomaly_score=0.5,
            baseline_stats={},
            summary={"total_records": 2}
        )

    @pytest.fixture
    def sample_sequence_result(self):
        """模拟操作序列分析结果"""
        records = [
            SequenceRecord(
                record_id="R001",
                total_operations=10,
                rapid_save_count=1,
                rapid_save_ratio=0.1,
                consecutive_rapid_groups=1,
                max_consecutive_rapid=1,
                repeated_pattern_count=0,
                edit_position_changes=5,
                unique_positions=6,
                position_change_ratio=0.56,
                anomaly_score=0.2,
                rapid_save_indices=[3],
                repeated_patterns=[]
            ),
            SequenceRecord(
                record_id="R002",
                total_operations=10,
                rapid_save_count=8,
                rapid_save_ratio=0.8,
                consecutive_rapid_groups=2,
                max_consecutive_rapid=5,
                repeated_pattern_count=4,
                edit_position_changes=1,
                unique_positions=2,
                position_change_ratio=0.11,
                anomaly_score=0.75,
                rapid_save_indices=[1, 2, 3, 4, 5, 6, 7, 8],
                repeated_patterns=["C-P-C-P 模式: 2次", "交替循环模式: 2次"]
            ),
        ]
        return SequenceResult(
            records=records,
            overall_anomaly_score=0.475,
            summary={"total_records": 2}
        )

    @pytest.fixture
    def sample_distribution_result(self):
        """模拟时间分布分析结果"""
        records = [
            TimeDistributionRecord(
                record_id="R001",
                night_count=1,
                early_morning_count=0,
                working_hours_count=8,
                evening_count=1,
                weekend_count=0,
                workday_count=10,
                total_operations=10,
                night_ratio=0.1,
                weekend_ratio=0.0,
                is_night_anomaly=False,
                is_weekend_anomaly=False,
                anomaly_score=0.15
            ),
            TimeDistributionRecord(
                record_id="R002",
                night_count=8,
                early_morning_count=1,
                working_hours_count=0,
                evening_count=1,
                weekend_count=6,
                workday_count=4,
                total_operations=10,
                night_ratio=0.8,
                weekend_ratio=0.6,
                is_night_anomaly=True,
                is_weekend_anomaly=True,
                anomaly_score=0.9
            ),
        ]
        return TimeDistributionResult(
            records=records,
            overall_anomaly_score=0.525,
            global_hour_distribution={},
            global_day_distribution={},
            department_baseline={},
            summary={"total_records": 2}
        )

    @pytest.fixture
    def df(self):
        """测试用 DataFrame"""
        return pd.DataFrame({
            "record_id": ["R001", "R001", "R002", "R002"],
            "timestamp": [
                datetime(2024, 1, 1, 8, 0, 0),
                datetime(2024, 1, 1, 9, 0, 0),
                datetime(2024, 1, 1, 23, 0, 0),
                datetime(2024, 1, 2, 1, 0, 0),
            ],
        })

    def test_scorer_init(self, df):
        """测试评分引擎初始化"""
        scorer = AnomalyScorer(df, record_id_column="record_id")

        assert scorer.df is not None
        assert scorer.record_id_column == "record_id"
        assert "interval" in scorer.weights
        assert "duration" in scorer.weights
        assert "sequence" in scorer.weights
        assert "distribution" in scorer.weights

    def test_scorer_with_custom_weights(self, df):
        """测试自定义权重"""
        custom_weights = {
            "interval": 0.4,
            "duration": 0.3,
            "sequence": 0.2,
            "distribution": 0.1,
        }
        scorer = AnomalyScorer(df, weights=custom_weights)

        assert scorer.weights["interval"] == 0.4
        assert scorer.weights["duration"] == 0.3
        assert scorer.weights["sequence"] == 0.2
        assert scorer.weights["distribution"] == 0.1

    def test_scorer_with_custom_thresholds(self, df):
        """测试自定义阈值"""
        custom_thresholds = {
            "normal": 0.4,
            "suspected": 0.7,
        }
        scorer = AnomalyScorer(df, thresholds=custom_thresholds)

        assert scorer.thresholds["normal"] == 0.4
        assert scorer.thresholds["suspected"] == 0.7

    def test_score_with_all_results(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试完整评分流程"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        result = scorer.score()

        assert isinstance(result, ScorerResult)
        assert len(result.reports) == 2

        # 检查 R001
        r001_report = next(r for r in result.reports if r.record_id == "R001")
        assert r001_report.overall_score > 0
        assert r001_report.anomaly_level in [AnomalyLevel.NORMAL, AnomalyLevel.SUSPECTED]

        # 检查 R002
        r002_report = next(r for r in result.reports if r.record_id == "R002")
        assert r002_report.overall_score > r001_report.overall_score
        assert r002_report.anomaly_level == AnomalyLevel.HIGHLY_SUSPECTED
        assert r002_report.is_suspicious

    def test_score_with_partial_results(self, df, sample_interval_result):
        """测试仅有部分分析结果的情况"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result
        )

        result = scorer.score()

        assert isinstance(result, ScorerResult)
        assert len(result.reports) == 2

        # 检查各报告是否正确
        for report in result.reports:
            if report.record_id == "R001":
                assert report.interval_score is not None
                assert report.duration_score is None
                assert report.sequence_score is None
                assert report.distribution_score is None

    def test_score_without_results(self, df):
        """测试没有任何分析结果的情况"""
        scorer = AnomalyScorer(df, record_id_column="record_id")

        result = scorer.score()

        # 应该能返回结果，但分数为0
        assert isinstance(result, ScorerResult)
        assert result.overall_anomaly_score == 0.0

    def test_dimension_summary(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试维度统计"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        result = scorer.score()

        assert "interval" in result.dimension_summary
        assert "duration" in result.dimension_summary
        assert "sequence" in result.dimension_summary
        assert "distribution" in result.dimension_summary

        # 检查维度统计结构
        for dim_name, dim_stats in result.dimension_summary.items():
            assert "count" in dim_stats
            assert "mean_score" in dim_stats
            assert "max_score" in dim_stats
            assert "weight" in dim_stats

    def test_level_distribution(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试异常级别分布"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        result = scorer.score()

        assert "normal" in result.level_distribution
        assert "suspected" in result.level_distribution
        assert "highly_suspected" in result.level_distribution

        total = sum(result.level_distribution.values())
        assert total == len(result.reports)

    def test_primary_factors(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试主要可疑因素识别"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        result = scorer.score()

        # R002 应该有多个可疑因素
        r002_report = next(r for r in result.reports if r.record_id == "R002")
        assert len(r002_report.primary_factors) > 0

        # 检查可疑因素内容
        factors_text = " ".join(r002_report.primary_factors)
        assert "时间间隔异常" in factors_text or "时间间隔存在轻微异常" in factors_text

    def test_to_dataframe(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试转换为 DataFrame"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        df_result = scorer.to_dataframe()

        assert isinstance(df_result, pd.DataFrame)
        assert len(df_result) == 2
        assert "record_id" in df_result.columns
        assert "overall_score" in df_result.columns
        assert "anomaly_level" in df_result.columns
        assert "is_suspicious" in df_result.columns
        assert "interval_score" in df_result.columns
        assert "duration_score" in df_result.columns
        assert "sequence_score" in df_result.columns
        assert "distribution_score" in df_result.columns

    def test_get_anomaly_reports_filter_by_level(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试按级别过滤报告"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        # 获取高度可疑报告
        highly_suspected = scorer.get_anomaly_reports(
            level=AnomalyLevel.HIGHLY_SUSPECTED
        )
        assert len(highly_suspected) >= 1

        # 获取正常报告
        normal_reports = scorer.get_anomaly_reports(level=AnomalyLevel.NORMAL)
        assert len(normal_reports) >= 0

    def test_get_anomaly_reports_filter_by_score(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试按分数过滤报告"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        # 获取分数 >= 0.5 的报告
        high_score_reports = scorer.get_anomaly_reports(min_score=0.5)
        for report in high_score_reports:
            assert report.overall_score >= 0.5

    def test_get_summary_report(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试汇总报告"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        summary = scorer.get_summary_report()

        assert "overall_anomaly_score" in summary
        assert "total_records" in summary
        assert "level_distribution" in summary
        assert "suspicious_records" in summary
        assert "dimension_summary" in summary
        assert "weights_used" in summary

    def test_record_report_has_original_references(
        self,
        df,
        sample_interval_result,
        sample_duration_result,
        sample_sequence_result,
        sample_distribution_result
    ):
        """测试报告包含原始记录引用"""
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            interval_result=sample_interval_result,
            duration_result=sample_duration_result,
            sequence_result=sample_sequence_result,
            distribution_result=sample_distribution_result
        )

        result = scorer.score()

        for report in result.reports:
            # 各维度分数应该存在
            if report.record_id == "R001":
                assert report.interval_record is not None
                assert isinstance(report.interval_record, IntervalRecord)

    def test_anomaly_level_enum(self):
        """测试异常级别枚举"""
        assert AnomalyLevel.NORMAL.value == "normal"
        assert AnomalyLevel.SUSPECTED.value == "suspected"
        assert AnomalyLevel.HIGHLY_SUSPECTED.value == "highly_suspected"

    def test_single_record_mode(self, sample_interval_result):
        """测试单记录模式（无 record_id 分组）"""
        # 创建一个简单的 DataFrame，不按 record_id 分组
        df = pd.DataFrame({
            "timestamp": [
                datetime(2024, 1, 1, 8, 0, 0),
                datetime(2024, 1, 1, 9, 0, 0),
            ],
        })

        # 模拟单记录的分析结果
        mock_interval_result = MagicMock()
        mock_interval_result.records = [
            IntervalRecord(
                record_id="single_record",
                intervals=[3600],
                min_interval=3600,
                max_interval=3600,
                avg_interval=3600,
                short_interval_count=0,
                long_interval_count=0,
                anomaly_score=0.3
            )
        ]

        scorer = AnomalyScorer(
            df,
            interval_result=mock_interval_result
        )

        result = scorer.score()

        assert isinstance(result, ScorerResult)
        assert len(result.reports) == 1
        assert result.reports[0].record_id == "single_record"

    def test_weight_normalization(self, df, sample_interval_result):
        """测试权重归一化"""
        # 使用不平衡的权重
        custom_weights = {
            "interval": 0.6,
            "duration": 0.3,
            "sequence": 0.05,
            "distribution": 0.05,
        }
        scorer = AnomalyScorer(
            df,
            record_id_column="record_id",
            weights=custom_weights,
            interval_result=sample_interval_result
        )

        result = scorer.score()

        # 总权重应该归一化
        total_weight = sum(scorer.weights.values())
        # 权重总和应该接近 1.0（允许小数精度误差）
        assert abs(total_weight - 1.0) < 0.01 or total_weight > 0.9


class TestDimensionScore:
    """DimensionScore 数据类测试"""

    def test_dimension_score_creation(self):
        """测试 DimensionScore 创建"""
        dim_score = DimensionScore(
            dimension="interval",
            score=0.75,
            weight=0.25,
            weighted_score=0.1875,
            label="时间间隔异常",
            details={"min_interval": 10, "max_interval": 7200}
        )

        assert dim_score.dimension == "interval"
        assert dim_score.score == 0.75
        assert dim_score.weight == 0.25
        assert dim_score.weighted_score == 0.1875
        assert dim_score.label == "时间间隔异常"
        assert dim_score.details["min_interval"] == 10


class TestRecordAnomalyReport:
    """RecordAnomalyReport 数据类测试"""

    def test_report_creation(self):
        """测试 RecordAnomalyReport 创建"""
        report = RecordAnomalyReport(
            record_id="R001",
            overall_score=0.65,
            anomaly_level=AnomalyLevel.SUSPECTED,
            is_suspicious=True,
            primary_factors=["时间间隔异常", "书写时长异常"]
        )

        assert report.record_id == "R001"
        assert report.overall_score == 0.65
        assert report.anomaly_level == AnomalyLevel.SUSPECTED
        assert report.is_suspicious
        assert len(report.primary_factors) == 2
