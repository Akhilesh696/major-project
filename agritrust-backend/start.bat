@echo off
echo Starting AgriTrust ML Backend...
echo API will be available at http://localhost:8000
echo Press Ctrl+C to stop
echo.
cd /d "%~dp0"
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
