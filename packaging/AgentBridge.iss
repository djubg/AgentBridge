#ifndef BuildOutput
  #define BuildOutput "..\dist"
#endif

[Setup]
AppId={{1C048E72-A4F6-4D6C-B1B4-B5E35F40280F}
AppName=AgentBridge
AppVersion=1.1.0
DefaultDirName={code:InstallDirectory}
DefaultGroupName=AgentBridge
DisableProgramGroupPage=yes
UsePreviousAppDir=not IsPortable
Uninstallable=not IsPortable
UninstallDisplayIcon={app}\AgentBridge.exe
SetupIconFile=AgentBridge.ico
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#BuildOutput}
OutputBaseFilename=AgentBridge-Setup-x64
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=no
RestartApplications=no
LanguageDetectionMethod=none

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "{#BuildOutput}\AgentBridge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AgentBridge"; Filename: "{app}\AgentBridge.exe"; Check: not IsPortable

[CustomMessages]
french.ConfigureClients=Relier les clients IA installés et utiliser les dossiers déjà approuvés
english.ConfigureClients=Connect installed AI clients and use their already approved folders

[Tasks]
Name: "configureclients"; Description: "{cm:ConfigureClients}"; Check: not IsPortable

[Run]
Filename: "{app}\AgentBridgeMcp.exe"; Parameters: "configure-clients"; Tasks: configureclients; Flags: logoutput; Check: not IsPortable
Filename: "{app}\AgentBridge.exe"; Description: "{cm:LaunchProgram,AgentBridge}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\AgentBridgeMcp.exe"; Parameters: "unconfigure-clients"; Flags: runhidden; RunOnceId: "UnconfigureAgentBridge"

[Code]
function IsPortable: Boolean;
begin
  Result := ExpandConstant('{param:portable|0}') = '1';
end;

function InstallDirectory(Param: String): String;
begin
  if IsPortable then
    Result := ExpandConstant('{userdesktop}\AgentBridge portable')
  else
    Result := ExpandConstant('{localappdata}\Programs\AgentBridge');
end;
