; CLOVE for Windows 10 and 11: a per-user installer (no administrator rights needed).
; Build:  iscc /DMyVersion=0.3.0 packaging\windows\clove.iss    (Inno Setup 6, https://jrsoftware.org/isinfo.php)
; It expects the files staged by packaging\build-windows.ps1 in build\stage (and Clove Notch in build\notch).
; After copying the files it runs install.ps1, which sets up Python packages, your name and Gemini key,
; start-at-login, the Chrome extension and the notch, asking before each step.
#ifndef MyVersion
  #define MyVersion "0.0.0"
#endif
#define Root "..\.."

[Setup]
AppId={{6C1E5D2A-9F0B-4C7E-B7B1-C10E0C10E003}
AppName=CLOVE
AppVersion={#MyVersion}
AppPublisher=R. Aryan
AppPublisherURL=https://github.com/aryank2212/CLOVE
DefaultDirName={localappdata}\Programs\CLOVE
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#Root}\dist
OutputBaseFilename=CLOVE-{#MyVersion}-windows-x64-setup
SetupIconFile={#Root}\notch\src-tauri\icons\icon.ico
UninstallDisplayIcon={app}\clove.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#Root}\LICENSE

[Files]
Source: "{#Root}\build\stage\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#Root}\notch\src-tauri\icons\icon.ico"; DestDir: "{app}"; DestName: "clove.ico"
Source: "{#Root}\build\notch\*.exe"; DestDir: "{app}\bin"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{userprograms}\CLOVE"; Filename: "{app}\assistant\.venv\Scripts\pythonw.exe"; Parameters: """{app}\assistant\agent.py"""; WorkingDir: "{app}\assistant"; IconFilename: "{app}\clove.ico"
Name: "{userprograms}\CLOVE doctor"; Filename: "{app}\assistant\run.cmd"; Parameters: "--doctor"; WorkingDir: "{app}\assistant"; IconFilename: "{app}\clove.ico"

[Run]
; install.ps1 asks its own questions in a console window; the installer waits for it.
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install.ps1"""; WorkingDir: "{app}"; StatusMsg: "Setting up CLOVE (a console window asks a few questions)…"; Flags: waituntilterminated

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\assistant\scripts\install_autostart.ps1"" -Remove"; Flags: runhidden; RunOnceId: "RemoveAutostart"

[UninstallDelete]
; The Python packages install.ps1 made. Your settings (.env) and CLOVE's memory in your user folders stay.
Type: filesandordirs; Name: "{app}\assistant\.venv"
