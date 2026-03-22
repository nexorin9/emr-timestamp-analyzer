"""JSON 加载器单元测试"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from src.loaders import JSONDataLoader


class TestJSONDataLoader:
    """JSON 加载器测试类"""

    def test_load_valid_json(self):
        """测试加载有效的标准 JSON 文件"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"],
            "content": ["病历1", "病历2", "病历3"]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert result is not None
            assert len(result) == 3
            assert loader.timestamp_col == "create_time"
            assert loader.get_record_count() == 3
        finally:
            os.unlink(temp_path)

    def test_load_jsonl(self):
        """测试加载 JSON Lines 格式文件"""
        jsonl_content = (
            '{"id": 1, "create_time": "2024-01-01 10:00:00", "content": "病历1"}\n'
            '{"id": 2, "create_time": "2024-01-01 10:05:00", "content": "病历2"}\n'
            '{"id": 3, "create_time": "2024-01-01 10:10:00", "content": "病历3"}'
        )

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            f.write(jsonl_content)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert result is not None
            assert len(result) == 3
            assert loader.is_jsonl is True
            assert loader.timestamp_col == "create_time"
        finally:
            os.unlink(temp_path)

    def test_load_jsonl_with_jsonl_suffix(self):
        """测试加载 .jsonl 后缀的文件"""
        jsonl_content = (
            '{"id": 1, "create_time": "2024-01-01 10:00:00"}\n'
            '{"id": 2, "create_time": "2024-01-01 10:05:00"}'
        )

        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(jsonl_content)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert loader.is_jsonl is True
            assert len(result) == 2
        finally:
            os.unlink(temp_path)

    def test_load_json_with_auto_detect_column(self):
        """测试自动检测时间戳列"""
        data = {
            "patient_id": [1, 2],
            "createTime": ["2024-01-01 08:00:00", "2024-01-01 09:00:00"],
            "diagnosis": ["诊断1", "诊断2"]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "createTime"
        finally:
            os.unlink(temp_path)

    def test_load_json_with_chinese_column(self):
        """测试中文列名"""
        data = {
            "患者ID": [1, 2],
            "书写时间": ["2024-01-01 07:30:00", "2024-01-01 08:30:00"],
            "病历内容": ["内容1", "内容2"]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert loader.timestamp_col == "书写时间"
        finally:
            os.unlink(temp_path)

    def test_load_json_with_nested_structure(self):
        """测试加载嵌套 JSON 结构"""
        data = {
            "hospital": "测试医院",
            "data": {
                "records": [
                    {"id": 1, "create_time": "2024-01-01 10:00:00", "content": "病历1"},
                    {"id": 2, "create_time": "2024-01-01 10:05:00", "content": "病历2"}
                ]
            }
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path, nested_path="data.records")
            result = loader.load()

            assert len(result) == 2
            assert loader.timestamp_col == "create_time"
        finally:
            os.unlink(temp_path)

    def test_load_json_with_nested_array(self):
        """测试加载嵌套在数组中的数据"""
        data = [
            {"id": 1, "create_time": "2024-01-01 10:00:00", "content": "病历1"},
            {"id": 2, "create_time": "2024-01-01 10:05:00", "content": "病历2"}
        ]

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            result = loader.load()

            assert len(result) == 2
            assert loader.timestamp_col == "create_time"
        finally:
            os.unlink(temp_path)

    def test_load_json_flatten_nested(self):
        """测试嵌套 JSON 展平功能 - 使用 JSON Lines 格式"""
        jsonl_content = (
            '{"patient": {"name": "张三", "age": 30}, "record": {"id": 1, "create_time": "2024-01-01 10:00:00"}}\n'
            '{"patient": {"name": "李四", "age": 40}, "record": {"id": 2, "create_time": "2024-01-01 10:05:00"}}'
        )

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            f.write(jsonl_content)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path, timestamp_column="record.create_time")
            result = loader.load()

            # 验证嵌套字段被展平
            assert "patient.name" in result.columns
            assert "record.id" in result.columns
            assert "record.create_time" in result.columns
            assert len(result) == 2
        finally:
            os.unlink(temp_path)

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = JSONDataLoader("/nonexistent/path/file.json")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_load_json_without_timestamp_column(self):
        """测试加载没有时间戳列的 JSON"""
        data = {
            "id": [1, 2, 3],
            "name": ["张三", "李四", "王五"]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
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

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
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

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            loader.load()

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

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path)
            loader.load()

            is_valid, errors = loader.validate_timestamp_format()
            assert is_valid is True
            assert len(errors) == 0
        finally:
            os.unlink(temp_path)

    def test_load_json_with_timestamp_in_nested(self):
        """测试嵌套 JSON 中的时间戳列"""
        data = {
            "hospital": "测试医院",
            "records": [
                {
                    "patient_id": 1,
                    "emr": {
                        "create_time": "2024-01-01 10:00:00",
                        "content": "病历1"
                    }
                },
                {
                    "patient_id": 2,
                    "emr": {
                        "create_time": "2024-01-01 10:05:00",
                        "content": "病历2"
                    }
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            loader = JSONDataLoader(temp_path, nested_path="records", timestamp_column="emr.create_time")
            result = loader.load()

            # 验证嵌套的时间戳列被正确展平并检测到
            assert loader.timestamp_col == "emr.create_time"
            assert len(result) == 2
        finally:
            os.unlink(temp_path)


class TestJSONLoaderIntegration:
    """JSON 加载器集成测试"""

    def test_json_and_csv_consistency(self):
        """测试 JSON 和 CSV 加载结果一致性"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"],
            "content": ["病历1", "病历2", "病历3"]
        }

        # 保存为 JSON
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json_path = f.name
            json.dump(data, f)

        # 保存为 CSV
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8") as f:
            csv_path = f.name
            df = pd.DataFrame(data)
            df.to_csv(f, index=False)

        try:
            from src.loaders import CSVDataLoader

            json_loader = JSONDataLoader(json_path)
            csv_loader = CSVDataLoader(csv_path)

            json_df = json_loader.load()
            csv_df = csv_loader.load()

            # 验证记录数一致
            assert len(json_df) == len(csv_df)

            # 验证时间戳列一致
            assert json_loader.timestamp_col == csv_loader.timestamp_col

            # 验证时间范围一致
            json_min, json_max = json_loader.get_time_range()
            csv_min, csv_max = csv_loader.get_time_range()
            assert json_min == csv_min
            assert json_max == csv_max
        finally:
            os.unlink(json_path)
            os.unlink(csv_path)

    def test_jsonl_and_json_consistency(self):
        """测试 JSONL 和标准 JSON 加载结果一致性"""
        data = {
            "id": [1, 2, 3],
            "create_time": ["2024-01-01 10:00:00", "2024-01-01 10:05:00", "2024-01-01 10:10:00"]
        }

        # 标准 JSON
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            json_path = f.name
            json.dump(data, f)

        # JSON Lines
        jsonl_content = (
            '{"id": 1, "create_time": "2024-01-01 10:00:00"}\n'
            '{"id": 2, "create_time": "2024-01-01 10:05:00"}\n'
            '{"id": 3, "create_time": "2024-01-01 10:10:00"}'
        )
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
            jsonl_path = f.name
            f.write(jsonl_content)

        try:
            json_loader = JSONDataLoader(json_path)
            jsonl_loader = JSONDataLoader(jsonl_path)

            json_df = json_loader.load()
            jsonl_df = jsonl_loader.load()

            # 验证记录数一致
            assert len(json_df) == len(jsonl_df)

            # 验证时间戳列一致
            assert json_loader.timestamp_col == jsonl_loader.timestamp_col

            # 验证时间范围一致
            json_min, json_max = json_loader.get_time_range()
            jsonl_min, jsonl_max = jsonl_loader.get_time_range()
            assert json_min == jsonl_min
            assert json_max == jsonl_max
        finally:
            os.unlink(json_path)
            os.unlink(jsonl_path)
