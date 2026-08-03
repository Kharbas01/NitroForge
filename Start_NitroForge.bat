@echo off
title NitroForge 4K — Launcher
cd /d "%~dp0"

:: Check agar venv (virtual environment) bana hua hai
if exist "venv\Scripts\pythonw.exe" (
    start "" "venv\Scripts\pythonw.exe" main.py
    exit
)

if exist "venv\Scripts\python.exe" (
    start "" "venv\Scripts\python.exe" main.py
    exit
)

:: Agar venv nahi hai toh system Python use karega
start "" pythonw main.py 2>nul || start "" python main.py
exit