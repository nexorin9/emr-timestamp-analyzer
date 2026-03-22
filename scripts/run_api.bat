@echo off
REM EMR Timestamp Analyzer - API Server Startup Script (Windows)
REM Usage: scripts\run_api.bat [port]

setlocal

set SCRIPT_DIR=%~dp0
set PROJECT_DIR=%SCRIPT_DIR%..
set PORT=%1
if "%PORT%"=="" set PORT=8000

REM Change to project directory
cd /d "%PROJECT_DIR%"

REM Check if virtual environment exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

REM Check if .env file exists, if not copy from .env.example
if not exist ".env" if exist ".env.example" (
    echo Warning: .env file not found, copying from .env.example
    copy .env.example .env
)

echo ==========================================
echo EMR Timestamp Analyzer - API Server
echo ==========================================
echo Project directory: %PROJECT_DIR%
echo Port: %PORT%
echo API Docs: http://localhost:%PORT%/docs
echo ==========================================

REM Start the API server
python -m uvicorn src.api.main:app --host 0.0.0.0 --port %PORT% --reload

endlocal