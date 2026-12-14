# Build the ursoDATA desktop app for Windows: dist\app\ursoDATA\ursoDATA.exe and an installer (Inno Setup) or a zip.
#
#   conda activate ursodata
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
#
# Optional code signing: set $env:URSO_SIGN_PFX (path to .pfx) and $env:URSO_SIGN_PASS before running (needs signtool from the Windows SDK).
# Installer: install Inno Setup 6 (https://jrsoftware.org/isinfo.php); without it you get a .zip instead.
$ErrorActionPreference = "Stop"
$Root = Resolve-Path "$PSScriptRoot\..\.."
Set-Location $Root
$Ver = (Select-String -Path pyproject.toml -Pattern '^version\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "==> Installing build tools" -ForegroundColor Cyan
python -m pip install -q --upgrade "pyinstaller>=6" "PySide6>=6.6" scanpy leidenalg igraph
python -m pip install -q -e .
Write-Host "==> Building ursoDATA.exe (PyInstaller)" -ForegroundColor Cyan
Remove-Item -Recurse -Force build\app, dist\app -ErrorAction SilentlyContinue
python packaging\pyinstaller_build.py
$Exe = "dist\app\ursoDATA\ursoDATA.exe"
if ($env:URSO_SIGN_PFX) {
  Write-Host "==> Signing" -ForegroundColor Cyan
  signtool sign /f $env:URSO_SIGN_PFX /p $env:URSO_SIGN_PASS /fd sha256 /tr http://timestamp.digicert.com /td sha256 $Exe
}
$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
  Write-Host "==> Making installer (Inno Setup)" -ForegroundColor Cyan
  & $Iscc "/DAppVersion=$Ver" "/DSrcDir=$Root\dist\app\ursoDATA" "/O$Root\dist" packaging\windows\ursodata.iss
  $Out = "dist\ursoDATA-Setup-$Ver.exe"
  if ($env:URSO_SIGN_PFX) { signtool sign /f $env:URSO_SIGN_PFX /p $env:URSO_SIGN_PASS /fd sha256 /tr http://timestamp.digicert.com /td sha256 $Out }
} else {
  Write-Host "Inno Setup not found: making a zip instead" -ForegroundColor Yellow
  $Out = "dist\ursoDATA-$Ver-windows.zip"
  Compress-Archive -Path dist\app\ursoDATA\* -DestinationPath $Out -Force
}
Write-Host "==> Done: $Out" -ForegroundColor Green
