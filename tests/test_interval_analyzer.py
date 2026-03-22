"""时间间隔分析器单元测试"""

import pytest
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

from src.analyzers.interval_analyzer import (
    IntervalAnalyzer,
    IntervalResult,
    IntervalRecord,
    AnomalyLevel,
)


class TestIntervalAnalyzer:
    """IntervalAnalyzer 测试类"""

    @pytest.fixture
    def normal_timestamps(self):
        """正常时间戳数据（间隔在正常范围内）"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [base_time + timedelta(hours=i) for i in range(1, 11)]
        return pd.DataFrame({
            "record_id": ["R001"] * 10,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def short_interval_timestamps(self):
        """包含异常短间隔的时间戳数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=10),   # 异常短间隔
            base_time + timedelta(seconds=20),   # 异常短间隔
            base_time + timedelta(minutes=30),
            base_time + timedelta(hours=1),
        ]
        return pd.DataFrame({
            "record_id": ["R002"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def long_interval_timestamps(self):
        """包含异常长间隔的时间戳数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(hours=1),
            base_time + timedelta(days=8),   # 异常长间隔（>7天）
            base_time + timedelta(days=8, hours=1),
        ]
        return pd.DataFrame({
            "record_id": ["R003"] * 4,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def mixed_anomaly_timestamps(self):
        """混合异常时间戳数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=5),   # 极端短
            base_time + timedelta(seconds=15),  # 短
            base_time + timedelta(days=10),     # 极端长
            base_time + timedelta(days=10, seconds=30),
        ]
        return pd.DataFrame({
            "record_id": ["R004"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def multi_record_timestamps(self):
        """多记录时间戳数据"""
        records = []
        base_time = datetime(2024, 1, 1, 8, 0, 0)

        # 正常记录
        for i in range(5):
            records.append({
                "record_id": "N001",
                "timestamp": base_time + timedelta(hours=i)
            })

        # 异常短间隔记录
        for i in range(4):
            records.append({
                "record_id": "A001",
                "timestamp": base_time + timedelta(seconds=i * 10)
            })

        # 异常长间隔记录
        records.append({"record_id": "A002", "timestamp": base_time})
        records.append({"record_id": "A002", "timestamp": base_time + timedelta(days=10)})

        return pd.DataFrame(records)

    # ===== 基本功能测试 =====

    def test_analyze_normal_data(self, normal_timestamps):
        """测试分析正常时间戳数据"""
        analyzer = IntervalAnalyzer(
            normal_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert isinstance(result, IntervalResult)
        assert len(result.records) == 1  # 所有行有相同record_id，合并为1条记录

        # 正常数据应该有较低的异常分数
        for record in result.records:
            assert record.anomaly_score < 0.3

    def test_analyze_short_intervals(self, short_interval_timestamps):
        """测试检测异常短间隔"""
        analyzer = IntervalAnalyzer(
            short_interval_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 应该检测到多个异常短的间隔
        assert record.short_interval_count == 2
        assert record.min_interval < 30  # 小于默认阈值
        assert record.anomaly_score > 0

    def test_analyze_long_intervals(self, long_interval_timestamps):
        """测试检测异常长间隔"""
        analyzer = IntervalAnalyzer(
            long_interval_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 应该检测到异常长的间隔
        assert record.long_interval_count == 1
        assert record.max_interval > 604800  # 大于7天阈值

    def test_analyze_mixed_anomalies(self, mixed_anomaly_timestamps):
        """测试混合异常检测"""
        analyzer = IntervalAnalyzer(
            mixed_anomaly_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 应该同时检测到短间隔和长间隔异常
        assert record.short_interval_count >= 2
        assert record.long_interval_count >= 1
        # 混合异常应该有较高分数
        assert record.anomaly_score >= 0.3

    def test_analyze_multi_records(self, multi_record_timestamps):
        """测试多记录分析"""
        analyzer = IntervalAnalyzer(
            multi_record_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该有3条记录：N001, A001, A002
        assert len(result.records) == 3

        # 找到异常记录
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 2

    # ===== 阈值测试 =====

    def test_custom_min_threshold(self, short_interval_timestamps):
        """测试自定义最小间隔阈值"""
        # 设置阈值为1秒，这样10秒间隔就是正常的
        analyzer = IntervalAnalyzer(
            short_interval_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id",
            min_interval_threshold=1.0
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 由于阈值为1秒，10秒间隔不算异常短
        # 只有2秒算异常短
        assert record.short_interval_count == 0

    def test_custom_max_threshold(self, long_interval_timestamps):
        """测试自定义最大间隔阈值"""
        # 设置阈值为1天，这样8天间隔就是正常的
        analyzer = IntervalAnalyzer(
            long_interval_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id",
            max_interval_threshold=86400  # 1天
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 8天 > 1天阈值
        assert record.long_interval_count == 1

    # ===== 功能方法测试 =====

    def test_get_anomaly_records(self, mixed_anomaly_timestamps):
        """测试获取异常记录"""
        analyzer = IntervalAnalyzer(
            mixed_anomaly_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        # 默认阈值
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 1

        # 高阈值
        high_threshold_records = analyzer.get_anomaly_records(threshold=0.9)
        assert len(high_threshold_records) <= len(anomaly_records)

    def test_get_records_by_level(self, multi_record_timestamps):
        """测试按异常级别获取记录"""
        analyzer = IntervalAnalyzer(
            multi_record_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        normal_records = analyzer.get_records_by_level(AnomalyLevel.NORMAL)
        suspected_records = analyzer.get_records_by_level(AnomalyLevel.SUSPECTED)
        highly_suspected_records = analyzer.get_records_by_level(AnomalyLevel.HIGHLY_SUSPECTED)

        # 所有记录应该被分类
        total = len(normal_records) + len(suspected_records) + len(highly_suspected_records)
        assert total == 3

        # 级别之间不应该有重叠
        assert len(set(r.record_id for r in normal_records) &
                   set(r.record_id for r in suspected_records)) == 0

    def test_to_dataframe(self, multi_record_timestamps):
        """测试结果转换为DataFrame"""
        analyzer = IntervalAnalyzer(
            multi_record_timestamps,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        df = analyzer.to_dataframe()

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "anomaly_score" in df.columns
        assert "min_interval" in df.columns
        assert "max_interval" in df.columns
        assert len(df) == 3  # 3条记录

    # ===== 边界条件测试 =====

    def test_single_timestamp(self):
        """测试单条时间戳（无法计算间隔）"""
        df = pd.DataFrame({
            "record_id": ["R001"],
            "timestamp": [datetime(2024, 1, 1, 8, 0, 0)],
        })

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]
        assert record.intervals == []
        assert record.anomaly_score == 0.0

    def test_empty_dataframe(self):
        """测试空DataFrame"""
        df = pd.DataFrame(columns=["record_id", "timestamp"])

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 0
        assert result.overall_anomaly_score == 0.0

    def test_no_record_id_column(self, normal_timestamps):
        """测试无record_id列（全局分析）"""
        # 删除record_id列
        df = normal_timestamps.drop(columns=["record_id"])

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp"
        )
        result = analyzer.analyze()

        # 应该作为单记录分析
        assert len(result.records) == 1
        assert result.records[0].record_id == "single_record"

    def test_missing_timestamp_column(self):
        """测试缺少时间戳列"""
        df = pd.DataFrame({
            "record_id": ["R001", "R002"],
            "value": [1, 2],
        })

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该返回错误
        assert "error" in result.summary

    # ===== 分数计算测试 =====

    def test_extreme_short_interval_penalty(self):
        """测试极端短间隔的惩罚"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(seconds=1),  # 极端短
            base_time + timedelta(seconds=2),  # 极端短
        ]
        df = pd.DataFrame({
            "record_id": ["R001"] * 3,
            "timestamp": timestamps,
        })

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 2个极端短间隔应该触发惩罚
        assert record.short_interval_count == 2
        # 分数应该明显高于仅有短间隔的情况
        assert record.anomaly_score > 0.5

    def test_extreme_long_interval_penalty(self):
        """测试极端长间隔的惩罚"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        timestamps = [
            base_time,
            base_time + timedelta(days=30),  # 极端长
        ]
        df = pd.DataFrame({
            "record_id": ["R001"] * 2,
            "timestamp": timestamps,
        })

        analyzer = IntervalAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 极端长间隔应该触发惩罚
        assert record.long_interval_count == 1
        assert record.anomaly_score > 0.3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])