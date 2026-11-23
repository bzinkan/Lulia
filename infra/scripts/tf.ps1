# Runs Terraform with Lulia's AWS login:  .\infra\scripts\tf.ps1 plan -out plan.tfplan
#
# Terraform's AWS library breaks on the quotes in the credential_process line of
# ~/.aws/config. For this one run it gets the same command without quotes, from a
# temporary config that holds no secret. The machine's own AWS config is not changed.
$ErrorActionPreference = 'Stop'
$env:AWS_PAGER = ''

$process = Join-Path $HOME '.aws\lulia-credential-process.ps1'
if (-not (Test-Path $process)) { throw "Lulia's credential script is missing: $process" }
if ($process -match '\s') { throw 'The credential script path has a space, which Terraform cannot run.' }

$who = & aws sts get-caller-identity --profile lulia --query Arn --output text
if ($who -notlike '*:user/lulia-dev') { throw "Refusing: this is not Lulia's AWS login ($who)." }

# Put the shell's AWS settings back afterwards, because this script shares its process.
$saved = @{}
foreach ($name in 'AWS_CONFIG_FILE', 'AWS_PROFILE', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN') {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name)
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}

$config = Join-Path ([System.IO.Path]::GetTempPath()) "lulia-tf-$([guid]::NewGuid()).config"
$lines = @(
    '[profile lulia]',
    'region = us-east-1',
    "credential_process = powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $process"
)
[System.IO.File]::WriteAllLines($config, $lines)
$env:AWS_CONFIG_FILE = $config

$directory = $env:LULIA_TF_DIR
if (-not $directory) {
    $directory = Join-Path (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)) 'terraform'
}

try {
    & terraform "-chdir=$directory" @args
    $code = $LASTEXITCODE
} finally {
    Remove-Item $config -ErrorAction SilentlyContinue
    foreach ($name in $saved.Keys) {
        if ($null -eq $saved[$name]) {
            Remove-Item "Env:$name" -ErrorAction SilentlyContinue
        } else {
            Set-Item "Env:$name" $saved[$name]
        }
    }
}
exit $code
