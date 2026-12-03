# Install the Windows desktop application dependencies.
# Run: powershell -ExecutionPolicy Bypass -File setup.ps1

Set-Location -LiteralPath $PSScriptRoot

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Piezoelectric Monitor - Windows Setup" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# Check Python
Write-Host "`n[1/3] Checking Python installation..." -ForegroundColor Yellow
$pythonPath = python --version 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host $pythonPath
} else {
    Write-Host "Python not found. Please install Python 3." -ForegroundColor Red
    exit 1
}

# Create venv
Write-Host "`n[2/3] Creating Python virtual environment..." -ForegroundColor Yellow
if (Test-Path ".venv") {
    Write-Host "Virtual environment already exists"
} else {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "Virtual environment created"
}

# Install dependencies
Write-Host "`n[3/3] Installing Python packages..." -ForegroundColor Yellow

& ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host "Setup complete!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "Open run_voltmeter.bat to start the GUI."
Write-Host ""
