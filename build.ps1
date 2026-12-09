$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$version = '16.0.0'
$archive = "ripgrep-$version-x86_64-pc-windows-msvc.zip"
$expected = 'f418ae83e63046a94a7b5f3a44bf3a169f66e689164856ecee02547131c73931'
$vendor = Join-Path $PSScriptRoot '.vendor'
New-Item -ItemType Directory -Force $vendor | Out-Null
$zip = Join-Path $vendor $archive
if (!(Test-Path $zip) -or (Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) {
    Invoke-WebRequest "https://github.com/BurntSushi/ripgrep/releases/download/$version/$archive" -OutFile $zip
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) { throw 'ripgrep SHA256 mismatch' }
Expand-Archive -Path $zip -DestinationPath $vendor -Force
$rgDir = Join-Path $vendor "ripgrep-$version-x86_64-pc-windows-msvc"
$rg = Join-Path $rgDir 'rg.exe'
& $rg --version
if ($LASTEXITCODE -ne 0) { throw 'ripgrep failed' }
python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'pip failed' }
python -m PyInstaller --noconfirm --clean --onefile --windowed --name FindTXT --add-binary "$($rg):." --add-data "$($rgDir)\COPYING:licenses/ripgrep" --add-data "$($rgDir)\LICENSE-MIT:licenses/ripgrep" --add-data "$($rgDir)\UNLICENSE:licenses/ripgrep" dataset_search.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
$exe = Join-Path $PSScriptRoot 'dist\FindTXT.exe'
$p = Start-Process -FilePath $exe -ArgumentList '--self-test' -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Packaged search self-test failed: $($p.ExitCode)" }
Get-FileHash $exe -Algorithm SHA256
Write-Host "Built: $exe"
