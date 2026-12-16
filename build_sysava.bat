@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo   SysAva - Build Windows (core + plugins)
echo ============================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build_sysava.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo Build falhou com codigo %RC%.
) else (
  echo Build concluido. Artefatos em dist\:
  echo   - dist\SysAva\SysAva.exe
  echo   - dist\SysAva_windows.zip
  echo   - dist\SysAva_Setup.exe
  echo   - dist\SysAva_Plugins_Setup.exe
)
if not "%NOPAUSE%"=="1" pause
exit /b %RC%
