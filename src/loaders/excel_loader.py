"""Excel 文件加载器模块"""

from pathlib import Path
from typing import Optional, Tuple, List

import pandas as pd

from ..config import config
from ..utils import detect_timestamp_column, validate_dataframe


class ExcelDataLoader:
    """Excel 文件数据加载器，支持 .xlsx 和 .xls 格式"""

    def __init__(self, file_path: str, timestamp_column: Optional[str] = None, sheet_name: Optional[str] = None):
        """
        初始化 Excel 加载器

        Args:
            file_path: Excel 文件路径
            timestamp_column: 指定时间戳列名（可选，会自动检测）
            sheet_name: 指定工作表名称或索引（可选，默认为第一个工作表）
        """
        self.file_path = Path(file_path)
        self.timestamp_column = timestamp_column
        self.sheet_name = sheet_name  # None 表示第一个工作表
        self._df: Optional[pd.DataFrame] = None
        self._detected_timestamp_column: Optional[str] = None

    def load(self) -> pd.DataFrame:
        """
        加载 Excel 文件

        Returns:
            加载后的 DataFrame

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 数据格式不正确或缺少时间戳列
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"Excel 文件不存在: {self.file_path}")

        suffix = self.file_path.suffix.lower()
        if suffix not in [".xlsx", ".xls"]:
            raise ValueError(f"不支持的 Excel 文件格式: {suffix}")

        try:
            # 读取 Excel 文件
            engine = "openpyxl" if suffix == ".xlsx" else "xlrd"

            if self.sheet_name is None:
                # sheet_name=None 时返回字典，取第一个工作表
                excel_data = pd.read_excel(
                    self.file_path,
                    sheet_name=None,
                    engine=engine
                )
                # 取第一个工作表
                first_sheet_name = list(excel_data.keys())[0]
                self._df = excel_data[first_sheet_name]
                self._loaded_sheet_name = first_sheet_name
            else:
                self._df = pd.read_excel(
                    self.file_path,
                    sheet_name=self.sheet_name,
                    engine=engine
                )
                self._loaded_sheet_name = self.sheet_name
        except Exception as e:
            raise ValueError(f"读取 Excel 文件失败: {e}")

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

    @staticmethod
    def get_sheet_names(file_path: str) -> List[str]:
        """
        获取 Excel 文件的所有工作表名称

        Args:
            file_path: Excel 文件路径

        Returns:
            工作表名称列表
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == ".xlsx":
            engine = "openpyxl"
        elif suffix == ".xls":
            engine = "xlrd"
        else:
            raise ValueError(f"不支持的 Excel 文件格式: {suffix}")

        with pd.ExcelFile(file_path, engine=engine) as xl:
            return xl.sheet_names