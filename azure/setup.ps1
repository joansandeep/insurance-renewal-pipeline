# Run once after az login. Use a new account name and a dedicated resource group.
param(
    [Parameter(Mandatory)] [string]$Subscription,
    [Parameter(Mandatory)] [ValidatePattern('^[a-z0-9]{3,24}$')] [string]$Account,
    [string]$Group = 'rg-renewal-assessment',
    [string]$Location = 'centralindia',
    [string]$Cli = 'az'
)
$ErrorActionPreference = 'Stop'

function Invoke-TrialAzure {
    & $Cli @args --subscription $Subscription --only-show-errors --output tsv
    if ($LASTEXITCODE -ne 0) { throw "Azure command failed: $($args[0]) $($args[1])" }
}

if ((Invoke-TrialAzure group exists --name $Group) -ne 'false') {
    throw 'Use a new resource group to keep the project isolated.'
}
if ((Invoke-TrialAzure storage account check-name --name $Account --query nameAvailable) -ne 'true') {
    throw 'Choose an available storage account name.'
}
# The directory command uses the active tenant, so check the selected subscription first.
if ((& $Cli account show --query id -o tsv) -ne $Subscription) {
    throw 'Select the intended subscription with az account set before setup.'
}
$userId = & $Cli ad signed-in-user show --query id -o tsv
if ($LASTEXITCODE -ne 0 -or -not $userId) { throw 'Sign in with your own Azure account.' }

Invoke-TrialAzure group create --name $Group --location $Location --query name
$scope = Invoke-TrialAzure storage account create --name $Account --resource-group $Group `
    --location $Location --kind StorageV2 --sku Standard_LRS --https-only true `
    --min-tls-version TLS1_2 --allow-blob-public-access false --allow-shared-key-access false --query id
if (-not $scope) { throw 'No storage account ID returned.' }

Invoke-TrialAzure role assignment create --assignee-object-id $userId --assignee-principal-type User `
    --role 'Storage Blob Data Contributor' --scope $scope --query roleDefinitionId
foreach ($container in 'raw', 'curated') {
    Invoke-TrialAzure storage container-rm create --storage-account $Account --resource-group $Group `
        --name $container --public-access off --query name
}
