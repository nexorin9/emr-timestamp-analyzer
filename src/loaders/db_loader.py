"""数据库加载器模块

支持从 MySQL、PostgreSQL、SQLite 数据库读取病历时间戳数据。
使用连接池管理连接，支持可配置的 SQL 查询模板。
"""

import os
from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import Optional, List, Dict, Any, Generator
from pathlib import Path

import pandas as pd

from ..config import config
from ..utils import detect_timestamp_column, validate_dataframe


class DBConnectionError(Exception):
    """数据库连接错误"""
    pass


class DBQueryError(Exception):
    """数据库查询错误"""
    pass


class BaseDBLoader(ABC):
    """数据库加载器基类"""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 3306,
        user: str = "root",
        password: str = "",
        database: str = "emr_db",
        table_name: str = "emr_records",
        timestamp_column: Optional[str] = None,
        id_column: str = "id",
        **kwargs
    ):
        """
        初始化数据库加载器

        Args:
            host: 数据库主机地址
            port: 数据库端口
            user: 数据库用户名
            password: 数据库密码
            database: 数据库名
            table_name: 病历记录表名
            timestamp_column: 时间戳列名（可选，会自动检测）
            id_column: 记录ID列名
            **kwargs: 其他数据库特定参数
        """
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.table_name = table_name
        self.timestamp_column = timestamp_column
        self.id_column = id_column
        self.extra_params = kwargs
        self._connection = None
        self._df: Optional[pd.DataFrame] = None

    @abstractmethod
    def _create_connection(self):
        """创建数据库连接（子类实现）"""
        pass

    @abstractmethod
    def _close_connection(self):
        """关闭数据库连接（子类实现）"""
        pass

    @contextmanager
    def get_connection(self) -> Generator:
        """
        获取数据库连接的上下文管理器

        Yields:
            数据库连接对象
        """
        conn = self._create_connection()
        try:
            yield conn
        finally:
            self._close_connection()

    def build_query(
        self,
        columns: Optional[List[str]] = None,
        where_clause: Optional[str] = None,
        order_by: Optional[str] = None,
        limit: Optional[int] = None
    ) -> str:
        """
        构建 SQL 查询语句

        Args:
            columns: 要查询的列名列表（None 表示所有列）
            where_clause: WHERE 子句
            order_by: ORDER BY 子句
            limit: 限制返回行数

        Returns:
            完整的 SQL 查询语句
        """
        col_list = ", ".join(columns) if columns else "*"
        query = f"SELECT {col_list} FROM {self.table_name}"

        if where_clause:
            query += f" WHERE {where_clause}"
        if order_by:
            query += f" ORDER BY {order_by}"
        if limit:
            query += f" LIMIT {limit}"

        return query

    def load(self) -> pd.DataFrame:
        """
        从数据库加载数据

        Returns:
            包含病历时间戳数据的 DataFrame

        Raises:
            DBConnectionError: 数据库连接失败
            DBQueryError: 查询执行失败
        """
        try:
            with self.get_connection() as conn:
                # 先检测时间戳列
                if self.timestamp_column is None:
                    # 查询前几行来检测列
                    sample_query = f"SELECT * FROM {self.table_name} LIMIT 10"
                    sample_df = pd.read_sql(sample_query, conn)
                    self.timestamp_column = detect_timestamp_column(sample_df)

                if self.timestamp_column is None:
                    raise DBQueryError(
                        f"无法在表 {self.table_name} 中检测到时间戳列。"
                        f"请检查 TIMESTAMP_COLUMN_CANDIDATES 配置。"
                    )

                # 构建完整查询
                query = self.build_query(order_by=self.timestamp_column)
                self._df = pd.read_sql(query, conn)

                # 转换时间戳列
                self._df[self.timestamp_column] = pd.to_datetime(
                    self._df[self.timestamp_column],
                    errors="coerce"
                )

                # 移除解析失败的行
                null_count = self._df[self.timestamp_column].isna().sum()
                if null_count > 0:
                    self._df = self._df.dropna(subset=[self.timestamp_column])

                # 验证数据
                is_valid, errors = validate_dataframe(self._df)
                if not is_valid:
                    raise DBQueryError(f"数据验证失败: {'; '.join(errors)}")

                # 按时间戳排序
                self._df = self._df.sort_values(self.timestamp_column)

                return self._df

        except DBConnectionError:
            raise
        except DBQueryError:
            raise
        except Exception as e:
            raise DBQueryError(f"查询执行失败: {e}")

    @property
    def dataframe(self) -> pd.DataFrame:
        """获取已加载的 DataFrame"""
        if self._df is None:
            return self.load()
        return self._df

    def get_record_count(self) -> int:
        """获取记录数"""
        return len(self.dataframe)

    def get_time_range(self) -> tuple:
        """
        获取数据的时间范围

        Returns:
            (最早时间, 最晚时间)
        """
        df = self.dataframe
        if self.timestamp_column is None or df.empty:
            return None, None
        return df[self.timestamp_column].min(), df[self.timestamp_column].max()

    def filter_by_time_range(
        self,
        start_time: Optional[pd.Timestamp] = None,
        end_time: Optional[pd.Timestamp] = None
    ) -> pd.DataFrame:
        """
        按时间范围过滤数据

        Args:
            start_time: 起始时间（包含）
            end_time: 结束时间（包含）

        Returns:
            过滤后的 DataFrame
        """
        df = self.dataframe
        if self.timestamp_column is None:
            return df

        result = df.copy()
        if start_time is not None:
            result = result[result[self.timestamp_column] >= start_time]
        if end_time is not None:
            result = result[result[self.timestamp_column] <= end_time]
        return result


class MySQLLoader(BaseDBLoader):
    """MySQL 数据库加载器"""

    def _create_connection(self):
        """创建 MySQL 连接"""
        try:
            import pymysql
            from dbutils.pooled_db import PooledDB

            # 使用连接池
            pool = PooledDB(
                creator=pymysql,
                maxconnections=10,
                mincached=2,
                maxcached=5,
                blocking=True,
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                charset="utf8mb4",
                **self.extra_params
            )
            self._connection = pool
            return pool.connection()

        except ImportError:
            raise DBConnectionError(
                "请安装 pymysql 和 DBUtils: pip install pymysql dbutils"
            )
        except Exception as e:
            raise DBConnectionError(f"MySQL 连接失败: {e}")

    def _close_connection(self):
        """关闭 MySQL 连接"""
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:
                pass
            self._connection = None


class PostgreSQLLoader(BaseDBLoader):
    """PostgreSQL 数据库加载器"""

    def _create_connection(self):
        """创建 PostgreSQL 连接"""
        try:
            import psycopg2
            from dbutils.pooled_db import PooledDB

            # 使用连接池
            pool = PooledDB(
                creator=psycopg2,
                maxconnections=10,
                mincached=2,
                maxcached=5,
                blocking=True,
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                **self.extra_params
            )
            self._connection = pool
            return pool.connection()

        except ImportError:
            raise DBConnectionError(
                "请安装 psycopg2 和 DBUtils: pip install psycopg2-binary dbutils"
            )
        except Exception as e:
            raise DBConnectionError(f"PostgreSQL 连接失败: {e}")

    def _close_connection(self):
        """关闭 PostgreSQL 连接"""
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:
                pass
            self._connection = None


class SQLiteLoader(BaseDBLoader):
    """SQLite 数据库加载器"""

    def __init__(
        self,
        db_path: str = ":memory:",
        table_name: str = "emr_records",
        timestamp_column: Optional[str] = None,
        id_column: str = "id",
        **kwargs
    ):
        """
        初始化 SQLite 加载器

        Args:
            db_path: SQLite 数据库文件路径，":memory:" 表示内存数据库
            table_name: 表名
            timestamp_column: 时间戳列名
            id_column: ID 列名
        """
        # SQLite 不使用 host/port/user/password
        super().__init__(
            host="",
            port=0,
            user="",
            password="",
            database=db_path,
            table_name=table_name,
            timestamp_column=timestamp_column,
            id_column=id_column,
            **kwargs
        )

    def _create_connection(self):
        """创建 SQLite 连接"""
        try:
            import sqlite3

            conn = sqlite3.connect(self.database)
            conn.row_factory = sqlite3.Row
            return conn

        except Exception as e:
            raise DBConnectionError(f"SQLite 连接失败: {e}")

    def _close_connection(self):
        """关闭 SQLite 连接"""
        if self._connection is not None:
            try:
                self._connection.close()
            except Exception:
                pass
            self._connection = None


def create_db_loader(
    db_type: str = "mysql",
    **kwargs
) -> BaseDBLoader:
    """
    工厂函数：根据数据库类型创建对应的加载器

    Args:
        db_type: 数据库类型：mysql, postgresql, sqlite, mock
        **kwargs: 传递给加载器的参数

    Returns:
        对应的数据库加载器实例

    Raises:
        ValueError: 不支持的数据库类型
    """
    loaders = {
        "mysql": MySQLLoader,
        "postgresql": PostgreSQLLoader,
        "sqlite": SQLiteLoader,
        "mock": MockDBLoader,
    }

    db_type_lower = db_type.lower()
    if db_type_lower not in loaders:
        raise ValueError(
            f"不支持的数据库类型: {db_type}。"
            f"支持的类型: {', '.join(loaders.keys())}"
        )

    return loaders[db_type_lower](**kwargs)


class MockDBLoader(BaseDBLoader):
    """
    Mock 数据库加载器（用于测试）

    不需要真实数据库连接，返回模拟数据。
    """

    def __init__(
        self,
        mock_data: Optional[pd.DataFrame] = None,
        table_name: str = "emr_records",
        timestamp_column: Optional[str] = None,
        id_column: str = "id",
        **kwargs
    ):
        """
        初始化 Mock 加载器

        Args:
            mock_data: 模拟数据 DataFrame
            table_name: 表名
            timestamp_column: 时间戳列名
            id_column: ID 列名
        """
        super().__init__(
            host="mock",
            port=0,
            user="mock",
            password="mock",
            database="mock",
            table_name=table_name,
            timestamp_column=timestamp_column,
            id_column=id_column,
            **kwargs
        )
        self._mock_data = mock_data

    def _create_connection(self):
        """Mock 连接（不创建真实连接）"""
        class MockConnection:
            def cursor(self):
                return MockCursor()

            def close(self):
                pass

        class MockCursor:
            def execute(self, query):
                pass

            def fetchall(self):
                return []

            def close(self):
                pass

        return MockConnection()

    def _close_connection(self):
        """Mock 关闭连接"""
        pass

    def load(self) -> pd.DataFrame:
        """
        返回模拟数据

        Returns:
            模拟的 DataFrame
        """
        if self._mock_data is not None:
            self._df = self._mock_data.copy()
        else:
            # 创建默认模拟数据
            import numpy as np
            from datetime import datetime, timedelta

            base_time = datetime(2024, 1, 1, 8, 0, 0)
            n_records = 100

            data = {
                "id": list(range(1, n_records + 1)),
                "patient_id": [f"P{i:04d}" for i in range(1, n_records + 1)],
                "create_time": [
                    base_time + timedelta(hours=i) for i in range(n_records)
                ],
                "operation_type": np.random.choice(
                    ["新建", "编辑", "提交", "审核"],
                    n_records
                ),
                "department": np.random.choice(
                    ["内科", "外科", "儿科", "妇产科"],
                    n_records
                ),
            }
            self._df = pd.DataFrame(data)

        # 检测时间戳列
        if self.timestamp_column is None:
            self.timestamp_column = detect_timestamp_column(self._df)

        if self.timestamp_column is None:
            raise DBQueryError("无法检测到时间戳列")

        # 转换时间戳列
        self._df[self.timestamp_column] = pd.to_datetime(
            self._df[self.timestamp_column],
            errors="coerce"
        )

        # 验证数据
        is_valid, errors = validate_dataframe(self._df)
        if not is_valid:
            raise DBQueryError(f"数据验证失败: {'; '.join(errors)}")

        # 按时间戳排序
        self._df = self._df.sort_values(self.timestamp_column)

        return self._df
