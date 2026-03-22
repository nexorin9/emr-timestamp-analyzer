"""JSON 文件加载器模块，支持 JSON 和 JSON Lines 格式"""

from pathlib import Path
from typing import Optional, Tuple, List, Union, Any

import pandas as pd

from ..config import config
from ..utils import detect_timestamp_column, validate_dataframe


class JSONDataLoader:
    """JSON 文件数据加载器，支持标准 JSON 和 JSON Lines 格式"""

    def __init__(
        self,
        file_path: str,
        timestamp_column: Optional[str] = None,
        nested_path: Optional[str] = None
    ):
        """
        初始化 JSON 加载器

        Args:
            file_path: JSON 文件路径
            timestamp_column: 指定时间戳列名（可选，会自动检测）
            nested_path: 嵌套数据的路径，如 "data.records"（可选）
        """
        self.file_path = Path(file_path)
        self.timestamp_column = timestamp_column
        self.nested_path = nested_path
        self._df: Optional[pd.DataFrame] = None
        self._detected_timestamp_column: Optional[str] = None
        self._is_jsonl: bool = False

    def _is_jsonl_file(self) -> bool:
        """检测是否为 JSON Lines 格式"""
        suffix = self.file_path.suffix.lower()
        if suffix == ".jsonl":
            return True
        # 通过内容检测
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                first_line = f.readline().strip()
                if first_line:
                    import json
                    json.loads(first_line)
                    # 检查第二行是否为 JSON（如果是 JSONL，每行都应该是独立 JSON）
                    second_line = f.readline().strip()
                    if second_line:
                        json.loads(second_line)
                        return True
            return suffix == ".json"
        except Exception:
            return False

    def _flatten_dict(
        self,
        data: Any,
        parent_key: str = "",
        sep: str = "."
    ) -> dict:
        """
        展平嵌套字典

        Args:
            data: 待展平的数据
            parent_key: 父级键名
            sep: 键分隔符

        Returns:
            展平后的字典
        """
        items: List[tuple] = []

        if isinstance(data, dict):
            for key, value in data.items():
                new_key = f"{parent_key}{sep}{key}" if parent_key else key
                if isinstance(value, dict):
                    items.extend(self._flatten_dict(value, new_key, sep=sep).items())
                elif isinstance(value, list):
                    # 将列表转换为字符串存储，或按索引展开
                    for i, item in enumerate(value):
                        if isinstance(item, dict):
                            items.extend(
                                self._flatten_dict(item, f"{new_key}[{i}]", sep=sep).items()
                            )
                        else:
                            items.append((f"{new_key}[{i}]", item))
                else:
                    items.append((new_key, value))
        elif isinstance(data, list):
            for i, item in enumerate(data):
                new_key = f"{parent_key}[{i}]"
                if isinstance(item, dict):
                    items.extend(self._flatten_dict(item, new_key, sep=sep).items())
                else:
                    items.append((new_key, item))
        else:
            items.append((parent_key, data))

        return dict(items)

    def _extract_nested_data(self, data: dict) -> Union[dict, list]:
        """
        从嵌套结构中提取指定路径的数据

        Args:
            data: JSON 数据（字典）

        Returns:
            提取后的数据
        """
        if self.nested_path is None:
            return data

        keys = self.nested_path.split(".")
        current = data

        for key in keys:
            if isinstance(current, dict):
                current = current.get(key, {})
            elif isinstance(current, list):
                try:
                    index = int(key)
                    current = current[index] if 0 <= index < len(current) else {}
                except ValueError:
                    current = {}
            else:
                return {}
        return current

    def load(self) -> pd.DataFrame:
        """
        加载 JSON 文件

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 数据格式不正确或缺少时间戳列
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"JSON 文件不存在: {self.file_path}")

        try:
            import json

            with open(self.file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()

            if not content:
                raise ValueError("JSON 文件内容为空")

            # 检测是否为 JSON Lines 格式
            first_line = content.split("\n")[0]
            self._is_jsonl = False
            try:
                json.loads(first_line)
                second_line = content.split("\n")[1].strip() if "\n" in content else ""
                if second_line:
                    json.loads(second_line)
                    self._is_jsonl = True
            except (json.JSONDecodeError, IndexError):
                pass

            if self._is_jsonl:
                # JSON Lines 格式：每行是一个 JSON 对象
                records = []
                for line in content.split("\n"):
                    line = line.strip()
                    if line:
                        try:
                            record = json.loads(line)
                            if self.nested_path:
                                record = self._extract_nested_data(record)
                            if isinstance(record, dict):
                                records.append(self._flatten_dict(record))
                            elif isinstance(record, list):
                                # 如果提取后是列表，展开每个元素
                                for item in record:
                                    if isinstance(item, dict):
                                        records.append(self._flatten_dict(item))
                                    else:
                                        records.append({"value": item})
                            else:
                                records.append({"value": record})
                        except json.JSONDecodeError:
                            continue

                if not records:
                    raise ValueError("JSON Lines 文件中未找到有效的 JSON 数据")
                self._df = pd.DataFrame(records)
            else:
                # 标准 JSON 格式
                data = json.loads(content)

                # 处理嵌套路径
                if self.nested_path:
                    data = self._extract_nested_data(data)

                if isinstance(data, dict):
                    # 检查是否为列式数据（所有值都是等长数组）
                    # 例如: {"id": [1,2,3], "name": ["a","b","c"]}
                    # 这种情况下直接使用 pd.DataFrame(data) 更合适
                    array_values = [v for v in data.values() if isinstance(v, list)]
                    all_arrays = array_values and all(isinstance(v, list) for v in data.values())

                    if all_arrays and array_values:
                        # 列式数据，直接传给 pandas
                        self._df = pd.DataFrame(data)
                    elif any(isinstance(v, (dict, list)) for v in data.values()):
                        # 包含嵌套结构，需要扁平化
                        flat_data = self._flatten_dict(data)
                        self._df = pd.DataFrame([flat_data])
                    else:
                        # 简单键值对，单行 DataFrame
                        self._df = pd.DataFrame([data])
                elif isinstance(data, list):
                    # 列表，直接转换为 DataFrame
                    records = []
                    for item in data:
                        if isinstance(item, dict):
                            records.append(self._flatten_dict(item))
                        else:
                            records.append({"value": item})
                    if not records:
                        raise ValueError("JSON 数组为空")
                    self._df = pd.DataFrame(records)
                else:
                    raise ValueError(f"不支持的 JSON 数据结构: {type(data)}")

        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 解析失败: {e}")
        except Exception as e:
            raise ValueError(f"读取 JSON 文件失败: {e}")

        # 自动检测时间戳列
        self._detected_timestamp_column = self.timestamp_column
        if self._detected_timestamp_column is None:
            self._detected_timestamp_column = detect_timestamp_column(self._df)

        if self._detected_timestamp_column is None:
            raise ValueError(
                f"未能在 {self.file_path} 中检测到时间戳列。"
                f"请检查列名是否为: {', '.join(config.TIMESTAMP_COLUMN_CANDIDATES)}"
            )

        # 转换时间戳列为 datetime 类型
        self._df[self._detected_timestamp_column] = pd.to_datetime(
            self._df[self._detected_timestamp_column],
            errors="coerce"
        )

        # 移除解析失败的行
        null_count = self._df[self._detected_timestamp_column].isna().sum()
        if null_count > 0:
            self._df = self._df.dropna(subset=[self._detected_timestamp_column])

        # 验证数据
        is_valid, errors = validate_dataframe(self._df)
        if not is_valid:
            raise ValueError(f"数据验证失败: {'; '.join(errors)}")

        # 按时间戳排序
        self._df = self._df.sort_values(self._detected_timestamp_column)

        return self._df

    @property
    def dataframe(self) -> pd.DataFrame:
        """获取已加载的 DataFrame"""
        if self._df is None:
            return self.load()
        return self._df

    @property
    def timestamp_col(self) -> Optional[str]:
        """获取时间戳列名"""
        if self._df is None:
            self.load()
        return self._detected_timestamp_column

    @property
    def is_jsonl(self) -> bool:
        """是否使用 JSON Lines 格式"""
        return self._is_jsonl

    def get_record_count(self) -> int:
        """获取记录数"""
        return len(self.dataframe)

    def get_time_range(self) -> Tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]:
        """
        获取数据的时间范围

        Returns:
            (最早时间, 最晚时间)
        """
        df = self.dataframe
        ts_col = self.timestamp_col
        if ts_col is None or df.empty:
            return None, None
        return df[ts_col].min(), df[ts_col].max()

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
        ts_col = self.timestamp_col
        if ts_col is None:
            return df

        result = df.copy()
        if start_time is not None:
            result = result[result[ts_col] >= start_time]
        if end_time is not None:
            result = result[result[ts_col] <= end_time]
        return result

    def validate_timestamp_format(self) -> Tuple[bool, List[str]]:
        """
        验证时间戳格式是否合法

        Returns:
            (是否合法, 错误信息列表)
        """
        df = self.dataframe
        ts_col = self.timestamp_col
        if ts_col is None:
            return False, ["时间戳列为空"]

        errors = []
        null_count = df[ts_col].isna().sum()
        if null_count > 0:
            errors.append(f"存在 {null_count} 条无法解析的时间戳")

        invalid_count = (df[ts_col] == pd.NaT).sum()
        if invalid_count > 0:
            errors.append(f"存在 {invalid_count} 条无效时间戳")

        return len(errors) == 0, errors
