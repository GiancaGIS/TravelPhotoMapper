#if Ver < EncodeVer(7, 0, 0)
  #error Inno Setup 7 is required to build this installer.
#endif

#define MyAppExeName "TravelPhotoMapper.exe"
#define AppBinary AddBackslash(SourcePath) + "..\..\dist\" + MyAppExeName
#define MyAppName GetStringFileInfo(AppBinary, "ProductName")
#define MyAppVersion GetStringFileInfo(AppBinary, "ProductVersion")
#define MyAppPublisher GetStringFileInfo(AppBinary, "CompanyName")
#if MyAppVersion == "" || MyAppPublisher == ""
  #error Rebuild TravelPhotoMapper.exe with release metadata from pyproject.toml.
#endif

[Setup]
AppId={{CBC36735-F31D-4A2C-BB55-E7E7527FD917}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
LicenseFile=..\..\LICENSE
VersionInfoCompany={#MyAppPublisher}
VersionInfoVersion={#GetVersionNumbersString(AppBinary)}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoProductVersion={#GetVersionNumbersString(AppBinary)}
VersionInfoProductTextVersion={#MyAppVersion}
DefaultDirName={autopf}\TravelPhotoMapper
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist\installer
OutputBaseFilename=TravelPhotoMapper-Setup-{#MyAppVersion}
SetupIconFile=..\..\src\travel_photo_mapper\assets\travel_photo_mapper.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
CloseApplications=yes

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un collegamento sul desktop"; GroupDescription: "Collegamenti aggiuntivi:"; Flags: unchecked

[Files]
Source: "..\..\notices\*"; DestDir: "{app}\notices"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#AppBinary}"; DestDir: "{app}"; Flags: ignoreversion nocompression

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Avvia {#MyAppName}"; Flags: nowait postinstall skipifsilent
