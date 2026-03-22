"""操作序列分析器 - 检测连续快速保存操作，识别复制粘贴行为"""

from dataclasses import dataclass
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum
from collections import Counter

import pandas as pd
import numpy as np

from ..config import config
from ..utils import detect_timestamp_column


class AnomalyLevel(Enum):
    """异常级别"""
    NORMAL = "normal"
    SUSPECTED = "suspected"
    HIGHLY_SUSPECTED = "highly_suspected"


@dataclass
class SequenceRecord:
    """单份病历的操作序列分析结果"""
    record_id: Any
    total_operations: int               # 总操作次数
    rapid_save_count: int               # 快速保存次数（<5秒间隔）
    rapid_save_ratio: float             # 快速保存比例
    consecutive_rapid_groups: int       # 连续快速保存组数
    max_consecutive_rapid: int          # 最大连续快速保存数
    repeated_pattern_count: int         # 重复模式次数
    edit_position_changes: int          # 编辑位置变化次数
    unique_positions: int              # 不同编辑位置数
    position_change_ratio: float       # 位置变化率
    anomaly_score: float              # 异常分数 0-1
    rapid_save_indices: List[int]      # 快速保存的索引位置
    repeated_patterns: List[str]       # 检测到的重复模式描述


@dataclass
class SequenceResult:
    """操作序列分析结果"""
    records: List[SequenceRecord]
    overall_anomaly_score: float
    summary: Dict[str, Any]


class SequenceAnalyzer:
    """操作序列分析器

    分析病历编辑操作序列，识别异常模式：
    - 连续快速保存（间隔 <5 秒）：可能表示复制粘贴
    - 操作序列重复模式：识别复制 A → 粘贴 A → 复制 B → 粘贴 B 模式
    - 编辑位置变化频率：分析操作是否在同一位置重复
    """

    # 操作类型枚举
    OP_SAVE = "save"
    OP_EDIT = "edit"
    OP_COPY = "copy"
    OP_PASTE = "paste"
    OP_DELETE = "delete"
    OP_INSERT = "insert"

    # 连续快速保存阈值（秒）
    RAPID_SAVE_THRESHOLD = 5

    # 检测重复模式的最短序列长度
    MIN_PATTERN_LENGTH = 4

    def __init__(
        self,
        df: pd.DataFrame,
        timestamp_column: Optional[str] = None,
        record_id_column: Optional[str] = None,
        operation_type_column: Optional[str] = None,
        edit_position_column: Optional[str] = None,
        rapid_save_threshold: float = None,
    ):
        """
        初始化操作序列分析器

        Args:
            df: 包含时间戳数据的 DataFrame
            timestamp_column: 时间戳列名（可选，自动检测）
            record_id_column: 病历记录ID列名（可选，用于分组）
            operation_type_column: 操作类型列名（如 save, edit, copy, paste 等）
            edit_position_column: 编辑位置列名（可选，用于检测位置变化）
            rapid_save_threshold: 快速保存阈值（秒），低于此值视为异常
        """
        self.df = df.copy()
        self.timestamp_column = timestamp_column or detect_timestamp_column(df)
        self.record_id_column = record_id_column
        self.operation_type_column = operation_type_column
        self.edit_position_column = edit_position_column

        # 设置阈值
        thresholds = config.DEFAULT_THRESHOLDS
        self.rapid_save_threshold = rapid_save_threshold or thresholds.get(
            "sequence_interval", self.RAPID_SAVE_THRESHOLD
        )

        # 确保时间戳列是 datetime 类型并排序
        if self.timestamp_column and self.timestamp_column in self.df.columns:
            self.df[self.timestamp_column] = pd.to_datetime(
                self.df[self.timestamp_column], errors="coerce"
            )
            self.df = self.df.sort_values(self.timestamp_column)

    def analyze(self) -> SequenceResult:
        """
        执行操作序列分析

        Returns:
            SequenceResult: 分析结果
        """
        if self.record_id_column and self.record_id_column in self.df.columns:
            return self._analyze_grouped()
        else:
            return self._analyze_single()

    def _analyze_single(self) -> SequenceResult:
        """分析单份病历（无record_id分组）"""
        ts_col = self.timestamp_column
        if ts_col is None or ts_col not in self.df.columns:
            return SequenceResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": "时间戳列无效"}
            )

        timestamps = self.df[ts_col].dropna().sort_values()
        if len(timestamps) < 2:
            record = self._create_sequence_record(
                record_id="single_record",
                timestamps=timestamps,
                operation_types=None,
                edit_positions=None
            )
            return SequenceResult(
                records=[record],
                overall_anomaly_score=0.0,
                summary={"total_records": 1}
            )

        operation_types = self._get_operation_types(self.df)
        edit_positions = self._get_edit_positions(self.df)

        record = self._create_sequence_record(
            record_id="single_record",
            timestamps=timestamps,
            operation_types=operation_types,
            edit_positions=edit_positions
        )

        overall_score = record.anomaly_score

        return SequenceResult(
            records=[record],
            overall_anomaly_score=overall_score,
            summary=self._create_summary([record])
        )

    def _analyze_grouped(self) -> SequenceResult:
        """按记录ID分组分析"""
        ts_col = self.timestamp_column
        id_col = self.record_id_column

        if ts_col is None or id_col is None:
            return SequenceResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": "时间戳列或记录ID列无效"}
            )

        if ts_col not in self.df.columns:
            return SequenceResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": f"时间戳列 '{ts_col}' 不存在"}
            )

        if id_col not in self.df.columns:
            return SequenceResult(
                records=[],
                overall_anomaly_score=0.0,
                summary={"error": f"记录ID列 '{id_col}' 不存在"}
            )

        records = []
        grouped = self.df.groupby(id_col, sort=False)

        for record_id, group in grouped:
            timestamps = group[ts_col].dropna().sort_values()
            n = len(timestamps)
            if n < 2:
                records.append(SequenceRecord(
                    record_id=record_id,
                    total_operations=n,
                    rapid_save_count=0,
                    rapid_save_ratio=0.0,
                    consecutive_rapid_groups=0,
                    max_consecutive_rapid=0,
                    repeated_pattern_count=0,
                    edit_position_changes=0,
                    unique_positions=0,
                    position_change_ratio=0.0,
                    anomaly_score=0.0,
                    rapid_save_indices=[],
                    repeated_patterns=[]
                ))
                continue

            operation_types = self._get_operation_types(group)
            edit_positions = self._get_edit_positions(group)

            record = self._create_sequence_record(
                record_id=record_id,
                timestamps=timestamps,
                operation_types=operation_types,
                edit_positions=edit_positions
            )
            records.append(record)

        # 计算整体异常分数（加权平均）
        if records:
            overall_score = np.mean([r.anomaly_score for r in records])
        else:
            overall_score = 0.0

        return SequenceResult(
            records=records,
            overall_anomaly_score=round(overall_score, 4),
            summary=self._create_summary(records)
        )

    def _get_operation_types(self, df: pd.DataFrame) -> Optional[List[str]]:
        """
        获取操作类型列表

        Args:
            df: DataFrame

        Returns:
            操作类型列表
        """
        if self.operation_type_column is None:
            # 如果没有操作类型列，默认所有操作都是 save
            return [self.OP_SAVE] * len(df)

        if self.operation_type_column not in df.columns:
            return [self.OP_SAVE] * len(df)

        return df[self.operation_type_column].fillna(self.OP_SAVE).tolist()

    def _get_edit_positions(self, df: pd.DataFrame) -> Optional[List[Any]]:
        """
        获取编辑位置列表

        Args:
            df: DataFrame

        Returns:
            编辑位置列表
        """
        if self.edit_position_column is None:
            return None

        if self.edit_position_column not in df.columns:
            return None

        return df[self.edit_position_column].fillna(0).tolist()

    def _create_sequence_record(
        self,
        record_id: Any,
        timestamps: pd.Series,
        operation_types: Optional[List[str]],
        edit_positions: Optional[List[Any]]
    ) -> SequenceRecord:
        """
        创建序列记录并计算异常分数

        Args:
            record_id: 记录ID
            timestamps: 时间戳序列
            operation_types: 操作类型列表
            edit_positions: 编辑位置列表

        Returns:
            SequenceRecord
        """
        n = len(timestamps)
        if n < 2:
            return SequenceRecord(
                record_id=record_id,
                total_operations=n,
                rapid_save_count=0,
                rapid_save_ratio=0.0,
                consecutive_rapid_groups=0,
                max_consecutive_rapid=0,
                repeated_pattern_count=0,
                edit_position_changes=0,
                unique_positions=0,
                position_change_ratio=0.0,
                anomaly_score=0.0,
                rapid_save_indices=[],
                repeated_patterns=[]
            )

        # 计算时间间隔
        intervals = self._calculate_intervals(timestamps)

        # 检测快速保存
        rapid_save_result = self._detect_rapid_saves(intervals)
        rapid_save_count = rapid_save_result["count"]
        rapid_save_ratio = rapid_save_count / n if n > 0 else 0.0
        rapid_save_indices = rapid_save_result["indices"]
        consecutive_rapid_groups = rapid_save_result["groups"]
        max_consecutive_rapid = rapid_save_result["max_consecutive"]

        # 检测重复模式
        repeated_pattern_result = self._detect_repeated_patterns(
            operation_types, intervals
        )
        repeated_pattern_count = repeated_pattern_result["count"]
        repeated_patterns = repeated_pattern_result["patterns"]

        # 分析编辑位置变化
        position_result = self._analyze_edit_positions(edit_positions)
        edit_position_changes = position_result["changes"]
        unique_positions = position_result["unique"]
        position_change_ratio = position_result["ratio"]

        # 计算异常分数
        anomaly_score = self._calculate_anomaly_score(
            n=n,
            rapid_save_count=rapid_save_count,
            rapid_save_ratio=rapid_save_ratio,
            consecutive_rapid_groups=consecutive_rapid_groups,
            max_consecutive_rapid=max_consecutive_rapid,
            repeated_pattern_count=repeated_pattern_count,
            edit_position_changes=edit_position_changes,
            unique_positions=unique_positions,
            position_change_ratio=position_change_ratio,
        )

        return SequenceRecord(
            record_id=record_id,
            total_operations=n,
            rapid_save_count=rapid_save_count,
            rapid_save_ratio=round(rapid_save_ratio, 4),
            consecutive_rapid_groups=consecutive_rapid_groups,
            max_consecutive_rapid=max_consecutive_rapid,
            repeated_pattern_count=repeated_pattern_count,
            edit_position_changes=edit_position_changes,
            unique_positions=unique_positions,
            position_change_ratio=round(position_change_ratio, 4),
            anomaly_score=anomaly_score,
            rapid_save_indices=rapid_save_indices,
            repeated_patterns=repeated_patterns
        )

    def _calculate_intervals(self, timestamps: pd.Series) -> List[float]:
        """
        计算相邻时间戳之间的间隔（秒）

        Args:
            timestamps: 已排序的时间戳 Series

        Returns:
            间隔列表（秒）
        """
        if len(timestamps) < 2:
            return []

        diffs = timestamps.diff().dropna()
        intervals = (diffs / pd.Timedelta(seconds=1)).tolist()

        return intervals

    def _detect_rapid_saves(self, intervals: List[float]) -> Dict[str, Any]:
        """
        检测快速保存模式

        Args:
            intervals: 时间间隔列表

        Returns:
            包含检测结果的字典
        """
        if not intervals:
            return {
                "count": 0,
                "indices": [],
                "groups": 0,
                "max_consecutive": 0
            }

        # 找出快速保存的索引（对应第二个操作开始）
        rapid_indices = [
            i + 1 for i, interval in enumerate(intervals)
            if interval < self.rapid_save_threshold
        ]

        rapid_count = len(rapid_indices)

        # 计算连续快速保存组
        groups = 0
        max_consecutive = 0
        current_consecutive = 0

        if rapid_indices:
            groups = 1
            max_consecutive = 1
            current_consecutive = 1

            for i in range(1, len(rapid_indices)):
                # 如果索引连续（差值为1），则是同一组
                if rapid_indices[i] == rapid_indices[i - 1] + 1:
                    current_consecutive += 1
                    max_consecutive = max(max_consecutive, current_consecutive)
                else:
                    groups += 1
                    current_consecutive = 1

        return {
            "count": rapid_count,
            "indices": rapid_indices,
            "groups": groups,
            "max_consecutive": max_consecutive
        }

    def _detect_repeated_patterns(
        self,
        operation_types: Optional[List[str]],
        intervals: List[float]
    ) -> Dict[str, Any]:
        """
        检测操作序列中的重复模式

        例如：复制 A → 粘贴 A → 复制 B → 粘贴 B

        Args:
            operation_types: 操作类型列表
            intervals: 时间间隔列表

        Returns:
            包含检测结果的字典
        """
        patterns_found = []
        pattern_count = 0

        if operation_types is None or len(operation_types) < self.MIN_PATTERN_LENGTH:
            return {"count": 0, "patterns": []}

        # 将操作类型转换为简洁符号
        ops = []
        for op in operation_types:
            op_lower = str(op).lower()
            if "save" in op_lower or "保存" in op_lower:
                ops.append("S")
            elif "copy" in op_lower or "复制" in op_lower:
                ops.append("C")
            elif "paste" in op_lower or "粘贴" in op_lower:
                ops.append("P")
            elif "edit" in op_lower or "编辑" in op_lower:
                ops.append("E")
            elif "delete" in op_lower or "删除" in op_lower:
                ops.append("D")
            elif "insert" in op_lower or "插入" in op_lower:
                ops.append("I")
            else:
                ops.append("S")  # 默认保存

        # 检测 C-P-C-P 模式（复制-粘贴-复制-粘贴）
        cp_pattern_count = self._count_pattern(ops, ["C", "P", "C", "P"])
        if cp_pattern_count > 0:
            patterns_found.append(f"C-P-C-P 模式: {cp_pattern_count}次")
            pattern_count += cp_pattern_count

        # 检测 C-P-E-P 模式（复制-粘贴-编辑-粘贴，疑似模板填充）
        cpep_pattern_count = self._count_pattern(ops, ["C", "P", "E", "P"])
        if cpep_pattern_count > 0:
            patterns_found.append(f"C-P-E-P 模式: {cpep_pattern_count}次")
            pattern_count += cpep_pattern_count

        # 检测循环模式（A-B-A-B），但必须是不同操作交替
        alternating_count = self._count_alternating_pattern(ops)
        if alternating_count > 0:
            patterns_found.append(f"交替循环模式: {alternating_count}次")
            pattern_count += alternating_count

        return {
            "count": pattern_count,
            "patterns": patterns_found
        }

    def _count_pattern(self, ops: List[str], pattern: List[str]) -> int:
        """
        统计指定模式出现的次数（允许重叠）

        Args:
            ops: 操作序列
            pattern: 要查找的模式

        Returns:
            模式出现次数
        """
        if len(ops) < len(pattern):
            return 0

        count = 0
        for i in range(len(ops) - len(pattern) + 1):
            if ops[i:i + len(pattern)] == pattern:
                count += 1

        return count

    def _count_alternating_pattern(self, ops: List[str]) -> int:
        """
        检测交替循环模式（A-B-A-B）

        Args:
            ops: 操作序列

        Returns:
            交替模式次数
        """
        if len(ops) < 6:
            return 0

        count = 0
        for pattern_len in [2, 3, 4]:
            for i in range(len(ops) - pattern_len * 2 + 1):
                first_half = ops[i:i + pattern_len]
                second_half = ops[i + pattern_len:i + pattern_len * 2]
                # 必须前半和后半相同，且每个半部分包含至少2种不同操作
                # 这样 S-S-S-S 不会被计为交替（只有1种操作）
                # 但 C-P-C-P 会被计为交替（有2种操作交替）
                if first_half == second_half and len(set(first_half)) >= 2:
                    count += 1

        return count

    def _analyze_edit_positions(
        self,
        edit_positions: Optional[List[Any]]
    ) -> Dict[str, Any]:
        """
        分析编辑位置变化

        Args:
            edit_positions: 编辑位置列表

        Returns:
            位置分析结果
        """
        if edit_positions is None or len(edit_positions) < 2:
            return {
                "changes": 0,
                "unique": 0,
                "ratio": 0.0
            }

        # 统计位置变化
        changes = 0
        for i in range(1, len(edit_positions)):
            if edit_positions[i] != edit_positions[i - 1]:
                changes += 1

        # 唯一位置数
        unique = len(set(edit_positions))

        # 位置变化率
        ratio = changes / (len(edit_positions) - 1) if len(edit_positions) > 1 else 0.0

        return {
            "changes": changes,
            "unique": unique,
            "ratio": ratio
        }

    def _calculate_anomaly_score(
        self,
        n: int,
        rapid_save_count: int,
        rapid_save_ratio: float,
        consecutive_rapid_groups: int,
        max_consecutive_rapid: int,
        repeated_pattern_count: int,
        edit_position_changes: int,
        unique_positions: int,
        position_change_ratio: float,
    ) -> float:
        """
        计算异常分数

        分数计算考虑：
        1. 快速保存次数和比例
        2. 连续快速保存组数
        3. 重复模式次数
        4. 编辑位置变化率

        Returns:
            异常分数 0-1
        """
        score = 0.0

        # 1. 快速保存比例（权重 0.35）
        if rapid_save_ratio > 0.5:
            score += 0.35
        elif rapid_save_ratio > 0.3:
            score += 0.25
        elif rapid_save_ratio > 0.1:
            score += 0.15
        elif rapid_save_count > 0:
            score += 0.05

        # 2. 连续快速保存组惩罚（权重 0.25）
        if consecutive_rapid_groups > 0:
            # 有连续快速保存
            if max_consecutive_rapid >= 5:
                score += 0.25
            elif max_consecutive_rapid >= 3:
                score += 0.2
            elif max_consecutive_rapid >= 2:
                score += 0.15
            else:
                score += 0.1

        # 3. 重复模式惩罚（权重 0.25）
        if repeated_pattern_count > 0:
            if repeated_pattern_count >= 5:
                score += 0.25
            elif repeated_pattern_count >= 3:
                score += 0.2
            elif repeated_pattern_count >= 2:
                score += 0.15
            else:
                score += 0.1

        # 4. 编辑位置变化异常（权重 0.15）
        # 位置变化太少（重复在同一位置）可能表示机械复制
        # 位置变化太多可能表示随机编辑
        if n >= 5:
            # 正常编辑应该有适度的位置变化（30%-70%）
            if position_change_ratio < 0.1 and n > 5:
                # 几乎没有位置变化，可能是机械复制
                score += 0.15
            elif position_change_ratio > 0.9:
                # 位置变化过于频繁，可能有问题
                score += 0.05

        return round(min(1.0, score), 4)

    def _create_summary(self, records: List[SequenceRecord]) -> Dict[str, Any]:
        """
        创建分析摘要

        Args:
            records: 序列记录列表

        Returns:
            摘要字典
        """
        if not records:
            return {"total_records": 0}

        total = len(records)
        scores = [r.anomaly_score for r in records]

        # 统计各异常级别的记录数
        normal_count = sum(1 for s in scores if s < config.ANOMALY_THRESHOLDS["normal"])
        suspected_count = sum(
            1 for s in scores
            if config.ANOMALY_THRESHOLDS["normal"] <= s < config.ANOMALY_THRESHOLDS["suspected"]
        )
        highly_suspected_count = sum(
            1 for s in scores if s >= config.ANOMALY_THRESHOLDS["suspected"]
        )

        total_operations = sum(r.total_operations for r in records)
        total_rapid_saves = sum(r.rapid_save_count for r in records)
        total_repeated_patterns = sum(r.repeated_pattern_count for r in records)

        summary = {
            "total_records": total,
            "overall_avg_score": round(np.mean(scores), 4),
            "overall_max_score": round(max(scores), 4),
            "normal_count": normal_count,
            "suspected_count": suspected_count,
            "highly_suspected_count": highly_suspected_count,
            "total_operations": total_operations,
            "total_rapid_saves": total_rapid_saves,
            "total_repeated_patterns": total_repeated_patterns,
            "rapid_save_threshold": self.rapid_save_threshold,
        }

        return summary

    def get_anomaly_records(
        self,
        threshold: float = None
    ) -> List[SequenceRecord]:
        """
        获取异常记录

        Args:
            threshold: 异常分数阈值（默认使用配置的阈值）

        Returns:
            异常记录列表
        """
        if threshold is None:
            threshold = config.ANOMALY_THRESHOLDS["suspected"]

        result = self.analyze()
        return [r for r in result.records if r.anomaly_score >= threshold]

    def get_records_by_level(
        self,
        level: AnomalyLevel
    ) -> List[SequenceRecord]:
        """
        按异常级别获取记录

        Args:
            level: 异常级别

        Returns:
            该级别的记录列表
        """
        result = self.analyze()
        thresholds = config.ANOMALY_THRESHOLDS

        if level == AnomalyLevel.NORMAL:
            return [r for r in result.records if r.anomaly_score < thresholds["normal"]]
        elif level == AnomalyLevel.SUSPECTED:
            return [
                r for r in result.records
                if thresholds["normal"] <= r.anomaly_score < thresholds["suspected"]
            ]
        else:  # HIGHLY_SUSPECTED
            return [r for r in result.records if r.anomaly_score >= thresholds["suspected"]]

    def to_dataframe(self) -> pd.DataFrame:
        """
        将分析结果转换为 DataFrame

        Returns:
            结果 DataFrame
        """
        result = self.analyze()

        data = []
        for record in result.records:
            data.append({
                "record_id": record.record_id,
                "anomaly_score": record.anomaly_score,
                "total_operations": record.total_operations,
                "rapid_save_count": record.rapid_save_count,
                "rapid_save_ratio": record.rapid_save_ratio,
                "consecutive_rapid_groups": record.consecutive_rapid_groups,
                "max_consecutive_rapid": record.max_consecutive_rapid,
                "repeated_pattern_count": record.repeated_pattern_count,
                "edit_position_changes": record.edit_position_changes,
                "unique_positions": record.unique_positions,
                "position_change_ratio": record.position_change_ratio,
            })

        return pd.DataFrame(data)
