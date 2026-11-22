# One-time setup, run by Brian with an AWS login that can change permissions.
# It adds Lulia-only policies to the lulia-dev user and makes sure GitHub can sign in
# to this account. It changes nothing else, and is safe to run twice.
#
# After the first Terraform apply, run it once more with the file CDN's id so later
# changes can reach that one distribution:  .\grant_access.ps1 -CdnId E123EXAMPLE
param([string]$CdnId = '')

$ErrorActionPreference = 'Stop'
$env:AWS_PAGER = ''

$account = '135775632425'
$user = 'lulia-dev'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$github = 'token.actions.githubusercontent.com'

function Invoke-Aws {
    $ErrorActionPreference = 'Continue'
    $output = & aws @args 2>&1
    if ($LASTEXITCODE -ne 0) { throw ($output | Out-String) }
    return $output
}

function Test-Aws {
    $ErrorActionPreference = 'Continue'
    & aws @args *> $null
    return $LASTEXITCODE -eq 0
}

function Set-ManagedPolicy([string]$Name) {
    $arn = "arn:aws:iam::${account}:policy/$Name"
    $document = 'file://' + ((Join-Path $here "$Name.json") -replace '\\', '/')
    if (-not (Test-Aws iam get-policy --policy-arn $arn)) {
        Invoke-Aws iam create-policy --policy-name $Name --policy-document $document --tags 'Key=Project,Value=Lulia' | Out-Null
        Write-Host "created $Name"
        return
    }
    $versions = Invoke-Aws iam list-policy-versions --policy-arn $arn --output json | ConvertFrom-Json
    $old = @($versions.Versions | Where-Object { -not $_.IsDefaultVersion } | Sort-Object CreateDate)
    if ($versions.Versions.Count -ge 5) {
        Invoke-Aws iam delete-policy-version --policy-arn $arn --version-id $old[0].VersionId | Out-Null
    }
    Invoke-Aws iam create-policy-version --policy-arn $arn --policy-document $document --set-as-default | Out-Null
    Write-Host "updated $Name"
}

$identity = Invoke-Aws sts get-caller-identity --output json | ConvertFrom-Json
if ($identity.Account -ne $account) { throw "This login is for account $($identity.Account), not Lulia's." }
if ($identity.Arn -like "*:user/$user") { throw 'lulia-dev cannot grant itself access. Use your main AWS login.' }
Write-Host "Signed in as $($identity.Arn)"

Set-ManagedPolicy 'lulia-permissions-boundary'
foreach ($name in 'lulia-terraform-platform', 'lulia-terraform-services') {
    Set-ManagedPolicy $name
    Invoke-Aws iam attach-user-policy --user-name $user --policy-arn "arn:aws:iam::${account}:policy/$name" | Out-Null
}

$providers = Invoke-Aws iam list-open-id-connect-providers --output json | ConvertFrom-Json
if (@($providers.OpenIDConnectProviderList | Where-Object { $_.Arn -like "*/$github" }).Count -gt 0) {
    Write-Host 'GitHub sign-in already exists'
} else {
    Invoke-Aws iam create-open-id-connect-provider --url "https://$github" --client-id-list sts.amazonaws.com --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1 | Out-Null
    Write-Host 'created GitHub sign-in'
}

if ($CdnId) {
    if ($CdnId -notmatch '^E[A-Z0-9]{6,20}$') { throw 'That does not look like a CloudFront distribution id.' }
    $policy = @{
        Version   = '2012-10-17'
        Statement = @(@{
            Sid      = 'ChangeLuliaFilesCdn'
            Effect   = 'Allow'
            Action   = @('cloudfront:UpdateDistribution', 'cloudfront:UntagResource')
            Resource = "arn:aws:cloudfront::${account}:distribution/$CdnId"
        })
    } | ConvertTo-Json -Depth 5 -Compress
    $file = Join-Path ([System.IO.Path]::GetTempPath()) 'lulia-cdn-policy.json'
    [System.IO.File]::WriteAllText($file, $policy)
    Invoke-Aws iam put-user-policy --user-name $user --policy-name lulia-files-cdn --policy-document ('file://' + ($file -replace '\\', '/')) | Out-Null
    Remove-Item $file
    Write-Host "lulia-dev can now change distribution $CdnId, and no other"
}

Write-Host 'Done. Lulia can now build its own AWS resources, and only its own.'
