; AI Arcade - Windows installer (Inno Setup 6).
; Built by player/build.py:  ISCC /DAppVersion=1.0.0 /DStageDir=...\build\stage /DOutputDir=...\dist ai-arcade.iss
; Installs for the current user only (no administrator needed). Player data lives in
; %LOCALAPPDATA%\AI Arcade, outside the program folder, so updates and uninstalls keep it.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F3B8A52-2C1E-4D7A-9B0F-41A2C7E9D3B4}
AppName=AI Arcade
AppVersion={#AppVersion}
AppPublisher=AI Arcade student project
DefaultDirName={localappdata}\Programs\AI Arcade
DefaultGroupName=AI Arcade
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=AI-Arcade-Setup-{#AppVersion}
SetupIconFile={#StageDir}\ai-arcade.ico
UninstallDisplayIcon={app}\ai-arcade.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put an AI Arcade icon on the desktop"; Flags: unchecked

[InstallDelete]
; A new version replaces the old program files completely (player data is elsewhere and stays).
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\libs"
Type: filesandordirs; Name: "{app}\web"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AI Arcade"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\player\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\ai-arcade.ico"
Name: "{group}\Uninstall AI Arcade"; Filename: "{uninstallexe}"
Name: "{userdesktop}\AI Arcade"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\player\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\ai-arcade.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\player\launcher.py"""; WorkingDir: "{app}"; Description: "Start AI Arcade now"; Flags: nowait postinstall skipifsilent
