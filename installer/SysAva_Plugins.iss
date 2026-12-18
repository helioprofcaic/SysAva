#define MyAppName "SysAva - Plugins"
#define MyAppVersion "1.0.3"
#define MyAppPublisher "SysAva"

[Setup]
AppId={{B8D2C6D3-AD27-4E2B-8E2B-6E6A2D1B2026}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={userdocs}\SysAva\plugins
DefaultGroupName=SysAva
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=SysAva_Plugins_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
DisableReadyPage=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Components]
Name: "monitor_rede"; Description: "Monitor de Laboratório (monitor_rede)"; Types: full custom
Name: "notas"; Description: "Gestão de Notas (notas)"; Types: full custom
Name: "frequencia"; Description: "Diário de Frequência (frequencia)"; Types: full custom
Name: "grade"; Description: "Grade Semanal (grade)"; Types: full custom
Name: "agenda"; Description: "Agenda (agenda)"; Types: full custom
Name: "registro"; Description: "Registro de Aula (registro)"; Types: full custom
Name: "atividades"; Description: "Atividades Diárias (atividades)"; Types: full custom
Name: "planos"; Description: "Planos de Aula TXT (planos)"; Types: full custom

[Files]
Source: "..\dist\plugins_build\monitor_rede\*"; DestDir: "{app}\monitor_rede"; Components: monitor_rede; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\monitor_runtime\*"; DestDir: "{userdocs}\SysAva\data\repo\plugins\monitor"; Components: monitor_rede; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\notas\*"; DestDir: "{app}\notas"; Components: notas; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\frequencia\*"; DestDir: "{app}\frequencia"; Components: frequencia; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\grade\*"; DestDir: "{app}\grade"; Components: grade; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\agenda\*"; DestDir: "{app}\agenda"; Components: agenda; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\registro\*"; DestDir: "{app}\registro"; Components: registro; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\atividades\*"; DestDir: "{app}\atividades"; Components: atividades; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\plugins_build\planos\*"; DestDir: "{app}\planos"; Components: planos; Flags: ignoreversion recursesubdirs createallsubdirs
