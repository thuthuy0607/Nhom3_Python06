@echo off
title He thong Quan ly Kho Nguyen lieu Quan an
echo Dang khoi chay ung dung Python...
cd /d "%~dp0"
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Gap loi khi chay main.py. Dang thu chay voi app_single_file.py...
    python app_single_file.py
)
pause
