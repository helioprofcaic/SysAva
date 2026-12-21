#define MyAppName "SysAva"
#define MyAppVersion "1.0.3"
#define MyAppPublisher "SysAva"
#define MyAppExeName "SysAva.exe"

[Setup]
AppId={{A7C1B5C2-9C16-4D1A-9D1A-5D5F1C0A2026}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableDirPage=no
DisableProgramGroupPage=no
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=SysAva_Setup
SetupIconFile=..\assets\sysava.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na &Área de Trabalho"; GroupDescription: "Atalhos:"
Name: "startmenuicon"; Description: "Criar atalho no Menu &Iniciar"; GroupDescription: "Atalhos:"

[Files]
Source: "..\dist\SysAva\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Modelos de credenciais (placeholders): o usuario preenche os seus arquivos .env/secrets/credentials.
Source: "..\dist\SysAva\_internal\templates\env.example"; DestDir: "{userdocs}\SysAva"; DestName: ".env.example"; Flags: onlyifdoesntexist ignoreversion
Source: "..\dist\SysAva\_internal\templates\secrets.toml.example"; DestDir: "{userdocs}\SysAva\.streamlit"; DestName: "secrets.toml.example"; Flags: onlyifdoesntexist ignoreversion
Source: "..\dist\SysAva\_internal\templates\credentials.example.json"; DestDir: "{userdocs}\SysAva\data"; DestName: "credentials.example.json"; Flags: onlyifdoesntexist ignoreversion
Source: "..\dist\SysAva\_internal\templates\drive_credentials.example.json"; DestDir: "{userdocs}\SysAva\data"; DestName: "drive_credentials.example.json"; Flags: onlyifdoesntexist ignoreversion
Source: "..\dist\SysAva\_internal\templates\LEIA-CREDENCIAIS.txt"; DestDir: "{userdocs}\SysAva"; DestName: "LEIA-CREDENCIAIS.txt"; Flags: onlyifdoesntexist ignoreversion

[Dirs]
; Dados e plugins ficam em Documentos\SysAva; plugins\ é irmão de data\ (fora de data).
Name: "{userdocs}\SysAva"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\data"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\data\logs"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\data\Turmas"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\data\repo"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\.streamlit"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\plugins"; Flags: uninsneveruninstall
Name: "{userdocs}\SysAva\backups"; Flags: uninsneveruninstall

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent
