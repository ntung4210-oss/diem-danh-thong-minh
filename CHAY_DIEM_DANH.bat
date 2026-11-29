@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Diem danh thong minh - DONG CUA SO NAY DE TAT PHAN MEM

if not exist venv\Scripts\python.exe (
  echo Chua cai dat tren may nay, dang chay CAI_DAT.bat...
  call CAI_DAT.bat
)
if not exist venv\Scripts\python.exe exit /b 1

echo Dang khoi dong, trinh duyet se tu mo sau vai giay...
venv\Scripts\python.exe app.py
if errorlevel 1 pause
