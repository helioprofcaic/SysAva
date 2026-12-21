@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

set "APP_NAME=SysAva"
set "INSTALL_DIR=C:\Local\Programs\%APP_NAME%"
set "VENV=.sysenv"
set "PY=%VENV%\Scripts\python.exe"

echo ==========================================
echo   Build e instalacao local - %APP_NAME%
echo   (sem instalador/assinatura, estilo BlueMediaDown)
echo ==========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Python nao encontrado no PATH. Instale o Python 3.11+.
    pause
    exit /b 1
)

:: 1. Ambiente virtual
if not exist "%PY%" (
    echo [INFO] Criando ambiente virtual %VENV%...
    python -m venv "%VENV%"
)
"%PY%" --version >nul 2>&1
if errorlevel 1 (
    echo [AVISO] Ambiente virtual invalido. Recriando...
    rmdir /s /q "%VENV%"
    python -m venv "%VENV%"
)
if not exist "%PY%" (
    echo [ERRO] Falha ao criar o ambiente virtual.
    pause
    exit /b 1
)

:: 2. Dependencias de build
echo [INFO] Instalando dependencias e PyInstaller...
"%PY%" -m pip install --upgrade pip --quiet
"%PY%" -m pip install -r requirements.txt --quiet
"%PY%" -m pip install pyinstaller --quiet
if errorlevel 1 (
    echo [ERRO] Falha ao instalar as dependencias.
    pause
    exit /b 1
)

:: 3. Build (PyInstaller + estagio dos plugins) sem gerar instaladores Inno Setup
echo [INFO] Gerando build com PyInstaller...
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\build_sysava.ps1" -SkipInstallers
if errorlevel 1 (
    echo [ERRO] Falha no build.
    pause
    exit /b 1
)
if not exist "dist\SysAva\SysAva.exe" (
    echo [ERRO] dist\SysAva\SysAva.exe nao encontrado.
    pause
    exit /b 1
)

:: 4. Instala em C:\Local\Programs\SysAva
echo [INFO] Instalando em "%INSTALL_DIR%"...
taskkill /IM "%APP_NAME%.exe" /F >nul 2>&1
timeout /t 1 /nobreak >nul
if not exist "C:\Local\Programs" mkdir "C:\Local\Programs"
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
robocopy "dist\SysAva" "%INSTALL_DIR%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
    echo [ERRO] Falha ao copiar os arquivos do app.
    pause
    exit /b 1
)

:: 5. Runtime em Documentos\SysAva + plugins (mesmo layout do SysAva_Plugins_Setup)
set "RUNTIME=%USERPROFILE%\Documents\SysAva"
if not exist "%RUNTIME%\data\logs" mkdir "%RUNTIME%\data\logs"
if not exist "%RUNTIME%\data\Turmas" mkdir "%RUNTIME%\data\Turmas"
if not exist "%RUNTIME%\data\repo" mkdir "%RUNTIME%\data\repo"
if not exist "%RUNTIME%\plugins" mkdir "%RUNTIME%\plugins"
if not exist "%RUNTIME%\backups" mkdir "%RUNTIME%\backups"
if not exist "%RUNTIME%\.streamlit" mkdir "%RUNTIME%\.streamlit"

if exist "dist\plugins_build" (
    echo [INFO] Instalando plugins em "%RUNTIME%\plugins"...
    for %%P in (monitor_rede notas frequencia grade agenda registro atividades planos) do (
        if exist "dist\plugins_build\%%P" (
            if not exist "%RUNTIME%\plugins\%%P" mkdir "%RUNTIME%\plugins\%%P"
            robocopy "dist\plugins_build\%%P" "%RUNTIME%\plugins\%%P" /E /NFL /NDL /NJH /NJS /NP >nul
        )
    )
    if exist "dist\plugins_build\monitor_runtime" (
        if not exist "%RUNTIME%\data\repo\plugins\monitor" mkdir "%RUNTIME%\data\repo\plugins\monitor"
        robocopy "dist\plugins_build\monitor_runtime" "%RUNTIME%\data\repo\plugins\monitor" /E /NFL /NDL /NJH /NJS /NP >nul
    )
)

:: 6. Atalhos (Area de Trabalho + Menu Iniciar)
echo [INFO] Criando atalhos...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$exe='%INSTALL_DIR%\%APP_NAME%.exe'; $ws=New-Object -ComObject WScript.Shell; $alvos=@((Join-Path ([Environment]::GetFolderPath('Desktop')) 'SysAva.lnk'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'SysAva.lnk')); foreach($lnk in $alvos){ $s=$ws.CreateShortcut($lnk); $s.TargetPath=$exe; $s.WorkingDirectory='%INSTALL_DIR%'; $s.IconLocation=$exe; $s.Save() }" >nul 2>&1

echo.
echo [OK] Instalado em: %INSTALL_DIR%
echo      Executavel:   %INSTALL_DIR%\%APP_NAME%.exe
echo      Runtime:      %RUNTIME%
echo      Atalhos criados (Desktop e Menu Iniciar).
echo.
pause
