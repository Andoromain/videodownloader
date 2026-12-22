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

[UninstallRun]
Filename: "{app}\VideoDownloader.exe"; Parameters: "--unregister"; Flags: runhidden; RunOnceId: "Reglages"
