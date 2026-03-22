"""配置管理模块"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class Config:
    """应用配置类"""

    # 项目根目录
    PROJECT_ROOT = Path(__file__).parent.parent

    # 数据目录
    DATA_DIR = PROJECT_ROOT / "data"
    DATA_DIR.mkdir(exist_ok=True)

    # 日志目录
    LOGS_DIR = PROJECT_ROOT / "logs"
    LOGS_DIR.mkdir(exist_ok=True)

    # 时间戳列名候选（自动识别）
    TIMESTAMP_COLUMN_CANDIDATES = [
        "create_time",
        "createTime",
        "create_time_",
        "书写时间",
        "时间",
        "timestamp",
        "created_at",
        "createDate",
        "operation_time",
        "op_time",
    ]

    # 异常检测阈值
    DEFAULT_THRESHOLDS = {
        "interval_min": 30,        # 最小时间间隔（秒），低于此值视为异常短
        "interval_max": 604800,    # 最大时间间隔（秒），高于此值视为异常长（7天）
        "duration_min": 300,       # 最小书写时长（秒），低于此值视为异常短
        "sequence_interval": 5,    # 连续保存间隔阈值（秒）
    }

    # 异常评分权重
    DEFAULT_WEIGHTS = {
        "interval": 0.25,
        "duration": 0.25,
        "sequence": 0.25,
        "distribution": 0.25,
    }

    # 综合异常分数阈值
    ANOMALY_THRESHOLDS = {
        "normal": 0.3,       # 低于此值为正常
        "suspected": 0.6,   # 高于此值为高度疑似
    }

    # 数据库配置（可选）
    DB_CONFIG = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "emr_db"),
    }

    # API 配置
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", "8000"))

    # 工作时间配置（用于时间分布异常检测）
    WORK_HOURS = {
        "start": 6,   # 工作开始时间
        "end": 22,    # 工作结束时间
    }


# 全局配置实例
config = Config()
