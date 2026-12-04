; Inno Setup script for the PocketLog Windows installer.
; Build after PyInstaller has produced dist\PocketLog:
;   iscc /DAppVersion=2.2.0 packaging\windows\pocketlog.iss
; Output: dist\PocketLog-Setup-<version>.exe

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Keep AppId fixed forever so new versions upgrade the existing install.
AppId={{98CF62D6-0F83-441F-A817-71A3DDE6B2C5}
AppName=PocketLog
AppVersion={#AppVersion}
AppVerName=PocketLog {#AppVersion}
AppPublisher=solitarybear
AppPublisherURL=https://github.com/solitarybear/PocketLog
AppSupportURL=https://github.com/solitarybear/PocketLog/issues
; Per-user install: no administrator rights needed.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\PocketLog
DefaultGroupName=PocketLog
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=PocketLog-Setup-{#AppVersion}
SetupIconFile=..\..\pocketlog\ui\assets\pocketlog.ico
UninstallDisplayIcon={app}\PocketLog.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Your expenses live in %APPDATA%\PocketLog and are kept on uninstall.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\PocketLog\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PocketLog"; Filename: "{app}\PocketLog.exe"
Name: "{group}\Uninstall PocketLog"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PocketLog"; Filename: "{app}\PocketLog.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PocketLog.exe"; Description: "{cm:LaunchProgram,PocketLog}"; Flags: nowait postinstall skipifsilent
