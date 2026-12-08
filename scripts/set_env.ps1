# Run with a leading dot so the settings stay in your terminal:
#   . .\scripts\set_env.ps1
# Holds no secrets: the key is typed in, never saved in this file.

$env:LLM_PROVIDER = "gemini"
$env:LLM_MODEL = "gemini-3.5-flash-lite"
$env:LLM_REASONING_EFFORT = "low"
$env:JUDGE_MODEL = "gemini-3.8-flash"
$env:LLM_MIN_INTERVAL = "6"
$env:HF_HUB_OFFLINE = "1"

if (-not $env:GEMINI_API_KEY) {
    $secure = Read-Host "Gemini key" -AsSecureString
    $env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $secure).Password
}

if ($env:GEMINI_API_KEY.Length -eq 0) {
    Write-Host "Key is empty, nothing stored. Run this script again." -ForegroundColor Red
} else {
    Write-Host "Ready: provider=$env:LLM_PROVIDER model=$env:LLM_MODEL judge=$env:JUDGE_MODEL key length=$($env:GEMINI_API_KEY.Length)"
}
