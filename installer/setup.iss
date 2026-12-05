; Inno Setup script. CI passes:  ISCC /DMyAppVersion=1.0.0 installer\setup.iss
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "ParfumSales"
#define MyAppDisplay "Parfum Sales"

[Setup]
; Never change AppId between versions: it is how upgrades are recognised.
AppId={{6E1D1B7A-4C0B-4B8A-9D52-7B5C1F0A9E31}
AppName={#MyAppDisplay}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppName}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppDisplay}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename={#MyAppName}-Setup-{#MyAppVersion}
SetupIconFile=..\app\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppName}.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\{#MyAppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppDisplay}"; Filename: "{app}\{#MyAppName}.exe"
Name: "{autodesktop}\{#MyAppDisplay}"; Filename: "{app}\{#MyAppName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppName}.exe"; Description: "Launch {#MyAppDisplay}"; Flags: nowait postinstall skipifsilent

; Uninstall removes only the program folder. User data lives in %APPDATA%\ParfumSales and is intentionally
; NOT listed under [UninstallDelete], so sales data, settings and backups survive uninstall / reinstall.
