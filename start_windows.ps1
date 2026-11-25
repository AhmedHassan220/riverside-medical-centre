# Local demonstration launcher — fictional data only.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.10+ and the Windows py launcher are required.' }
}
& $python -m pip install --timeout 120 --retries 8 -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $python manage.py init
if ($LASTEXITCODE -ne 0) { throw 'Local admin initialization failed.' }
& $python manage.py seed
if ($LASTEXITCODE -ne 0) { throw 'Demo-data setup failed.' }
& $python manage.py check
if ($LASTEXITCODE -ne 0) { throw 'Database integrity check failed.' }
Write-Host 'Open http://127.0.0.1:8000/login . Press Ctrl+C to stop.'
& $python -m uvicorn riverside.web:app --host 127.0.0.1 --port 8000
