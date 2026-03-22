# 更新日志

所有重要的项目更新都将记录在此文件中。

## [1.0.0] - 2026-03-22

### 新增
- 病历时间戳异常检测核心功能
- 支持多种数据源：CSV、Excel、JSON/JSON Lines、数据库（MySQL/PostgreSQL/SQLite）
- 四种异常检测维度：
  - 时间间隔分析（检测快速复制粘贴）
  - 书写时长分析（与同类病历基线对比）
  - 操作序列分析（检测连续快速保存和重复模式）
  - 时间分布分析（检测深夜/节假日异常）
- 综合异常评分引擎（多维度加权汇总）
- 机器学习异常检测模块（Z-score、IQR、IsolationForest）
- CLI 客户端（单文件分析、批量分析、Web 服务）
- FastAPI Web API 服务
- 响应式 Web 前端界面
- 可视化图表（时间间隔分布、书写时长对比、异常分数热力图）
- 结果导出（JSON、Excel、CSV）
- Docker 容器化部署支持
- 数据库初始化脚本

### 技术栈
- Python 3.10+
- pandas, numpy, scikit-learn, scipy
- FastAPI + uvicorn
- 纯 HTML/CSS/JS 前端（Chart.js）
- fire CLI 库
