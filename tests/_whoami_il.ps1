$ErrorActionPreference = "Continue"
$who = "$env:SystemRoot\System32\whoami.exe"
$out = & $who /groups | Select-String -Pattern "Mandatory|强制"
$out | ForEach-Object { Write-Host $_ }
