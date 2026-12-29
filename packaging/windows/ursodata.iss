; Inno Setup script for ursoDATA (called by build.ps1 with /DAppVersion and /DSrcDir)
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
[Setup]
AppId={{6E7B4C2A-5D1F-4B8E-9C3A-7D2E5F1A0B34}
AppName=ursoDATA
AppVersion={#AppVersion}
AppPublisher=ursoSOFT
DefaultDirName={autopf}\ursoDATA
DefaultGroupName=ursoDATA
UninstallDisplayIcon={app}\ursoDATA.ico
ChangesAssociations=yes
OutputBaseFilename=ursoDATA-{#AppVersion}-windows-setup
SetupIconFile=ursoDATA.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "ursoDATA.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\ursoDATA"; Filename: "{app}\ursoDATA.exe"; IconFilename: "{app}\ursoDATA.ico"; AppUserModelID: "ursoSOFT.ursoDATA"
Name: "{autodesktop}\ursoDATA"; Filename: "{app}\ursoDATA.exe"; IconFilename: "{app}\ursoDATA.ico"; AppUserModelID: "ursoSOFT.ursoDATA"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\ursoDATA.exe"; Description: "Start ursoDATA"; Flags: nowait postinstall skipifsilent
