# Construit l'application Windows et son installateur dans out\.
# Usage : powershell scripts\windows\build.ps1 -Version 1.6
param([Parameter(Mandatory)][string]$Version)
$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot\..\.."

function Test-Success($Step) {
  if ($LASTEXITCODE -ne 0) { throw "$Step a échoué ($LASTEXITCODE)" }
}

pyinstaller --noconfirm --windowed --name VideoDownloader `
  --icon "$PWD\scripts\windows\videodownloader.ico" `
  --paths backend --paths desktop --hidden-import PyQt5.QtSvg `
  --add-data "$PWD\frontend;frontend" --add-data "$PWD\desktop\icons;icons" `
  --specpath build scripts\windows\launcher.py
Test-Success 'PyInstaller'

$app = 'dist\VideoDownloader'
Copy-Item -Recurse extension "$app\extension"
Copy-Item LICENSE "$app\LICENSE.txt"

# aria2, avec sa licence, tel que Chocolatey l'a installé et contrôlé.
$aria2 = Get-ChildItem "$env:ChocolateyInstall\lib\aria2" -Recurse -Filter aria2c.exe |
  Select-Object -First 1
if (-not $aria2) { throw 'aria2c.exe introuvable : choco install aria2' }
Copy-Item $aria2.FullName "$app\aria2c.exe"
New-Item -ItemType Directory -Force "$app\licences-aria2" | Out-Null
$licences = Get-ChildItem $aria2.DirectoryName -File |
  Where-Object { $_.Name -match '^(COPYING|LICENSE|AUTHORS|README)' }
if (-not ($licences.Name -match '^COPYING')) { throw "Licence d'aria2 introuvable" }
$licences | Copy-Item -Destination "$app\licences-aria2"

& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /Qp "/DVersion=$Version" `
  scripts\windows\videodownloader.iss
Test-Success 'Inno Setup'
