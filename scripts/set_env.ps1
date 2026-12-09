# Run with a leading dot so the settings stay in your terminal:
#   . .\scripts\set_env.ps1
# Holds no secrets: the key is typed in, never saved in this file.

$env:LLM_PROVIDER = "gemini"
$env:LLM_MODEL = "gemini-3.5-flash-lite"
$env:LLM_REASONING_EFFORT = "low"
$env:JUDGE_MODEL = "gemma-4-31b-it"
$env:LLM_MIN_INTERVAL = "6"
$env:HF_HUB_OFFLINE = "1"

# A real key is about 40 to 55 characters. A shorter one is a failed paste, so ask again.
if ("$env:GEMINI_API_KEY".Length -lt 30) {
    $secure = Read-Host "Gemini key (paste it, then press Enter)" -AsSecureString
    $env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $secure).Password
}

$length = "$env:GEMINI_API_KEY".Length
if ($length -lt 30) {
    Write-Host "Key length is $length, too short: the paste failed. Run this script again (try right-click to paste)." -ForegroundColor Red
} else {
    Write-Host "Ready: provider=$env:LLM_PROVIDER model=$env:LLM_MODEL judge=$env:JUDGE_MODEL key length=$length"
}
