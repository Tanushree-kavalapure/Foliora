@echo off
title Foliora - Smart Book Sharing
cd /d "%~dp0"
if not exist .venv (
  echo Creating Python environment...
  py -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Starting Foliora...
python app.py
pause
