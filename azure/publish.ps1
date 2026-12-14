# Publish only the two reporting files. Never upload a directory recursively.
param(
    [Parameter(Mandatory)] [string]$Subscription,
    [Parameter(Mandatory)] [ValidatePattern('^[a-z0-9]{3,24}$')] [string]$Account,
    [string]$Cli = 'az'
)
$ErrorActionPreference = 'Stop'
$folder = Join-Path $PSScriptRoot '..\output'
$storage = & $Cli storage account show --name $Account --subscription $Subscription --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $storage.allowBlobPublicAccess -ne $false -or $storage.allowSharedKeyAccess -ne $false) {
    throw 'Could not confirm anonymous access and shared keys are disabled.'
}
$headers = Get-Content -LiteralPath (Join-Path $folder 'RENEWAL_MASTER.csv') -TotalCount 1
if ($headers -match 'CLIENT_NAME|CLIENT_EMAIL|CLIENT_PHONE|COMMENTS') {
    throw 'Unexpected personal contact or comment fields in reporting file.'
}
$run = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
foreach ($name in 'DATA_QUALITY.csv', 'RENEWAL_MASTER.csv') {
    $file = Join-Path $folder $name
    if (-not (Test-Path -LiteralPath $file)) { throw "Missing $file" }
    & $Cli storage blob upload --subscription $Subscription --account-name $Account `
        --auth-mode login --container-name curated --name "$run/$name" --file $file `
        --overwrite false --only-show-errors --output none
    if ($LASTEXITCODE -ne 0) { throw "Upload failed for $name" }
    $copy = New-TemporaryFile
    try {
        & $Cli storage blob download --subscription $Subscription --account-name $Account `
            --auth-mode login --container-name curated --name "$run/$name" --file $copy.FullName `
            --overwrite true --only-show-errors --output none
        if ($LASTEXITCODE -ne 0 -or (Get-FileHash $file).Hash -ne (Get-FileHash $copy.FullName).Hash) {
            throw "Verification failed for $name"
        }
        Write-Output "Verified SHA-256 for curated/$run/$name"
    } finally {
        Remove-Item -LiteralPath $copy.FullName
    }
}
