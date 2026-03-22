#!/bin/bash
# EMR Timestamp Analyzer - CLI Usage Examples (Linux/Mac)
# Usage: ./scripts/run_cli.sh

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Change to project directory
cd "$PROJECT_DIR"

# Check if virtual environment exists
if [ -d "venv" ]; then
    source venv/bin/activate
elif [ -d ".venv" ]; then
    source .venv/bin/activate
fi

echo "=========================================="
echo "EMR Timestamp Analyzer - CLI Usage Examples"
echo "=========================================="
echo ""

# Function to run CLI command with description
run_example() {
    echo "-------------------------------------------"
    echo "Example: $1"
    echo "-------------------------------------------"
    echo "$ $2"
    echo ""
    eval "$2"
    echo ""
}

# Show CLI help
echo "1. Show CLI help"
echo "-------------------------------------------"
python -m src.cli --help
echo ""

echo "2. Show analyze command help"
echo "-------------------------------------------"
python -m src.cli analyze --help
echo ""

echo "3. Show batch command help"
echo "-------------------------------------------"
python -m src.cli batch --help
echo ""

# Run examples with sample data
echo "=========================================="
echo "Running Examples with Sample Data"
echo "=========================================="
echo ""

# Example: Single file analysis
run_example "Single file analysis (normal data)" \
    "python -m src.cli analyze --input data/sample_normal.csv --output results_normal.json --format json"

# Example: Single file analysis with anomalous data
run_example "Single file analysis (anomalous data)" \
    "python -m src.cli analyze --input data/sample_anomalous.csv --output results_anomalous.json --format json"

# Example: Analysis with custom weights
run_example "Analysis with custom weights" \
    "python -m src.cli analyze --input data/sample_anomalous.csv --output results_weighted.json --format json --weights interval:0.3,duration:0.4,sequence:0.2,distribution:0.1"

# Example: Batch analysis
run_example "Batch analysis (directory)" \
    "python -m src.cli batch --input data --output batch_results --format csv"

# Example: Show tool info
run_example "Show tool information" \
    "python -m src.cli info"

echo "=========================================="
echo "CLI Examples Complete!"
echo "=========================================="