; Installateur Windows, pour l'utilisateur seul : aucun droit d'administrateur.
; Usage : ISCC /DVersion=1.6 scripts\windows\videodownloader.iss
#ifndef Version
  #error Indiquez la version avec /DVersion=...
#endif

[Setup]
; Ne jamais changer cet identifiant : il relie les mises à jour entre elles.
AppId={{6C0B3C0E-5B0B-4C53-9B53-0D8E6B8A5D16}
AppName=VideoDownloader
AppVersion={#Version}
AppPublisher=Ando RAZAFINANDRASANA
AppPublisherURL=https://github.com/Andoromain/videodownloader
DefaultDirName={localappdata}\Programs\VideoDownloader
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE
SetupIconFile=videodownloader.ico
UninstallDisplayIcon={app}\VideoDownloader.exe
; Même nom que MUTEX_NAME dans desktop/windows.py : l'installateur demande de
; fermer l'application avant de la remplacer.
AppMutex=VideoDownloaderOuvert
OutputDir=..\..\out
OutputBaseFilename=videodownloader-{#Version}-windows-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; Retire les fichiers de l'ancienne version qui n'existent plus.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\extension"

[Files]
Source: "..\..\dist\VideoDownloader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\VideoDownloader"; Filename: "{app}\VideoDownloader.exe"; AppUserModelID: "Andoromain.VideoDownloader"
Name: "{autodesktop}\VideoDownloader"; Filename: "{app}\VideoDownloader.exe"; AppUserModelID: "Andoromain.VideoDownloader"; Tasks: desktopicon

[Run]
Filename: "{app}\VideoDownloader.exe"; Description: "{cm:LaunchProgram,VideoDownloader}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\VideoDownloader.exe"; Flags: nowait; Check: IsUpdate

[UninstallRun]
Filename: "{app}\VideoDownloader.exe"; Parameters: "--unregister"; Flags: runhidden; RunOnceId: "Reglages"

[Code]
const
  WaitStepMs = 250;
  WaitLimitMs = 60000;

// Mise à jour lancée par l'application : voir desktop/self_update.py.
function IsUpdate: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/MISEAJOUR') = 0 then
      Result := True;
end;

// L'application se ferme en même temps que l'installateur s'ouvre.
function InitializeSetup: Boolean;
var
  Waited: Integer;
begin
  Waited := 0;
  while IsUpdate and CheckForMutexes('VideoDownloaderOuvert')
    and (Waited < WaitLimitMs) do
  begin
    Sleep(WaitStepMs);
    Waited := Waited + WaitStepMs;
  end;
  Result := True;
end;
