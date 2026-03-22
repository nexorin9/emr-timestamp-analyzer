"""数据库加载器单元测试"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
import numpy as np

from src.loaders.db_loader import (
    MySQLLoader,
    PostgreSQLLoader,
    SQLiteLoader,
    MockDBLoader,
    create_db_loader,
    DBConnectionError,
    DBQueryError,
    BaseDBLoader,
)


class TestMockDBLoader:
    """Mock 数据库加载器测试"""

    def test_load_with_default_data(self):
        """测试加载默认模拟数据"""
        loader = MockDBLoader()
        df = loader.load()

        assert df is not None
        assert len(df) > 0
        assert "create_time" in df.columns

    def test_load_with_custom_data(self):
        """测试加载自定义模拟数据"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        data = {
            "id": [1, 2, 3],
            "patient_id": ["P001", "P002", "P003"],
            "create_time": [
                base_time + timedelta(hours=i) for i in range(3)
            ],
        }
        custom_df = pd.DataFrame(data)

        loader = MockDBLoader(mock_data=custom_df)
        df = loader.load()

        assert len(df) == 3
        assert loader.timestamp_column == "create_time"

    def test_get_record_count(self):
        """测试获取记录数"""
        loader = MockDBLoader()
        count = loader.get_record_count()
        assert count == loader.get_record_count()

    def test_get_time_range(self):
        """测试获取时间范围"""
        loader = MockDBLoader()
        loader.load()
        start_time, end_time = loader.get_time_range()
        assert start_time is not None
        assert end_time is not None
        assert start_time <= end_time

    def test_filter_by_time_range(self):
        """测试按时间范围过滤"""
        loader = MockDBLoader()
        df = loader.load()

        start_time = df[loader.timestamp_column].min()
        end_time = df[loader.timestamp_column].max()
        mid_time = start_time + (end_time - start_time) / 2

        filtered = loader.filter_by_time_range(
            start_time=start_time,
            end_time=mid_time
        )

        assert len(filtered) <= len(df)
        assert all(filtered[loader.timestamp_column] <= mid_time)

    def test_build_query(self):
        """测试 SQL 查询构建"""
        loader = MockDBLoader(table_name="test_table")
        query = loader.build_query(
            columns=["id", "create_time"],
            where_clause="department = '内科'",
            order_by="create_time DESC",
            limit=100
        )

        assert "SELECT id, create_time" in query
        assert "FROM test_table" in query
        assert "WHERE department = '内科'" in query
        assert "ORDER BY create_time DESC" in query
        assert "LIMIT 100" in query

    def test_build_query_without_options(self):
        """测试最小化查询构建"""
        loader = MockDBLoader(table_name="test_table")
        query = loader.build_query()

        assert query == "SELECT * FROM test_table"


class TestSQLiteLoader:
    """SQLite 加载器测试（使用内存数据库）"""

    def test_in_memory_database(self):
        """测试内存数据库创建"""
        loader = SQLiteLoader(db_path=":memory:", table_name="emr")
        assert loader.database == ":memory:"

    def test_create_db_loader_factory(self):
        """测试工厂函数创建 SQLite"""
        loader = create_db_loader("sqlite", db_path=":memory:")
        assert isinstance(loader, SQLiteLoader)


class TestCreateDBLoader:
    """工厂函数测试"""

    def test_create_mysql_loader(self):
        """测试创建 MySQL 加载器"""
        loader = create_db_loader(
            "mysql",
            host="localhost",
            port=3306,
            user="root",
            password="password",
            database="test_db"
        )
        assert isinstance(loader, MySQLLoader)

    def test_create_postgresql_loader(self):
        """测试创建 PostgreSQL 加载器"""
        loader = create_db_loader(
            "postgresql",
            host="localhost",
            port=5432,
            user="postgres",
            password="password",
            database="test_db"
        )
        assert isinstance(loader, PostgreSQLLoader)

    def test_create_sqlite_loader(self):
        """测试创建 SQLite 加载器"""
        loader = create_db_loader("sqlite", db_path=":memory:")
        assert isinstance(loader, SQLiteLoader)

    def test_create_mock_loader(self):
        """测试创建 Mock 加载器"""
        loader = create_db_loader("mock")
        assert isinstance(loader, MockDBLoader)

    def test_invalid_db_type(self):
        """测试无效数据库类型"""
        with pytest.raises(ValueError) as exc_info:
            create_db_loader("invalid_db")
        assert "不支持的数据库类型" in str(exc_info.value)


class TestDBLoaderIntegration:
    """集成测试（使用 Mock 数据）"""

    def test_full_workflow(self):
        """测试完整工作流程"""
        # 创建模拟数据
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        data = {
            "id": list(range(1, 11)),
            "patient_id": [f"P{i:04d}" for i in range(1, 11)],
            "create_time": [
                base_time + timedelta(hours=i) for i in range(10)
            ],
            "department": np.random.choice(
                ["内科", "外科", "儿科", "妇产科"],
                10
            ),
        }
        mock_df = pd.DataFrame(data)

        # 创建加载器
        loader = MockDBLoader(
            mock_data=mock_df,
            table_name="emr_records",
            timestamp_column="create_time"
        )

        # 加载数据
        df = loader.load()
        assert len(df) == 10
        assert loader.timestamp_column == "create_time"

        # 获取统计信息
        count = loader.get_record_count()
        assert count == 10

        start_time, end_time = loader.get_time_range()
        assert start_time is not None
        assert end_time is not None

    def test_dataframe_property(self):
        """测试 dataframe 属性（懒加载）"""
        loader = MockDBLoader()
        # 未调用 load 时也能获取 dataframe
        df1 = loader.dataframe
        df2 = loader.dataframe
        # 验证返回的是同一个对象（懒加载）
        assert df1 is df2


class TestBaseDBLoader:
    """基类测试"""

    def test_base_class_abstract(self):
        """验证 BaseDBLoader 是抽象类"""
        with pytest.raises(TypeError):
            BaseDBLoader()

    def test_custom_timestamp_column(self):
        """测试自定义时间戳列"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        data = {
            "id": [1, 2, 3],
            "event_time": [base_time + timedelta(hours=i) for i in range(3)],
            "content": ["病历1", "病历2", "病历3"],
        }
        mock_df = pd.DataFrame(data)

        loader = MockDBLoader(
            mock_data=mock_df,
            timestamp_column="event_time"
        )
        df = loader.load()

        assert loader.timestamp_column == "event_time"
        assert "event_time" in df.columns


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
