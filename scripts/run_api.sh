#!/bin/bash
# EMR Timestamp Analyzer - API Server Startup Script (Linux/Mac)
# Usage: ./scripts/run_api.sh [port]

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Default port
PORT="${1:-8000}"

# Change to project directory
cd "$PROJECT_DIR"

# Check if virtual environment exists
if [ -d "venv" ]; then
    source venv/bin/activate
elif [ -d ".venv" ]; then
    source .venv/bin/activate
fi

# Check if .env file exists, if not copy from .env.example
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    echo "Warning: .env file not found, copying from .env.example"
    cp .env.example .env
fi

echo "=========================================="
echo "EMR Timestamp Analyzer - API Server"
echo "=========================================="
echo "Project directory: $PROJECT_DIR"
echo "Port: $PORT"
echo "API Docs: http://localhost:$PORT/docs"
echo "=========================================="

# Start the API server
python -m uvicorn src.api.main:app --host 0.0.0.0 --port "$PORT" --reload