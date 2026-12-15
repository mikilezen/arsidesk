$ErrorActionPreference = 'Stop'

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$BundleDir = Join-Path $RepoRoot 'apps\desktop\resources\backend'
$PythonDir = Join-Path $BundleDir 'python'
$AgentOutDir = Join-Path $BundleDir 'agent\src'

$PythonVersion = '3.12.8'
$EmbedZipUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
$GetPipUrl = 'https://bootstrap.pypa.io/get-pip.py'

if (Test-Path $BundleDir) {
  Remove-Item -Recurse -Force $BundleDir
}

New-Item -ItemType Directory -Force -Path $PythonDir | Out-Null
New-Item -ItemType Directory -Force -Path $AgentOutDir | Out-Null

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
  '..\agent\src'
  'Lib\site-packages'
  'import site'
)
Set-Content -Path $PthFile -Value $PthContent -Encoding ASCII

Write-Host 'Bootstrapping pip into embeddable Python...'
Invoke-WebRequest -Uri $GetPipUrl -OutFile $GetPipPath
$PythonExe = Join-Path $PythonDir 'python.exe'
& $PythonExe $GetPipPath --no-warn-script-location
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Installing build tools and ArsiDesk agent/CUA dependencies...'
& $PythonExe -m pip install --no-cache-dir --no-warn-script-location setuptools wheel hatchling
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$AgentPkg = Join-Path $RepoRoot 'apps\agent'
$CuaPkg = Join-Path $RepoRoot 'packages\cua'
& $PythonExe -m pip install --no-cache-dir --no-build-isolation --no-warn-script-location $CuaPkg $AgentPkg groq openai google-genai uiautomation comtypes pyautogui python-dotenv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Copying agent source package...'
Copy-Item -Recurse -Force (Join-Path $RepoRoot 'apps\agent\src\*') $AgentOutDir

Write-Host "Verifying bundled import..."
& $PythonExe -c "import arsidesk.main, cua, groq, openai; from google import genai; print('Bundle OK')"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
