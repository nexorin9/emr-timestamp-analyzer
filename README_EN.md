# EMR Timestamp Analyzer - EMR Timestamp Anomaly Detection Tool

## Project Overview

EMR Timestamp Analyzer is a tool for analyzing the distribution of timestamps in Electronic Medical Records (EMR). Through multi-dimensional analysis of medical record writing timestamps, it automatically identifies suspected retroactive medical records, helping hospital quality control departments and medical affairs departments reduce risks associated with medical documentation.

## Core Features

- **Time Interval Analysis**: Detects intervals between adjacent editing operations, identifying abnormally short intervals (suspected rapid copy-paste)
- **Writing Duration Analysis**: Calculates total editing duration, compares with similar medical record baselines, detects abnormally short durations
- **Operation Sequence Analysis**: Analyzes editing operation sequences, detecting consecutive rapid saves and repetitive patterns
- **Time Distribution Analysis**: Analyzes whether writing times conform to normal working hour distributions, detecting anomalies during late nights or holidays
- **Comprehensive Anomaly Scoring**: Multi-dimensional weighted aggregation to generate anomaly labels (Normal/Suspected/Highly Suspected)

## Supported Data Sources

- CSV files
- Excel files (.xlsx / .xls)
- JSON / JSON Lines files
- Database connections (MySQL / PostgreSQL / SQLite)

## Tech Stack

- **Backend**: Python 3.10+, pandas, numpy, scikit-learn, scipy
- **Web API**: FastAPI + uvicorn
- **Frontend**: Pure HTML/CSS/JS, no framework dependencies
- **CLI**: fire library

## Directory Structure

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
│   ├── loaders/          # Data loading module
│   ├── preprocessor/     # Data preprocessing module
│   ├── analyzers/        # Analysis engine module
│   ├── ml/               # Machine learning module
│   ├── exporters/        # Result export module
│   └── api/              # Web API module
├── data/                  # Data directory (sample data)
├── templates/             # Web templates
└── static/                # Web static resources
```

## Installation

### Environment Requirements

- Python 3.10+
- pip

### Installation Steps

```bash
# Clone the project
git clone <repo-url>
cd emr-timestamp-analyzer

# Create virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Copy environment variable file
cp .env.example .env
# Edit .env with actual configuration (if database connection is needed)
```

### CLI Usage

```bash
# Single file analysis
python -m src.cli analyze --input data/sample_normal.csv --output result.json

# Batch analysis
python -m src.cli batch --input data/ --output results/ --format excel

# Analysis with parameters
python -m src.cli analyze --input data/sample.csv --threshold 0.7 --weights interval=0.3 duration=0.3
```

### Web API Usage

```bash
# Start the service
python -m src.cli serve --host 0.0.0.0 --port 8000

# Or use uvicorn
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
```

API documentation: `http://localhost:8000/docs`

## Configuration

Main configuration items (see `.env.example`):

- `DATA_PATH`: Default path for data files
- `LOG_LEVEL`: Log level (DEBUG/INFO/WARNING/ERROR)
- `ANOMALY_THRESHOLD`: Anomaly detection threshold (default 0.6)
- `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASSWORD`: Database connection configuration (optional)

## Project Background

Retroactive medical record writing is an important risk point in hospital quality control. Doctors may write medical records retroactively due to busy schedules, but timestamps expose this behavior. This tool uses multi-dimensional timestamp analysis to help quality control departments identify suspected retroactive medical records and achieve early warning.

## Use Cases

- Hospital Quality Control Department: Daily medical record quality monitoring
- Medical Affairs Department: Medical documentation risk early warning
- Hospital Grade Review Preparation: Self-inspection
- Medical Insurance Audit: Auxiliary judgment of medical record authenticity
