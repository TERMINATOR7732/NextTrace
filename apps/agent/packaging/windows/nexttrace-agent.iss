; NextTrace Diagnostic Agent - Inno Setup 6 Per-User Windows Installer
; Zero elevated privileges required (DPAPI binds credentials to current Windows user).

#define MyAppName "NextTrace Diagnostic Agent"
#define MyAppVersion "0.7.0"
#define MyAppPublisher "NextTrace"
#define MyAppExeName "nexttrace-agent.exe"

[Setup]
AppId={{8D6D473A-7814-4C94-820A-6F7C5D6F22E1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\NextTrace\AgentApp
DisableDirPage=no
DefaultGroupName=NextTrace
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=NextTraceAgent-Setup-{#MyAppVersion}
SetupIconFile=nexttrace-agent.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Installer (Unsigned)
VersionInfoProductName={#MyAppName}
LicenseFile=PACKAGING_NOTICE.txt

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "addtopath"; Description: "Add NextTrace Agent CLI to your user PATH (recommended)"
Name: "autostart"; Description: "Start NextTrace Agent automatically when signing in to Windows"; Flags: unchecked

[Files]
Source: "..\..\dist\nexttrace-agent.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "PACKAGING_NOTICE.txt"; DestDir: "{app}"; DestName: "NOTICE.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\NextTrace Agent Status"; Filename: "{cmd}"; Parameters: "/k ""{app}\{#MyAppExeName}"" status"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall NextTrace Agent"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "install-autostart"; Tasks: autostart; Flags: runhidden waituntilterminated

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopAgent"
Filename: "{app}\{#MyAppExeName}"; Parameters: "uninstall-autostart"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveAutostart"

[Code]
function SplitHasDir(const PathVal, TargetDir: string): Boolean;
var
  NormalizedPath, NormalizedTarget: string;
begin
  NormalizedPath := ';' + Uppercase(Trim(PathVal)) + ';';
  NormalizedTarget := ';' + Uppercase(RemoveBackslashUnlessRoot(Trim(TargetDir))) + ';';
  Result := Pos(NormalizedTarget, NormalizedPath) > 0;
end;

procedure AddToUserPath(const DirPath: string);
var
  CurrentPath, CleanDir, UpdatedPath: string;
begin
  CleanDir := RemoveBackslashUnlessRoot(DirPath);
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', CurrentPath) then
    CurrentPath := '';
  if SplitHasDir(CurrentPath, CleanDir) then
    Exit;
  if Trim(CurrentPath) = '' then
    UpdatedPath := CleanDir
  else if CurrentPath[Length(CurrentPath)] = ';' then
    UpdatedPath := CurrentPath + CleanDir
  else
    UpdatedPath := CurrentPath + ';' + CleanDir;
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', UpdatedPath);
end;

procedure RemoveFromUserPath(const DirPath: string);
var
  CurrentPath, CleanDir, Item, ResultPath: string;
  SepPos: Integer;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', CurrentPath) then
    Exit;
  CleanDir := Uppercase(RemoveBackslashUnlessRoot(DirPath));
  ResultPath := '';
  while CurrentPath <> '' do
  begin
    SepPos := Pos(';', CurrentPath);
    if SepPos > 0 then
    begin
      Item := Copy(CurrentPath, 1, SepPos - 1);
      Delete(CurrentPath, 1, SepPos);
    end
    else
    begin
      Item := CurrentPath;
      CurrentPath := '';
    end;
    if (Trim(Item) <> '') and (Uppercase(RemoveBackslashUnlessRoot(Trim(Item))) <> CleanDir) then
    begin
      if ResultPath <> '' then
        ResultPath := ResultPath + ';';
      ResultPath := ResultPath + Item;
    end;
  end;
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', ResultPath);
end;

procedure WipeExplicitAgentStateDir();
var
  StateDir, LogsDir: string;
begin
  StateDir := ExpandConstant('{localappdata}\NextTrace\Agent');
  LogsDir := StateDir + '\logs';
  if DirExists(LogsDir) then
    DelTree(LogsDir, True, True, True);
  DeleteFile(StateDir + '\device_token.bin');
  DeleteFile(StateDir + '\credentials.dat');
  DeleteFile(StateDir + '\identity.json');
  DeleteFile(StateDir + '\config.json');
  DeleteFile(StateDir + '\runtime_state.json');
  DeleteFile(StateDir + '\agent.pid');
  DeleteFile(StateDir + '\agent.lock');
  if DirExists(StateDir) then
    RemoveDir(StateDir);
  RemoveDir(ExpandConstant('{localappdata}\NextTrace'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('addtopath') then
      AddToUserPath(ExpandConstant('{app}'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  StateDir, PurgeParam: string;
  ShouldPurge: Boolean;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RemoveFromUserPath(ExpandConstant('{app}'));
    PurgeParam := ExpandConstant('{param:PURGESTATE|0}');
    StateDir := ExpandConstant('{localappdata}\NextTrace\Agent');
    ShouldPurge := (PurgeParam = '1');
    if (not ShouldPurge) and (not UninstallSilent) and DirExists(StateDir) then
    begin
      ShouldPurge := MsgBox(
        'Do you want to remove stored NextTrace agent credentials (device_token.bin), configuration, and logs in:' + #13#10 +
        StateDir + #13#10#13#10 +
        'Choose Yes to wipe credentials and unenroll cleanly, or No to preserve credentials for future reinstall.',
        mbConfirmation,
        MB_YESNO or MB_DEFBUTTON2
      ) = IDYES;
    end;
    if ShouldPurge then
      WipeExplicitAgentStateDir();
  end;
end;
