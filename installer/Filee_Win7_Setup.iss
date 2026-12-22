; Inno Setup Script for Filee Classic v1.0.2
; Windows 7 SP1 64-bit (x64) & Modern Windows Installer

#define MyAppName "Filee Classic"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "Filee Classic"
#define MyAppExeName "Filee_Win7.exe"

[Setup]
AppId={{8F3B9A1C-4E2D-4A7B-9C1E-2D5F8A7B6C3D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=6.1sp1
DefaultDirName={autopf}\Filee
DefaultGroupName=Filee
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=Filee_Classic_Setup
SetupIconFile=..\assets\filee.ico
WizardStyle=modern
LicenseFile=..\LICENSE
WizardImageFile=..\assets\filee.png
WizardSmallImageFile=..\assets\filee.png
Compression=lzma2/ultra64
SolidCompression=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce
Name: "contextmenu"; Description: "Install Explorer context menu ""Convert with Filee"""; GroupDescription: "Windows Integration:"; Flags: checkedonce
Name: "startup"; Description: "Run Filee in the background at Windows startup"; GroupDescription: "Windows Integration:"; Flags: checkedonce

[Files]
Source: "..\dist\Filee_Win7\*"; DestDir: "{app}"; Excludes: "\filee_data\*,\portable.flag"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\assets\filee.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\assets\filee.png"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSES\*"; DestDir: "{app}\LICENSES"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\filee.ico"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Filee"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\filee.ico"; Tasks: desktopicon

[Registry]
; Explorer Context Menu for Files (HKCU - no Admin required)
Root: HKCU; Subkey: "Software\Classes\*\shell\FileeConvert"; ValueType: string; ValueName: ""; ValueData: "Convert with Filee"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\FileeConvert"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"",0"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\*\shell\FileeConvert\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey; Tasks: contextmenu

; Explorer Context Menu for Directories (HKCU - no Admin required)
Root: HKCU; Subkey: "Software\Classes\Directory\shell\FileeConvert"; ValueType: string; ValueName: ""; ValueData: "Convert with Filee"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\FileeConvert"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"",0"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\FileeConvert\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey; Tasks: contextmenu

; Run at Windows Startup (HKCU)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "FileeWin7Portable"; ValueData: """{app}\{#MyAppExeName}"" --tray"; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--tray"; Description: "Start Filee in the background"; Flags: nowait postinstall skipifsilent

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  // Ensure any running instance of Filee_Win7.exe is closed before overwriting
  Exec('taskkill.exe', '/F /IM Filee_Win7.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  // Clear any earlier Filee startup registration. The optional startup task
  // recreates it only when the user explicitly selects that task.
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'FileeWin7Portable');
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Filee_Win7');
  Result := '';
end;
