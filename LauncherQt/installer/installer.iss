; Ritro Launcher (Qt) installer — Inno Setup 6
#define MyAppName "Ritro Launcher"
#ifndef MyAppVersion
#define MyAppVersion "0.1.0"
#endif

[Setup]
AppId={{A7B4C2E1-5D3F-4C8B-9E2A-6F1D3B4C5E6A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=RitroHub
AppPublisherURL=https://ritrohub.ir
AppSupportURL=https://ritrohub.ir
DefaultDirName={autopf}\Ritro Launcher Qt
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline dialog
OutputDir=..\dist
OutputBaseFilename=RitroLauncher-Qt-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\RitroLauncher-Qt.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoCompany=RitroHub
VersionInfoDescription=Ritro Launcher (Qt) installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "..\dist\RitroLauncher-Qt.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Ritro Launcher"; Filename: "{app}\RitroLauncher-Qt.exe"
Name: "{autodesktop}\Ritro Launcher"; Filename: "{app}\RitroLauncher-Qt.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\ritro"; ValueType: string; ValueName: ""; ValueData: "URL:Ritro Protocol"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\ritro"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\ritro\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\RitroLauncher-Qt.exe,0"
Root: HKA; Subkey: "Software\Classes\ritro\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\RitroLauncher-Qt.exe"" ""%1"""

[Run]
Filename: "{app}\RitroLauncher-Qt.exe"; Description: "Launch Ritro Launcher"; Flags: nowait postinstall skipifsilent
