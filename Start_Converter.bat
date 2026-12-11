@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (
 .venv\Scripts\python.exe universal_converter.py
) else (
 py universal_converter.py
)
if errorlevel 1 pause
