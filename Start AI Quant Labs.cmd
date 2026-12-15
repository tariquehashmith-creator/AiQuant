@echo off
cd /d "%~dp0"
echo Starting AI Quant Labs. Keep this window open while using the dashboard.
".venv\Scripts\python.exe" infra\windows.py
if errorlevel 1 pause
