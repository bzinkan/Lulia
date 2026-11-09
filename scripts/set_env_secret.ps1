<#
.SYNOPSIS
  Set a secret (default: ANTHROPIC_API_KEY) in .env and .env.development without
  echoing it, then recreate the api container so it picks the value up.

.USAGE
  pwsh -NoProfile -File scripts/set_env_secret.ps1                  # ANTHROPIC_API_KEY
  pwsh -NoProfile -File scripts/set_env_secret.ps1 GOOGLE_GEMINI_API_KEY
  pwsh -NoProfile -File scripts/set_env_secret.ps1 -NoRestart       # just write the files

  Paste the value at the prompt; input is hidden and never printed. Each env
  file keeps its own line endings. The value is not logged anywhere.
#>
param(
    [string]$Name = "ANTHROPIC_API_KEY",
    [switch]$NoRestart
)

$ErrorActionPreference = "Stop"
if ($Name -notmatch '^[A-Z][A-Z0-9_]*$') { throw "Variable name must look like AN_ENV_VAR: $Name" }

$secure = Read-Host "Paste the value for $Name (input hidden)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
$plain = $plain.Trim()
if (-not $plain) { throw "Empty value, nothing written." }

$root = Split-Path $PSScriptRoot -Parent
$written = @()
foreach ($file in @(".env", ".env.development")) {
    $path = Join-Path $root $file
    if (-not (Test-Path $path)) { continue }
    $raw = [IO.File]::ReadAllText($path)
    $nl = if ($raw.Contains("`r`n")) { "`r`n" } else { "`n" }
    $rx = [regex]::new("(?m)^$Name=[^\r\n]*")
    $replacement = ("$Name=$plain").Replace('$', '$$')   # literal $ in a regex replacement
    if ($rx.IsMatch($raw)) {
        $raw = $rx.Replace($raw, $replacement, 1)
    } else {
        if ($raw.Length -gt 0 -and -not $raw.EndsWith($nl)) { $raw += $nl }
        $raw += "$Name=$plain$nl"
    }
    [IO.File]::WriteAllText($path, $raw, [Text.UTF8Encoding]::new($false))
    $written += $file
}
$plain = $null
if ($written.Count -eq 0) { throw "Neither .env nor .env.development exists in $root" }
Write-Host ("Wrote {0} to: {1}" -f $Name, ($written -join ", "))

if (-not $NoRestart) {
    Push-Location $root
    try {
        docker compose up -d --force-recreate api | Out-Null
        $inContainer = docker compose exec -T api sh -c "printf %s `"`$$Name`" | wc -c"
        Write-Host ("api container recreated; {0} inside it is {1} characters long" -f $Name, $inContainer.Trim())
    } finally { Pop-Location }
}
