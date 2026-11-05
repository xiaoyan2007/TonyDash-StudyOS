$ErrorActionPreference = "Continue"
$root = "D:\Deskface"
$ws = Get-ChildItem $root -Directory | Where-Object { $_.Name -like "*" + [char]0x8F6F + [char]0x4EF6 + "*" } | Select-Object -First 1
Write-Host ("workspace: " + $ws.FullName)
$dist = Join-Path $ws.FullName "dist"
$exeDir = Get-ChildItem $dist -Directory | Select-Object -First 1
$exe = Join-Path $exeDir.FullName ("TonyDash" + [char]0x5B66 + [char]0x4E60 + [char]0x7EC8 + [char]0x7AEF + "-Beta1.5.exe")
Write-Host ("exe: " + $exe + " exists=" + (Test-Path $exe))
$appdata = Join-Path $ws.FullName "tests\_release_appdata"
if (Test-Path $appdata) { Remove-Item -Recurse -Force $appdata }
New-Item -ItemType Directory -Path $appdata -Force | Out-Null
$env:APPDATA = $appdata
$outFile = Join-Path $ws.FullName "tests\_ocr_selftest_out.txt"
$p = Start-Process -FilePath $exe -ArgumentList "--ocr-selftest" -Wait -PassThru -NoNewWindow -RedirectStandardOutput $outFile
Write-Host ("EXIT=" + $p.ExitCode)
Get-Content $outFile -Encoding UTF8 | Select-Object -Last 3
