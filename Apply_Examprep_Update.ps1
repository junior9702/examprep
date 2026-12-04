$ErrorActionPreference = "Stop"
$Project = "C:\Users\felotech\AndroidStudioProjects\ExamprepKenya"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Backup = Join-Path $Project "backups\before_consolidated_update_$Stamp"
if (-not (Test-Path $Project)) { throw "Project folder not found: $Project" }
New-Item -ItemType Directory -Force $Backup | Out-Null
$Targets = @(
    @{ S="app"; D="app"; Dir=$true }, @{ S="backend\app"; D="backend\app"; Dir=$true },
    @{ S="gradle"; D="gradle"; Dir=$true }, @{ S="build.gradle.kts"; D="build.gradle.kts"; Dir=$false },
    @{ S="settings.gradle.kts"; D="settings.gradle.kts"; Dir=$false }, @{ S="gradle.properties"; D="gradle.properties"; Dir=$false },
    @{ S="gradlew"; D="gradlew"; Dir=$false }, @{ S="gradlew.bat"; D="gradlew.bat"; Dir=$false },
    @{ S="README.md"; D="README.md"; Dir=$false }, @{ S="backend\create_admin.py"; D="backend\create_admin.py"; Dir=$false },
    @{ S="backend\requirements.txt"; D="backend\requirements.txt"; Dir=$false },
    @{ S="backend\test_management_batch.py"; D="backend\test_management_batch.py"; Dir=$false },
    @{ S="backend\test_payhero_batch.py"; D="backend\test_payhero_batch.py"; Dir=$false },
    @{ S="backend\.env.example"; D="backend\.env.example"; Dir=$false }, @{ S="backend\README.md"; D="backend\README.md"; Dir=$false }
)
foreach ($Item in $Targets) {
    $From = Join-Path $Source $Item.S; $To = Join-Path $Project $Item.D
    if (-not (Test-Path $From)) { throw "Package is missing: $From" }
    if (Test-Path $To) {
        $BackupTarget = Join-Path $Backup $Item.D
        New-Item -ItemType Directory -Force (Split-Path -Parent $BackupTarget) | Out-Null
        Copy-Item $To $BackupTarget -Recurse -Force
        if ($Item.Dir) { Remove-Item $To -Recurse -Force }
    }
    New-Item -ItemType Directory -Force (Split-Path -Parent $To) | Out-Null
    Copy-Item $From $To -Recurse -Force
}
Write-Host "Updated source files copied successfully." -ForegroundColor Green
Write-Host "Backup: $Backup" -ForegroundColor Cyan
Write-Host "backend\.env and database files were not overwritten." -ForegroundColor Yellow
