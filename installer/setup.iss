; MT5 Observer 安装脚本
#define MyAppName "MT5 Observer"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "AI Trading"
#define MyAppExeName "MT5_Observer.exe"
#define MyAppURL "https://www.example.com"

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DisableDirPage=no
DefaultGroupName={#MyAppName}
OutputDir=..\output
OutputBaseFilename=MT5_Observer_Setup_v{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "chinesesimplified"; MessagesFile: "C:\Program1\Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "其他任务:"; Flags: checkedonce

[Files]
Source: "..\dist\MT5_Observer\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\MT5_Observer\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "运行 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
var
  ResultCode: Integer;

function InitializeSetup(): Boolean;
begin
  Result := True;
  // 尝试关闭正在运行的应用程序
  Exec('taskkill', '/F /IM MT5_Observer.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  IsUpdate: Boolean;
begin
  if CurStep = ssInstall then
  begin
    // 检查是否已经安装过
    IsUpdate := DirExists(ExpandConstant('{app}'));
    if IsUpdate then
    begin
      if MsgBox('检测到已安装旧版本，是否进行覆盖安装？' + #13#10 + 
                '（您的配置将被保留）', mbConfirmation, MB_YESNO) = IDNO then
      begin
        WizardForm.Close;
      end;
    end;
  end;
end;
