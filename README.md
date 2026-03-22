# EMR Timestamp Analyzer - 病历时间戳异常检测工具

## 项目简介

EMR Timestamp Analyzer 是一款用于分析电子病历（EMR）时间戳分布的异常检测工具。通过对病历书写时间戳进行多维度分析，自动识别疑似后补病历，帮助医院质控科和医务科降低医疗文书风险。

## 核心功能

- **时间间隔分析**：检测相邻编辑操作的间隔，识别异常短间隔（疑似快速复制粘贴）
- **书写时长分析**：计算总编辑时长，与同类病历基线对比，检测异常短时长
- **操作序列分析**：分析编辑操作序列，检测连续快速保存和重复模式
- **时间分布分析**：分析书写时间是否符合正常工作时间分布，检测深夜/节假日异常
- **综合异常评分**：多维度加权汇总，生成异常标签（正常/疑似/高度疑似）

## 支持的数据源

- CSV 文件
- Excel 文件（.xlsx / .xls）
- JSON / JSON Lines 文件
- 数据库直连（MySQL / PostgreSQL / SQLite）

## 技术栈

- **后端**：Python 3.10+, pandas, numpy, scikit-learn, scipy
- **Web API**：FastAPI + uvicorn
- **前端**：纯 HTML/CSS/JS，无框架依赖
- **CLI**：fire 库

## 目录结构

```
emr-timestamp-analyzer/
├── .gitignore
├── .env.example
├── README.md
├── buymeacoffee.png
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── log.py
│   ├── utils.py
│   ├── cli.py
│   ├── loaders/          # 数据加载模块
│   ├── preprocessor/     # 数据预处理模块
│   ├── analyzers/        # 分析引擎模块
│   ├── ml/               # 机器学习模块
│   ├── exporters/        # 结果导出模块
│   └── api/              # Web API 模块
├── data/                  # 数据目录（存放样例数据）
├── templates/             # Web 模板
└── static/                # Web 静态资源
```

## 安装使用

### 环境要求

- Python 3.10+
- pip

### 安装步骤

```bash
# 克隆项目
git clone <repo-url>
cd emr-timestamp-analyzer

# 创建虚拟环境（推荐）
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或
.venv\Scripts\activate   # Windows

# 安装依赖
pip install -r requirements.txt

# 复制环境变量文件
cp .env.example .env
# 编辑 .env 填入实际配置（如需要数据库连接）
```

### CLI 使用

```bash
# 单文件分析
python -m src.cli analyze --input data/sample_normal.csv --output result.json

# 批量分析
python -m src.cli batch --input data/ --output results/ --format excel

# 带参数分析
python -m src.cli analyze --input data/sample.csv --threshold 0.7 --weights interval=0.3 duration=0.3
```

### Web API 使用

```bash
# 启动服务
python -m src.cli serve --host 0.0.0.0 --port 8000

# 或使用 uvicorn
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
```

API 文档地址：`http://localhost:8000/docs`

## 配置说明

主要配置项（见 `.env.example`）：

- `DATA_PATH`：数据文件默认路径
- `LOG_LEVEL`：日志级别（DEBUG/INFO/WARNING/ERROR）
- `ANOMALY_THRESHOLD`：异常判定阈值（默认 0.6）
- `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASSWORD`：数据库连接配置（可选）

## 项目背景

后补病历是医院质控中的一个重要风险点。医生因忙碌可能事后补写病历，但时间戳会暴露这一行为。本工具通过时间戳多维度分析，帮助质控科识别疑似后补病历，实现事前预警。

## 适用场景

- 医院质控科：日常病历质量监控
- 医务科：医疗文书风险预警
- 等级评审准备：自检自查
- 医保审核：病历真实性辅助判断

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
