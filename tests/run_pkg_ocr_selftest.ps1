"""用 PowerShell 无 MSYS 干扰地跑打包版 --ocr-selftest。"""
Write-Host "=== PKG OCR SELFTEST (fresh APPDATA) ==="
$env:APPDATA = "D:\Deskface\软件开发\tests\_release_appdata"
if (Test-Path $env:APPDATA) { Remove-Item -Recurse -Force $env:APPDATA }
New-Item -ItemType Directory -Path $env:APPDATA -Force | Out-Null
$p = Start-Process -FilePath "D:\Deskface\软件开发\dist\TonyDash学习终端-Beta1.5\TonyDash学习终端-Beta1.5.exe" `
    -ArgumentList "--ocr-selftest" -Wait -PassThru -NoNewWindow `
    -RedirectStandardOutput "D:\Deskface\软件开发\tests\_ocr_selftest_out.txt"
Write-Host ("EXIT=" + $p.ExitCode)
Get-Content "D:\Deskface\软件开发\tests\_ocr_selftest_out.txt" -Encoding UTF8 | Select-Object -Last 3
