[Setup]
AppId={{A97C723F-13AA-4F07-8F67-7F3E2CF1E3B0}
AppName=Universal Converter
AppVersion=3.0.0
DefaultDirName={localappdata}\Programs\UniversalConverter
DefaultGroupName=Universal Converter
PrivilegesRequired=lowest
OutputDir=installer_output
OutputBaseFilename=UniversalConverter-3.0.0-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\UniversalConverter.exe
[Files]
Source: "dist\UniversalConverter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\Universal Converter"; Filename: "{app}\UniversalConverter.exe"
Name: "{autodesktop}\Universal Converter"; Filename: "{app}\UniversalConverter.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\UniversalConverter.exe"; Description: "Launch Universal Converter"; Flags: nowait postinstall skipifsilent
