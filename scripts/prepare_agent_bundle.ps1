$ErrorActionPreference = 'Stop'

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$BundleDir = Join-Path $RepoRoot 'apps\desktop\resources\backend'
$PythonDir = Join-Path $BundleDir 'python'
$AgentOutDir = Join-Path $BundleDir 'agent\src'
$CuaOutDir = Join-Path $BundleDir 'cua\src'

$PythonVersion = '3.12.8'
$EmbedZipUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
$GetPipUrl = 'https://bootstrap.pypa.io/get-pip.py'

if (Test-Path $BundleDir) {
  Remove-Item -Recurse -Force $BundleDir
}

New-Item -ItemType Directory -Force -Path $PythonDir | Out-Null
New-Item -ItemType Directory -Force -Path $AgentOutDir | Out-Null
New-Item -ItemType Directory -Force -Path $CuaOutDir | Out-Null

$TempDir = Join-Path $env:TEMP 'arsidesk-bundle-tmp'
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null
$ZipPath = Join-Path $TempDir "python-$PythonVersion-embed-amd64.zip"
$GetPipPath = Join-Path $TempDir 'get-pip.py'

Write-Host "Downloading Python $PythonVersion embeddable runtime..."
Invoke-WebRequest -Uri $EmbedZipUrl -OutFile $ZipPath
Expand-Archive -Path $ZipPath -DestinationPath $PythonDir -Force

# Enable site-packages and local agent/cua sources in python312._pth
$PthFile = Join-Path $PythonDir 'python312._pth'
$PthContent = @(
  'python312.zip'
  '.'
  'Lib\site-packages'
  '..\agent\src'
  '..\cua\src'
  'import site'
)
Set-Content -Path $PthFile -Value $PthContent -Encoding ASCII

Write-Host 'Bootstrapping pip into embeddable Python...'
Invoke-WebRequest -Uri $GetPipUrl -OutFile $GetPipPath
$PythonExe = Join-Path $PythonDir 'python.exe'
& $PythonExe $GetPipPath --no-warn-script-location
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Installing ArsiDesk agent and CUA dependencies...'
$AgentPkg = Join-Path $RepoRoot 'apps\agent'
$CuaPkg = Join-Path $RepoRoot 'packages\cua'
& $PythonExe -m pip install --no-cache-dir --no-warn-script-location $CuaPkg $AgentPkg
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Copying agent and CUA source packages...'
Copy-Item -Recurse -Force (Join-Path $RepoRoot 'apps\agent\src\*') $AgentOutDir
Copy-Item -Recurse -Force (Join-Path $RepoRoot 'packages\cua\src\*') $CuaOutDir

Write-Host "Verifying bundled import..."
& $PythonExe -c "import arsidesk.main, arsidesk_cua; print('Bundle OK')"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
