# Run the backend (:8000) and the review console (:5173) together on Windows. Ctrl-C stops both.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:PYTHONUTF8 = "1"
$uvicorn = ".venv\Scripts\uvicorn.exe"
if (-not (Test-Path $uvicorn)) { throw "No .venv found. Run the setup steps in README.md first." }
$api = Start-Process -FilePath $uvicorn -ArgumentList "app.main:app", "--app-dir", "backend", "--port", "8000" `
    -NoNewWindow -PassThru
try {
    npm --prefix ui run dev
} finally {
    Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
}
