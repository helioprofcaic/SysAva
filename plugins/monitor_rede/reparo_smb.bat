@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "PY=%~dp0..\..\.sysenv\Scripts\python.exe"
if exist "%PY%" (
    "%PY%" "%~dp0reparo_smb.py" %*
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 "%~dp0reparo_smb.py" %*
    ) else (
        python "%~dp0reparo_smb.py" %*
    )
)

if "%~1"=="" pause
