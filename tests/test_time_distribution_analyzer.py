"""时间分布异常检测器单元测试"""

import pytest
from datetime import datetime, timedelta

import pandas as pd

from src.analyzers.time_distribution_analyzer import (
    TimeDistributionAnalyzer,
    TimeDistributionResult,
)


class TestTimeDistributionAnalyzer:
    """TimeDistributionAnalyzer 测试类"""

    @pytest.fixture
    def normal_work_hours_data(self):
        """正常工作时间内（周一至周五，白天）的数据"""
        # 周一 2024-01-08 是工作日
        base_date = datetime(2024, 1, 8, 8, 0, 0)  # 周一
        timestamps = [
            base_date,
            base_date + timedelta(hours=1),
            base_date + timedelta(hours=2),
            base_date + timedelta(hours=3),
            base_date + timedelta(hours=4),
        ]
        return pd.DataFrame({
            "record_id": ["R001"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def night_time_data(self):
        """深夜（22:00-06:00）操作数据 - 高度异常"""
        # 深夜操作
        base_date = datetime(2024, 1, 8, 23, 0, 0)  # 周一深夜
        timestamps = [
            base_date,
            base_date + timedelta(minutes=30),
            base_date + timedelta(hours=1),
            base_date + timedelta(hours=2),
            base_date + timedelta(hours=3),
        ]
        return pd.DataFrame({
            "record_id": ["R002"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def weekend_data(self):
        """周末操作数据 - 异常"""
        # 2024-01-13 是周六
        base_date = datetime(2024, 1, 13, 10, 0, 0)  # 周六
        timestamps = [
            base_date,
            base_date + timedelta(hours=1),
            base_date + timedelta(hours=2),
            base_date + timedelta(hours=3),
            base_date + timedelta(hours=4),
        ]
        return pd.DataFrame({
            "record_id": ["R003"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def mixed_night_and_weekend_data(self):
        """混合异常：深夜 + 周末"""
        # 2024-01-14 是周日
        base_date = datetime(2024, 1, 14, 23, 30, 0)  # 周日深夜
        timestamps = [
            base_date,
            base_date + timedelta(hours=1),
            base_date + timedelta(hours=2),
            base_date + timedelta(hours=3),
            base_date + timedelta(hours=4),
        ]
        return pd.DataFrame({
            "record_id": ["R004"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def early_morning_data(self):
        """凌晨（06:00-08:00）操作数据"""
        base_date = datetime(2024, 1, 8, 6, 30, 0)  # 周一凌晨
        timestamps = [
            base_date,
            base_date + timedelta(minutes=30),
            base_date + timedelta(hours=1),
            base_date + timedelta(hours=2),
            base_date + timedelta(hours=3),
        ]
        return pd.DataFrame({
            "record_id": ["R005"] * 5,
            "timestamp": timestamps,
        })

    @pytest.fixture
    def multi_record_data(self):
        """多记录数据"""
        records = []
        base_time = datetime(2024, 1, 8, 8, 0, 0)  # 周一

        # 正常记录
        for i in range(5):
            records.append({
                "record_id": "N001",
                "timestamp": base_time + timedelta(hours=i)
            })

        # 深夜异常记录
        night_base = datetime(2024, 1, 8, 23, 0, 0)
        for i in range(4):
            records.append({
                "record_id": "A001",
                "timestamp": night_base + timedelta(minutes=i * 30)
            })

        # 周末异常记录
        weekend_base = datetime(2024, 1, 13, 10, 0, 0)  # 周六
        for i in range(4):
            records.append({
                "record_id": "A002",
                "timestamp": weekend_base + timedelta(hours=i)
            })

        return pd.DataFrame(records)

    # ===== 基本功能测试 =====

    def test_analyze_normal_data(self, normal_work_hours_data):
        """测试分析正常工作时间数据"""
        analyzer = TimeDistributionAnalyzer(
            normal_work_hours_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert isinstance(result, TimeDistributionResult)
        assert len(result.records) == 1

        record = result.records[0]
        # 正常数据应该有较低的异常分数
        assert record.anomaly_score < 0.3
        # 工作时间操作应该是主要部分
        assert record.working_hours_count >= 4

    def test_analyze_night_time_data(self, night_time_data):
        """测试检测深夜异常"""
        analyzer = TimeDistributionAnalyzer(
            night_time_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 深夜数据应该有较高分数
        assert record.night_count >= 4
        assert record.anomaly_score >= 0.2
        assert record.is_night_anomaly is True

    def test_analyze_weekend_data(self, weekend_data):
        """测试检测周末异常"""
        analyzer = TimeDistributionAnalyzer(
            weekend_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 周末数据应该被标记
        assert record.weekend_count >= 4
        assert record.weekend_ratio >= 0.8
        assert record.anomaly_score >= 0.1
        assert record.is_weekend_anomaly is True

    def test_analyze_mixed_anomaly(self, mixed_night_and_weekend_data):
        """测试混合异常检测（深夜+周末）"""
        analyzer = TimeDistributionAnalyzer(
            mixed_night_and_weekend_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]

        # 混合异常应该有更高分数
        assert record.is_night_anomaly is True
        # 只有周日23:30算周末,其余是周一凌晨,所以weekend_count=1
        assert record.weekend_count == 1
        assert record.anomaly_score >= 0.3

    def test_analyze_multi_records(self, multi_record_data):
        """测试多记录分析"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该有3条记录：N001, A001, A002
        assert len(result.records) == 3

        # 找到异常记录
        # A001 (深夜异常) 会被检测到
        # A002 (周六白天工作) 不会触发夜间或周末异常(阈值0.2不算)
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 1

    # ===== 时段分布测试 =====

    def test_hour_distribution(self, night_time_data):
        """测试小时分布统计"""
        analyzer = TimeDistributionAnalyzer(
            night_time_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]

        # 验证小时分布包含所有24小时
        assert len(record.hour_distribution) == 24
        # 深夜时段应该有数据
        assert record.hour_distribution[23] >= 1

    def test_period_counts(self, normal_work_hours_data):
        """测试各时段操作次数统计"""
        analyzer = TimeDistributionAnalyzer(
            normal_work_hours_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]

        # 工作时间应该有最多操作
        assert record.working_hours_count >= 4
        # 夜间和凌晨应该为0
        assert record.night_count == 0
        assert record.early_morning_count == 0

    # ===== 阈值测试 =====

    def test_custom_night_threshold(self, night_time_data):
        """测试自定义夜间比例阈值"""
        # 设置阈值为1.0（100%），这样就不会标记为异常
        analyzer = TimeDistributionAnalyzer(
            night_time_data,
            timestamp_column="timestamp",
            record_id_column="record_id",
            night_ratio_threshold=1.0
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 由于阈值为1.0，不应该标记为夜间异常
        assert record.is_night_anomaly is False

    def test_custom_weekend_threshold(self, weekend_data):
        """测试自定义周末比例阈值"""
        # 设置阈值为1.0
        analyzer = TimeDistributionAnalyzer(
            weekend_data,
            timestamp_column="timestamp",
            record_id_column="record_id",
            weekend_ratio_threshold=1.0
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 不应该标记为周末异常
        assert record.is_weekend_anomaly is False

    # ===== 功能方法测试 =====

    def test_get_anomaly_records(self, multi_record_data):
        """测试获取异常记录"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        # 默认阈值
        anomaly_records = analyzer.get_anomaly_records()
        assert len(anomaly_records) >= 1

        # 高阈值
        high_threshold_records = analyzer.get_anomaly_records(threshold=0.9)
        assert len(high_threshold_records) <= len(anomaly_records)

    def test_get_night_only_anomalies(self, multi_record_data):
        """测试仅获取夜间异常记录"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        night_anomalies = analyzer.get_anomaly_records(night_only=True)

        for record in night_anomalies:
            assert record.is_night_anomaly is True

    def test_get_weekend_only_anomalies(self, multi_record_data):
        """测试仅获取周末异常记录"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        weekend_anomalies = analyzer.get_anomaly_records(weekend_only=True)

        for record in weekend_anomalies:
            assert record.is_weekend_anomaly is True

    def test_to_dataframe(self, multi_record_data):
        """测试结果转换为DataFrame"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        df = analyzer.to_dataframe()

        assert isinstance(df, pd.DataFrame)
        assert "record_id" in df.columns
        assert "anomaly_score" in df.columns
        assert "night_ratio" in df.columns
        assert "weekend_ratio" in df.columns
        assert "is_night_anomaly" in df.columns
        assert "is_weekend_anomaly" in df.columns
        assert len(df) == 3  # 3条记录

    def test_get_hour_distribution_chart_data(self, multi_record_data):
        """测试获取可视化图表数据"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )

        chart_data = analyzer.get_hour_distribution_chart_data()

        assert "hour_distribution" in chart_data
        assert "day_distribution" in chart_data
        assert "period_stats" in chart_data
        assert "department_baseline" in chart_data

        # 验证小时分布有24小时数据
        assert len(chart_data["hour_distribution"]) == 24

    # ===== 边界条件测试 =====

    def test_single_timestamp(self):
        """测试单条时间戳"""
        df = pd.DataFrame({
            "record_id": ["R001"],
            "timestamp": [datetime(2024, 1, 8, 10, 0, 0)],  # 周一工作时间
        })

        analyzer = TimeDistributionAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 1
        record = result.records[0]
        assert record.total_operations == 1
        assert record.anomaly_score == 0.0

    def test_empty_dataframe(self):
        """测试空DataFrame"""
        df = pd.DataFrame(columns=["record_id", "timestamp"])

        analyzer = TimeDistributionAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        assert len(result.records) == 0
        assert result.overall_anomaly_score == 0.0

    def test_no_record_id_column(self, normal_work_hours_data):
        """测试无record_id列（全局分析）"""
        df = normal_work_hours_data.drop(columns=["record_id"])

        analyzer = TimeDistributionAnalyzer(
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

        analyzer = TimeDistributionAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 应该返回错误
        assert "error" in result.summary

    # ===== 全局分布统计测试 =====

    def test_global_hour_distribution(self, multi_record_data):
        """测试全局小时分布"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 验证全局小时分布
        assert len(result.global_hour_distribution) == 24
        # 验证有数据
        assert sum(result.global_hour_distribution.values()) > 0

    def test_global_day_distribution(self, multi_record_data):
        """测试全局星期分布"""
        analyzer = TimeDistributionAnalyzer(
            multi_record_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        # 验证全局星期分布
        assert len(result.global_day_distribution) == 7
        day_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        assert set(result.global_day_distribution.keys()) == set(day_names)

    # ===== 异常分数计算测试 =====

    def test_high_night_ratio_score(self):
        """测试高深夜比例的高分数"""
        # 从周一22:00开始，连续8小时都在深夜时段(22:00-06:00)
        base_date = datetime(2024, 1, 8, 22, 0, 0)
        timestamps = [base_date + timedelta(hours=i) for i in range(8)]

        df = pd.DataFrame({
            "record_id": ["R001"] * 8,
            "timestamp": timestamps,
        })

        analyzer = TimeDistributionAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 8小时都在深夜(22:00-06:00)，night_ratio=1.0
        assert record.night_ratio == 1.0
        assert record.anomaly_score >= 0.3

    def test_high_weekend_ratio_score(self):
        """测试高周末比例的高分数"""
        # 连续两周的周末
        base_date1 = datetime(2024, 1, 13, 10, 0, 0)  # 周六
        base_date2 = datetime(2024, 1, 14, 10, 0, 0)  # 周日
        base_date3 = datetime(2024, 1, 20, 10, 0, 0)  # 周六
        base_date4 = datetime(2024, 1, 21, 10, 0, 0)  # 周日

        timestamps = (
            [base_date1 + timedelta(hours=i) for i in range(5)] +
            [base_date2 + timedelta(hours=i) for i in range(5)] +
            [base_date3 + timedelta(hours=i) for i in range(5)] +
            [base_date4 + timedelta(hours=i) for i in range(5)]
        )

        df = pd.DataFrame({
            "record_id": ["R001"] * 20,
            "timestamp": timestamps,
        })

        analyzer = TimeDistributionAnalyzer(
            df,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 全部是周末
        assert record.weekend_ratio == 1.0
        assert record.anomaly_score >= 0.3

    def test_early_morning_anomaly_detection(self, early_morning_data):
        """测试凌晨时段的检测"""
        analyzer = TimeDistributionAnalyzer(
            early_morning_data,
            timestamp_column="timestamp",
            record_id_column="record_id"
        )
        result = analyzer.analyze()

        record = result.records[0]
        # 06:00-08:00 属于凌晨，06:30, 07:00, 07:30 共3个操作
        assert record.early_morning_count == 3
        # 06:00-08:00 不算深夜，不触发夜间异常
        assert record.is_night_anomaly is False
        # 白天工作为主，无异常分数
        assert record.anomaly_score == 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
