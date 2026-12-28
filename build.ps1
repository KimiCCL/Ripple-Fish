$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
Set-Location $PSScriptRoot
$stage = Join-Path $PWD 'package'
[void][IO.Directory]::CreateDirectory($stage)
$pythonZip = Join-Path $PWD 'python.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile $pythonZip
if ((Get-FileHash -LiteralPath $pythonZip -Algorithm SHA256).Hash -ne '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3') {throw 'Python archive checksum mismatch'}
Expand-Archive -LiteralPath $pythonZip -DestinationPath "$stage\runtime" -Force
Copy-Item -LiteralPath 'voice.py' -Destination $stage
Push-Location $stage
try {
    & .\runtime\python.exe -I -B -u -X utf8 ..\setup.py
    if ($LASTEXITCODE -ne 0) {throw 'Failed to install models or dependencies'}
    & .\runtime\python.exe -I -B -u -X utf8 voice.py check
    if ($LASTEXITCODE -ne 0) {throw 'Engine self-test failed'}
} finally {Pop-Location}
$downloads = Join-Path $PWD 'downloads'
if (Test-Path -LiteralPath $downloads) { Remove-Item -LiteralPath $downloads -Recurse -Force }
Move-Item -LiteralPath "$stage\downloads" -Destination $downloads
$offline = Join-Path $PWD 'offline.zip'
if (Test-Path -LiteralPath $offline) { Remove-Item -LiteralPath $offline -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($stage,$offline,[IO.Compression.CompressionLevel]::Optimal,$false)
[void][IO.Directory]::CreateDirectory((Join-Path $PWD 'dist'))
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /optimize+ /codepage:65001 /target:winexe /platform:x64 /main:Portable /reference:System.Web.Extensions.dll /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll /resource:offline.zip,OfflineBundle /out:dist\Ripple-Fish.exe RippleFish.cs Portable.cs
if($LASTEXITCODE -ne 0){throw 'Windows build failed'}
$exe=Join-Path $PWD 'dist\Ripple-Fish.exe'
$checkHome=Join-Path $PWD 'check-home'
if(Test-Path -LiteralPath $checkHome){Remove-Item -LiteralPath $checkHome -Recurse -Force}
$startInfo=New-Object System.Diagnostics.ProcessStartInfo
$startInfo.FileName=$exe
$startInfo.Arguments='--check'
$startInfo.UseShellExecute=$false
$oldHome=$env:RIPPLEFISH_HOME
$env:RIPPLEFISH_HOME=$checkHome
try {$check=[System.Diagnostics.Process]::Start($startInfo)}
finally {
    if($null -eq $oldHome){Remove-Item Env:\RIPPLEFISH_HOME -ErrorAction SilentlyContinue}
    else {$env:RIPPLEFISH_HOME=$oldHome}
}
if(-not $check.WaitForExit(180000)){
    $check.Kill()
    throw 'Packaged app check timed out'
}
Get-ChildItem -Path "$checkHome\app-*\check.txt","$checkHome\RippleFishCheck.txt" -ErrorAction SilentlyContinue | ForEach-Object {Get-Content $_.FullName -Encoding UTF8}
if ($check.ExitCode -ne 0){throw "Packaged app returned $($check.ExitCode)"}
if(Test-Path -LiteralPath $checkHome){Remove-Item -LiteralPath $checkHome -Recurse -Force}
$sha=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
Write-Host "EXE SHA256 $sha"
"$sha  Ripple-Fish.exe" | Set-Content -LiteralPath '.\dist\SHA256.txt' -Encoding Ascii
Copy-Item -LiteralPath 'README.md' -Destination '.\dist\README.txt'
# Compress-Archive needs exclusive access even when another process only reads the EXE.
& "$stage\runtime\python.exe" -I -B -X utf8 -m zipfile -c '.\dist\Ripple-Fish-Windows-x64.zip' '.\dist\Ripple-Fish.exe' '.\dist\SHA256.txt' '.\dist\README.txt'
if ($LASTEXITCODE -ne 0) {throw 'Windows ZIP packaging failed'}
Write-Host 'Built dist\Ripple-Fish-Windows-x64.zip'
$zhash=(Get-FileHash -LiteralPath '.\dist\Ripple-Fish-Windows-x64.zip' -Algorithm SHA256).Hash
"$zhash  Ripple-Fish-Windows-x64.zip" | Set-Content -LiteralPath '.\dist\Ripple-Fish-Windows-x64.zip.sha256' -Encoding Ascii
