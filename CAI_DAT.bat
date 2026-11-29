@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Cai dat Diem danh thong minh

where python >nul 2>nul
if errorlevel 1 goto :khong_python

if exist venv\Scripts\python.exe goto :cai_thu_vien
echo Dang tao moi truong ao...
python -m venv venv
if errorlevel 1 goto :loi

:cai_thu_vien
echo Dang cai thu vien, lan dau mat vai phut...
venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :loi

venv\Scripts\python.exe cai_dat.py
if errorlevel 1 goto :loi
echo.
pause
exit /b 0

:khong_python
echo [LOI] May chua co Python.
echo Hay cai Python 3.11 tu https://www.python.org va TICH o "Add python.exe to PATH",
echo sau do bam dup lai file nay.
pause
exit /b 1

:loi
echo.
echo [LOI] Cai dat khong thanh cong. Chup man hinh cua so nay gui nhom ho tro.
pause
exit /b 1
