$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

# Load optional local .env file without overriding existing environment variables
$DotEnvPath = Join-Path $RepoRoot ".env"
if (Test-Path $DotEnvPath) {
    Get-Content $DotEnvPath | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $idx = $line.IndexOf("=")
            $key = $line.Substring(0, $idx).Trim()
            $val = $line.Substring($idx + 1).Trim().Trim('"').Trim("'")
            if ($key -and -not (Get-Item -Path "Env:$key" -ErrorAction SilentlyContinue)) {
                Set-Item -Path "Env:$key" -Value $val
            }
        }
    }
}

# Ensure local server & Ollama calls never route through system HTTP proxy
$env:NO_PROXY = "127.0.0.1,localhost"
$env:no_proxy = "127.0.0.1,localhost"
$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""
$env:http_proxy = ""
$env:https_proxy = ""

if ($env:PAWLENS_TMP_DIR -and -not (Test-Path $env:PAWLENS_TMP_DIR)) {
    New-Item -ItemType Directory -Force -Path $env:PAWLENS_TMP_DIR | Out-Null
}

# Resolve Python interpreter: PAWLENS_PYTHON -> .venv -> python on PATH
$PythonBin = $null
if ($env:PAWLENS_PYTHON -and (Test-Path $env:PAWLENS_PYTHON)) {
    $PythonBin = $env:PAWLENS_PYTHON
} elseif (Test-Path (Join-Path $RepoRoot ".venv\Scripts\python.exe")) {
    $PythonBin = Join-Path $RepoRoot ".venv\Scripts\python.exe"
} else {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $PythonBin = $cmd.Source }
}

if (-not $PythonBin) {
    throw "Python interpreter not found. Create a virtualenv (.venv) or set PAWLENS_PYTHON in .env."
}

Set-Location $RepoRoot
& $PythonBin -m pytest -q @args
exit $LASTEXITCODE
