@echo off
cd /d %~dp0

.venv\Scripts\python.exe run.pyif errorlevel 1 pause
