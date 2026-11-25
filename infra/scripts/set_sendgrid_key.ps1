# Stores the SendGrid API key that sends Lulia's password reset emails (Phase 67).
#
# In SendGrid: Settings > API Keys > Create API Key, Custom Access with only Mail Send
# at Full Access. When the key is shown (only once), click it to copy, then run:
#
#   .\infra\scripts\set_sendgrid_key.ps1
#
# It reads the key from the clipboard, checks it looks like a SendGrid key, stores it as
# /lulia/prod/SENDGRID_API_KEY, prints names only and clears the clipboard. Run Deploy
# afterwards so the API picks it up.
$ErrorActionPreference = 'Stop'
$env:AWS_PAGER = ''

$who = & aws sts get-caller-identity --profile lulia --query Arn --output text
if ($who -notlike '*:user/lulia-dev') { throw "Refusing: this is not Lulia's AWS login ($who)." }

$key = ((Get-Clipboard -Raw) ?? '').Trim()
if ($key -notmatch '^SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}$') {
    throw 'The clipboard does not hold a SendGrid API key (SG.xxx.yyy). Copy the key and run this again.'
}

$request = Join-Path ([System.IO.Path]::GetTempPath()) "lulia-sendgrid-$([guid]::NewGuid()).json"
try {
    @{ Name = '/lulia/prod/SENDGRID_API_KEY'; Value = $key; Type = 'SecureString'; Overwrite = $true } |
        ConvertTo-Json -Compress | Set-Content -Path $request -Encoding utf8NoBOM
    & aws ssm put-parameter --profile lulia --region us-east-1 --cli-input-json "file://$request" --output text --query Tier | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Parameter Store did not accept the key.' }
    Write-Host 'stored /lulia/prod/SENDGRID_API_KEY'
} finally {
    Remove-Item $request -ErrorAction SilentlyContinue
    Set-Clipboard -Value ' '
    Write-Host 'Clipboard cleared. Run Deploy so the API picks the key up.'
}
