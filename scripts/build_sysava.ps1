#requires -Version 5.1
param(
    [switch]$SkipTests,
    [switch]$SkipCore,
    [switch]$SkipPlugins
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "==> Build Windows SysAva" -ForegroundColor Cyan
$py = Join-Path $Root ".sysenv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Criando .sysenv com Python 3.11..."
    & py -3.11 -m venv (Join-Path $Root ".sysenv")
}
if (-not (Test-Path $py)) { throw "Nao foi possivel encontrar/criar .sysenv." }

if (-not $SkipCore) {
    Write-Host "==> Instalando dependencias (pode demorar)..." -ForegroundColor Cyan
    & $py -m pip install --upgrade pip --quiet
    & $py -m pip install -r (Join-Path $Root "requirements.txt") --quiet
    & $py -m pip install "pywebview>=5.3,<6.0" --quiet
    if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar dependencias." }

    if (-not $SkipTests) {
        Write-Host "==> Rodando testes..." -ForegroundColor Cyan
        & $py -m pytest tests -q
        if ($LASTEXITCODE -ne 0) { throw "Testes falharam; build abortado." }
    }

    Get-Process -Name SysAva -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 700
    Write-Host "==> PyInstaller..." -ForegroundColor Cyan
    & $py -m PyInstaller --noconfirm --clean (Join-Path $Root "SysAva.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou." }
    $distDir = Join-Path $Root "dist\SysAva"
    if (-not (Test-Path $distDir)) { throw "Saida dist\SysAva nao encontrada." }
    $zip = Join-Path $Root "dist\SysAva_windows.zip"
    if (Test-Path $zip) { Remove-Item -LiteralPath $zip -Force }
    Compress-Archive -Path (Join-Path $distDir "*") -DestinationPath $zip -Force
    Write-Host ("==> Build OK: {0}" -f (Join-Path $distDir "SysAva.exe"))
    Write-Host ("==> Zip: {0}" -f $zip)
}

if (-not $SkipPlugins) {
    Write-Host "==> Preparando plugins para instalacao..." -ForegroundColor Cyan
    $stage = Join-Path $Root "dist\plugins_build"
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    $plugins = @("monitor_rede","notas","frequencia","grade","agenda","registro","atividades","planos")
    foreach ($p in $plugins) {
        $src = Join-Path $Root "plugins\$p"
        if (-not (Test-Path $src)) { Write-Host "Aviso: plugin $p nao encontrado." -ForegroundColor Yellow; continue }
        $dst = Join-Path $stage $p
        Copy-Item -Recurse -Force $src $dst
        Get-ChildItem -Recurse -Force $dst -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host "==> Plugins preparados em $stage"
}

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
$isccPath = if ($iscc) { $iscc.Source } else { $null }
if (-not $isccPath) {
    $candidatos = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    $isccPath = $candidatos | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if ($isccPath) {
    if (-not $SkipCore) {
        Write-Host "==> Gerando SysAva_Setup.exe..." -ForegroundColor Cyan
        & $isccPath (Join-Path $Root "installer\SysAva.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup (SysAva.iss) falhou." }
    }
    if (-not $SkipPlugins) {
        Write-Host "==> Gerando SysAva_Plugins_Setup.exe..." -ForegroundColor Cyan
        & $isccPath (Join-Path $Root "installer\SysAva_Plugins.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup (SysAva_Plugins.iss) falhou." }
    }
    Get-ChildItem (Join-Path $Root "dist") -Filter "SysAva*Setup.exe" | ForEach-Object {
        Write-Host ("==> Instalador: {0}" -f $_.FullName) -ForegroundColor Green
    }
} else {
    Write-Host "Inno Setup (iscc) nao encontrado; use o zip ou instale o Inno Setup." -ForegroundColor Yellow
}
