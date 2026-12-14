# Optional Azure deployment

Run these commands from the project root. The local pipeline and dashboard work without Azure. The project used private Azure Blob Storage for dated copies of the master and quality summary.


Use the intended trial subscription and a globally unique storage account name. Ensure Microsoft.Storage is registered before setup. The setup creates a new resource group, a Standard LRS storage account and private raw and curated containers. It assigns the signed-in user Storage Blob Data Contributor only on that account. Anonymous blobs and shared keys are disabled. Storage and requests can consume trial credit. The script stops if the group already exists.

```powershell
az login
az account list --output table
$subscription = Read-Host 'Trial subscription ID'
$storage = Read-Host 'New storage account name'
az account set --subscription $subscription
az provider register --namespace Microsoft.Storage --subscription $subscription --wait
.\azure\setup.ps1 -Subscription $subscription -Account $storage
```

Run setup only once. For the portable CLI, pass `-Cli "$HOME\AppData\Local\Programs\NeostatsAzureCLI\bin\az.cmd"` to each script and use that executable in place of az. After authorisation for private assessment data, run `azure/publish.ps1` with the same parameters to send only RENEWAL_MASTER.csv and DATA_QUALITY.csv to a timestamped curated folder. The original file and row-level issue log stay local. Confirm the intended account before any upload. Review the dedicated group in the portal after the assessment and remove it when no longer needed.

See [Microsoft's Blob Storage CLI guide](https://learn.microsoft.com/en-us/azure/storage/blobs/authorize-data-operations-cli) for Entra authentication. The Azure scripts use login-based access and contain no keys.

