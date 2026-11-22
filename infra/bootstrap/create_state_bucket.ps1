# Creates the private bucket that holds Terraform's state. Uses Lulia's own AWS login.
$ErrorActionPreference = 'Stop'
$env:AWS_PAGER = ''
$bucket = 'lulia-terraform-state'
$common = @('--profile', 'lulia', '--region', 'us-east-1')

$who = & aws sts get-caller-identity @common --query Arn --output text
if ($who -notlike '*:user/lulia-dev') { throw "Refusing: this is not Lulia's AWS login ($who)." }

function Invoke-Step {
    $ErrorActionPreference = 'Continue'
    & aws @args @common *> $null
    return $LASTEXITCODE -eq 0
}

if (-not (Invoke-Step s3api head-bucket --bucket $bucket)) {
    if (-not (Invoke-Step s3api create-bucket --bucket $bucket)) { throw 'The bucket could not be created.' }
}
$encryptionFile = Join-Path ([System.IO.Path]::GetTempPath()) 'lulia-state-encryption.json'
[System.IO.File]::WriteAllText($encryptionFile, '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":true}]}')
$encryption = 'file://' + ($encryptionFile -replace '\\', '/')
$steps = @(
    @('s3api', 'put-public-access-block', '--bucket', $bucket, '--public-access-block-configuration', 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'),
    @('s3api', 'put-bucket-versioning', '--bucket', $bucket, '--versioning-configuration', 'Status=Enabled'),
    @('s3api', 'put-bucket-encryption', '--bucket', $bucket, '--server-side-encryption-configuration', $encryption),
    @('s3api', 'put-bucket-tagging', '--bucket', $bucket, '--tagging', 'TagSet=[{Key=Project,Value=Lulia},{Key=Environment,Value=prod}]')
)
foreach ($step in $steps) {
    if (-not (Invoke-Step @step)) { throw "This step failed: $($step[1])" }
}
Remove-Item $encryptionFile
Write-Output "$bucket is ready"
