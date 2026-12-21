#requires -Version 5.1
param(
    [switch]$SkipTests,
    [switch]$SkipCore,
    [switch]$SkipPlugins,
    [switch]$SkipInstallers,
    [string]$SignPfx = "",
    [string]$SignThumbprint = "",
    [string]$SignPasswordEnv = "CODE_SIGN_PFX_PASSWORD",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# ---------- Assinatura Authenticode opcional (SmartScreen/reputacao) ----------
$script:Signtool = $null
$script:SignArgs = @()
$script:SigningEnabled = $false
if ($SignPfx -or $SignThumbprint) {
    $cand = @()
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { $cand += $cmd.Source }
    $kits = @(
        (Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"),
        (Join-Path $env:ProgramFiles "Windows Kits\10\bin")
    ) | Where-Object { $_ -and (Test-Path $_) }
    foreach ($k in $kits) {
        $cand += Get-ChildItem $k -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '\\x64\\' } |
            Sort-Object FullName -Descending | Select-Object -ExpandProperty FullName
    }
    $script:Signtool = $cand | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $script:Signtool) { throw "signtool.exe nao encontrado (instale Windows SDK)." }
    $script:SignArgs = @("sign", "/fd", "SHA256", "/tr", $TimestampUrl, "/td", "SHA256")
    if ($SignPfx) {
        if (-not (Test-Path $SignPfx)) { throw "PFX de assinatura nao encontrado: $SignPfx" }
        $pwd = [Environment]::GetEnvironmentVariable($SignPasswordEnv)
        if (-not $pwd) { throw "Defina a senha do PFX na variavel de ambiente $SignPasswordEnv." }
        $script:SignArgs += @("/f", $SignPfx, "/p", $pwd)
    } else {
        $script:SignArgs += @("/sha1", $SignThumbprint)
    }
    $script:SigningEnabled = $true
}
function Sign-Arquivo([string]$Caminho) {
    if (-not $script:SigningEnabled) { return }
    if (-not (Test-Path $Caminho)) { Write-Host "Aviso: arquivo para assinar nao encontrado: $Caminho" -ForegroundColor Yellow; return }
    Write-Host "==> Assinando: $(Split-Path -Leaf $Caminho)" -ForegroundColor Cyan
    $signCmdArgs = @($script:SignArgs) + @($Caminho)
    & $script:Signtool @signCmdArgs
    if ($LASTEXITCODE -ne 0) { throw "Falha ao assinar $Caminho (signtool exit $LASTEXITCODE)." }
}
$script:ArquivosProibidos = @(
    ".env", "secrets.toml", "credentials.json", "drive_credentials.json",
    "wizard_portal_session.json", "receiver_secret.key"
)
function Assert-SemSegredos([string[]]$Pastas) {
    $achados = @()
    foreach ($p in $Pastas) {
        if (Test-Path $p) {
            $achados += Get-ChildItem -LiteralPath $p -Recurse -Force -File -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -in $script:ArquivosProibidos }
        }
    }
    if ($achados.Count -gt 0) {
        $lista = ($achados | ForEach-Object { $_.FullName }) -join "`n  "
        throw "Build abortado: credenciais reais encontradas no pacote (use templates/):`n  $lista"
    }
}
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
    Assert-SemSegredos @($distDir)
    Sign-Arquivo (Join-Path $distDir "SysAva.exe")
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
        Get-ChildItem -Recurse -Force $dst -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -in $script:ArquivosProibidos } |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }

    # Runtime do monitor (receiver/agente/tela/bandejas) - copia limpa, sem dados locais
    $monSrc = Join-Path $Root "data\repo\plugins\monitor"
    $monDst = Join-Path $stage "monitor_runtime"
    New-Item -ItemType Directory -Path $monDst -Force | Out-Null
    $monitorRuntime = @(
        "lab_receiver.py", "audit_log.py", "lab_agent.py", "lab_agent.ps1",
        "instalar_tela_sysava.ps1", "sysava_lock.ps1", "aplicar_papel_parede.ps1",
        "aplicar_dns_seguro.ps1", "bloquear_hosts.ps1", "bloquear_hosts.bat",
        "INICIAR_SERVIDOR.ps1", "INICIAR_SERVIDOR.bat", "instalar_servidor_auto.ps1",
        "instalar_servidor_auto.bat", "servidor_watchdog.ps1", "reiniciar_servidor.ps1",
        "reiniciar_servidor.bat", "parar_servidor.ps1", "PARAR_SERVIDOR.bat",
        "diagnostico_servidor.ps1", "diagnostico_servidor.bat", "descobrir_servidor.ps1",
        "corrigir_acesso_pc01.ps1", "CORRIGIR_ACESSO_PC01.bat", "ATUALIZAR_PC01.bat",
        "ATUALIZAR_PC01.txt", "definir_volume.ps1", "gerar_logo_sysava.py",
        "tray_aluno.ps1", "tray_aluno.vbs", "tray_aluno.bat",
        "tray_servidor.ps1", "tray_servidor.vbs", "tray_servidor.bat",
        "config.env.example", "logo_sysava.png", "wallpaper_sysava.png",
        "blocked_apps.json", "acesso_coletivos.json", "lab_labels.json",
        "site_padrao.json", "sysava_padrao.json", "agenda_telas.json", "scan_config.json",
        "desinstalar_monitor_sysava.ps1", "check_sysava.bat"
    )
    foreach ($f in $monitorRuntime) {
        $srcF = Join-Path $monSrc $f
        if (Test-Path -LiteralPath $srcF) {
            Copy-Item -LiteralPath $srcF -Destination $monDst -Force
        } else {
            Write-Host "Aviso: runtime do monitor ausente: $f" -ForegroundColor Yellow
        }
    }
    $monCat = Join-Path $monSrc "categorias"
    if (Test-Path -LiteralPath $monCat) {
        Copy-Item -Recurse -Force $monCat (Join-Path $monDst "categorias")
    }
    Assert-SemSegredos @($stage)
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
if ($SkipInstallers) {
    Write-Host "==> Geracao de instaladores Inno Setup ignorada (-SkipInstallers)." -ForegroundColor Yellow
} elseif ($isccPath) {
    if (-not $SkipCore) {
        Write-Host "==> Gerando SysAva_Setup.exe..." -ForegroundColor Cyan
        & $isccPath (Join-Path $Root "installer\SysAva.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup (SysAva.iss) falhou." }
        Sign-Arquivo (Join-Path $Root "dist\SysAva_Setup.exe")
    }
    if (-not $SkipPlugins) {
        Write-Host "==> Gerando SysAva_Plugins_Setup.exe..." -ForegroundColor Cyan
        & $isccPath (Join-Path $Root "installer\SysAva_Plugins.iss")
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup (SysAva_Plugins.iss) falhou." }
        Sign-Arquivo (Join-Path $Root "dist\SysAva_Plugins_Setup.exe")
    }
    Get-ChildItem (Join-Path $Root "dist") -Filter "SysAva*Setup.exe" | ForEach-Object {
        Write-Host ("==> Instalador: {0}" -f $_.FullName) -ForegroundColor Green
    }
} else {
    Write-Host "Inno Setup (iscc) nao encontrado; use o zip ou instale o Inno Setup." -ForegroundColor Yellow
}
