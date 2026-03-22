"""数据加载器单元测试"""

import os
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from src.loaders import CSVDataLoader, ExcelDataLoader


class TestCSVDataLoader:
    """CSV 加载器测试类"""

    def test_load_valid_csv(self):
        """测试加载有效的 CSV 文件"""
        # 创建测试数据
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"],
            "content": ["病历1", "病历2", "病历3"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            result = loader.load()

            assert result is not None
            assert len(result) == 3
            assert loader.timestamp_col == "create_time"
            assert loader.get_record_count() == 3
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_auto_detect_column(self):
        """测试自动检测时间戳列"""
        data = {
            "patient_id": [1, 2],
            "createTime": ["2024-01-01 08:00:00", "2024-01-01 09:00:00"],
            "diagnosis": ["诊断1", "诊断2"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "createTime"
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_chinese_column(self):
        """测试中文列名"""
        data = {
            "患者ID": [1, 2],
            "书写时间": ["2024-01-01 07:30:00", "2024-01-01 08:30:00"],
            "病历内容": ["内容1", "内容2"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "书写时间"
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_specified_column(self):
        """测试指定时间戳列"""
        data = {
            "id": [1, 2],
            "timestamp": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
            "notes": ["注1", "注2"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path, timestamp_column="timestamp")
            result = loader.load()

            assert loader.timestamp_col == "timestamp"
        finally:
            os.unlink(temp_path)

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = CSVDataLoader("/nonexistent/path/file.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_load_csv_without_timestamp_column(self):
        """测试加载没有时间戳列的 CSV"""
        data = {
            "id": [1, 2, 3],
            "name": ["张三", "李四", "王五"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            with pytest.raises(ValueError) as exc_info:
                loader.load()
            assert "检测到时间戳列" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_get_time_range(self):
        """测试获取时间范围"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 08:00:00", "2024-01-01 12:00:00", "2024-01-01 18:00:00"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            loader.load()

            min_time, max_time = loader.get_time_range()
            assert min_time is not None
            assert max_time is not None
            assert min_time < max_time
        finally:
            os.unlink(temp_path)

    def test_filter_by_time_range(self):
        """测试按时间范围过滤"""
        data = {
            "id": [1, 2, 3, 4],
            "create_time": [
                "2024-01-01 08:00:00",
                "2024-01-01 12:00:00",
                "2024-01-01 18:00:00",
                "2024-01-02 08:00:00"
            ]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            loader.load()

            # 过滤 2024-01-01 全天
            filtered = loader.filter_by_time_range(
                start_time=datetime(2024, 1, 1, 0, 0, 0),
                end_time=datetime(2024, 1, 1, 23, 59, 59)
            )
            assert len(filtered) == 3
        finally:
            os.unlink(temp_path)

    def test_validate_timestamp_format(self):
        """测试时间戳格式验证"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            df.to_csv(f, index=False)
            temp_path = f.name

        try:
            loader = CSVDataLoader(temp_path)
            loader.load()

            is_valid, errors = loader.validate_timestamp_format()
            assert is_valid is True
            assert len(errors) == 0
        finally:
            os.unlink(temp_path)


class TestExcelDataLoader:
    """Excel 加载器测试类"""

    def test_load_valid_xlsx(self):
        """测试加载有效的 xlsx 文件"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"],
            "content": ["病历1", "病历2", "病历3"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            result = loader.load()

            assert result is not None
            assert len(result) == 3
            assert loader.timestamp_col == "create_time"
            assert loader.get_record_count() == 3
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_load_xlsx_with_auto_detect_column(self):
        """测试自动检测时间戳列"""
        data = {
            "patient_id": [1, 2],
            "createTime": ["2024-01-01 08:00:00", "2024-01-01 09:00:00"],
            "diagnosis": ["诊断1", "诊断2"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "createTime"
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_load_xlsx_with_chinese_column(self):
        """测试中文列名"""
        data = {
            "患者ID": [1, 2],
            "书写时间": ["2024-01-01 07:30:00", "2024-01-01 08:30:00"],
            "病历内容": ["内容1", "内容2"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "书写时间"
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = ExcelDataLoader("/nonexistent/path/file.xlsx")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_load_xlsx_without_timestamp_column(self):
        """测试加载没有时间戳列的 Excel"""
        data = {
            "id": [1, 2, 3],
            "name": ["张三", "李四", "王五"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            with pytest.raises(ValueError) as exc_info:
                loader.load()
            assert "检测到时间戳列" in str(exc_info.value)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_get_time_range(self):
        """测试获取时间范围"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 08:00:00", "2024-01-01 12:00:00", "2024-01-01 18:00:00"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            loader.load()

            min_time, max_time = loader.get_time_range()
            assert min_time is not None
            assert max_time is not None
            assert min_time < max_time
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_filter_by_time_range(self):
        """测试按时间范围过滤"""
        data = {
            "id": [1, 2, 3, 4],
            "create_time": [
                "2024-01-01 08:00:00",
                "2024-01-01 12:00:00",
                "2024-01-01 18:00:00",
                "2024-01-02 08:00:00"
            ]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            loader.load()

            filtered = loader.filter_by_time_range(
                start_time=datetime(2024, 1, 1, 0, 0, 0),
                end_time=datetime(2024, 1, 1, 23, 59, 59)
            )
            assert len(filtered) == 3
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_validate_timestamp_format(self):
        """测试时间戳格式验证"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            loader = ExcelDataLoader(temp_path)
            loader.load()

            is_valid, errors = loader.validate_timestamp_format()
            assert is_valid is True
            assert len(errors) == 0
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_get_sheet_names(self):
        """测试获取工作表名称列表"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"]
        }
        df = pd.DataFrame(data)

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            temp_path = f.name

        try:
            # 先写入并关闭文件
            with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
                df.to_excel(writer, sheet_name="Sheet1", index=False)

            # 再打开读取 sheet names
            sheet_names = ExcelDataLoader.get_sheet_names(temp_path)
            assert "Sheet1" in sheet_names
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


class TestLoadIntegration:
    """加载器集成测试"""

    def test_csv_and_excel_consistency(self):
        """测试 CSV 和 Excel 加载结果一致性"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"],
            "content": ["病历1", "病历2", "病历3"]
        }
        df = pd.DataFrame(data)

        # 保存为 CSV
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            csv_path = f.name
            df.to_csv(f, index=False)

        # 保存为 Excel
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            xlsx_path = f.name

        try:
            with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)

            # 加载两种格式
            csv_loader = CSVDataLoader(csv_path)
            xlsx_loader = ExcelDataLoader(xlsx_path)

            csv_df = csv_loader.load()
            xlsx_df = xlsx_loader.load()

            # 验证记录数一致
            assert len(csv_df) == len(xlsx_df)

            # 验证时间戳列一致
            assert csv_loader.timestamp_col == xlsx_loader.timestamp_col

            # 验证时间范围一致
            csv_min, csv_max = csv_loader.get_time_range()
            xlsx_min, xlsx_max = xlsx_loader.get_time_range()
            assert csv_min == xlsx_min
            assert csv_max == xlsx_max
        finally:
            os.unlink(csv_path)
            if os.path.exists(xlsx_path):
                os.unlink(xlsx_path)