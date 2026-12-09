# One-time setup, run by Brian with an AWS login that can change the organization.
# It tells AWS not to keep, or learn from, what Lulia sends to Amazon Textract (the name
# reader, docs/NAME_READER.md) by putting an "AI services opt-out" policy on Lulia's account.
# It changes nothing else, stops nothing working, and is safe to run twice.
#
# An opt-out policy exists only in AWS Organizations. If Lulia's account is in no
# organization yet, this stops and says so; run it again with -CreateOrganization to make
# one (free, and it changes no resource):  .\ai_opt_out.ps1 -CreateOrganization
param([switch]$CreateOrganization)

$ErrorActionPreference = 'Stop'
$env:AWS_PAGER = ''

# Whatever stops this script is said in one plain line, not as a PowerShell error.
trap {
    $why = ("$_".Trim() -replace '\s+', ' ')
    Write-Host ''
    if ($why -match 'AccessDenied') {
        Write-Host 'Stopped: this AWS login is not allowed to change the organization. Use the login that owns the AWS account.'
        Write-Host "AWS said: $why"
    } else {
        Write-Host "Stopped: $why"
    }
    exit 1
}

$account = '135775632425'
$user = 'lulia-dev'
$type = 'AISERVICES_OPT_OUT_POLICY'
$name = 'lulia-ai-opt-out'
$service = 'textract'
$content = '{"services":{"textract":{"opt_out_policy":{"@@assign":"optOut"}}}}'

function Invoke-Aws {
    $ErrorActionPreference = 'Continue'
    $output = & aws @args 2>&1
    if ($LASTEXITCODE -ne 0) { throw (($output | ForEach-Object { "$_" }) -join "`n") }
    return $output
}

function Get-Root {
    return @((Invoke-Aws organizations list-roots --output json | ConvertFrom-Json).Roots)[0]
}

function Get-TypeStatus($Root) {
    return [string](@($Root.PolicyTypes | Where-Object { $_.Type -eq $type }) | Select-Object -First 1).Status
}

# Whether an effective policy opts a service out. AWS writes the value as plain text
# ("optOut"); a policy as it was typed holds it under "@@assign".
function Test-OptedOut($Policy) {
    foreach ($key in $service, 'default') {
        $entry = $Policy.services.$key
        if ($null -eq $entry) { continue }
        $value = $entry.opt_out_policy
        if ($value -isnot [string]) { $value = $value.'@@assign' }
        return $value -eq 'optOut'
    }
    return $false
}

$identity = Invoke-Aws sts get-caller-identity --output json | ConvertFrom-Json
if ($identity.Arn -like "*:user/$user") { throw 'lulia-dev cannot change the organization. Use your main AWS login.' }
Write-Host "Signed in as $($identity.Arn)"

$organization = $null
try {
    $organization = (Invoke-Aws organizations describe-organization --output json | ConvertFrom-Json).Organization
} catch {
    if ("$_" -notmatch 'AWSOrganizationsNotInUseException') { throw }
    if ($identity.Account -ne $account) {
        throw "This login is for account $($identity.Account), which is in no AWS organization and is not Lulia's account ($account)."
    }
    if (-not $CreateOrganization) {
        throw "Account $account is in no AWS organization yet, and an opt-out policy exists only in one. Run this again with -CreateOrganization (free; it changes no resource)."
    }
    $organization = (Invoke-Aws organizations create-organization --feature-set ALL --output json | ConvertFrom-Json).Organization
    Write-Host "created an organization for account $account"
}

if ($organization.MasterAccountId -ne $identity.Account) {
    throw "This login is for account $($identity.Account), but the organization is managed from account $($organization.MasterAccountId). Sign in to that account and run this again."
}
if ($organization.FeatureSet -ne 'ALL') {
    throw 'This organization has consolidated billing only. Turn on "all features" in AWS Organizations first: opt-out policies need it.'
}
try {
    Invoke-Aws organizations describe-account --account-id $account | Out-Null
} catch {
    if ("$_" -notmatch 'AccountNotFoundException') { throw }
    throw "Lulia's account ($account) is not in the organization this login manages. Nothing was changed."
}

$root = Get-Root
if (-not (Get-TypeStatus $root)) {
    Invoke-Aws organizations enable-policy-type --root-id $root.Id --policy-type $type | Out-Null
    Write-Host 'turned on AI services opt-out policies'
}
for ($try = 0; $try -lt 30 -and (Get-TypeStatus $root) -ne 'ENABLED'; $try++) {
    Start-Sleep -Seconds 2
    $root = Get-Root
}
if ((Get-TypeStatus $root) -ne 'ENABLED') {
    throw 'AWS is still turning opt-out policies on. Run this again in a minute.'
}

$file = Join-Path ([System.IO.Path]::GetTempPath()) 'lulia-ai-opt-out.json'
[System.IO.File]::WriteAllText($file, $content)
$document = 'file://' + ($file -replace '\\', '/')
try {
    $policies = @((Invoke-Aws organizations list-policies --filter $type --output json | ConvertFrom-Json).Policies)
    $policy = @($policies | Where-Object { $_.Name -eq $name }) | Select-Object -First 1
    if ($policy) {
        Invoke-Aws organizations update-policy --policy-id $policy.Id --content $document | Out-Null
        Write-Host "updated $name"
    } else {
        $made = Invoke-Aws organizations create-policy --name $name --type $type --description 'AWS keeps nothing sent to Textract' --content $document --tags 'Key=Project,Value=Lulia' --output json | ConvertFrom-Json
        $policy = $made.Policy.PolicySummary
        Write-Host "created $name"
    }
} finally {
    Remove-Item $file -ErrorAction SilentlyContinue
}

$onAccount = @((Invoke-Aws organizations list-policies-for-target --target-id $account --filter $type --output json | ConvertFrom-Json).Policies)
if (@($onAccount | Where-Object { $_.Id -eq $policy.Id }).Count -eq 0) {
    Invoke-Aws organizations attach-policy --policy-id $policy.Id --target-id $account | Out-Null
    Write-Host "attached $name to account $account"
} else {
    Write-Host "$name is already on account $account"
}

$optedOut = $false
for ($try = 0; $try -lt 15 -and -not $optedOut; $try++) {
    if ($try) { Start-Sleep -Seconds 2 }
    try {
        $effective = (Invoke-Aws organizations describe-effective-policy --policy-type $type --target-id $account --output json | ConvertFrom-Json).EffectivePolicy
        $optedOut = Test-OptedOut ($effective.PolicyContent | ConvertFrom-Json)
    } catch {
        if ("$_" -notmatch 'EffectivePolicyNotFoundException') { throw }
    }
}
if (-not $optedOut) {
    throw "The policy is on account $account, but AWS does not report Textract as opted out yet. Run this again in a minute."
}

Write-Host "Done. AWS keeps nothing account $account sends to Textract, and does not learn from it."
