# Reset PostgreSQL postgres user password to "postgres"
# RUN AS ADMINISTRATOR: Right-click PowerShell -> Run as administrator, then:
#   cd "c:\Users\kalin\CursorAI-Projects\Preferred_Stock_Trader_WEBAPP\.worktrees\track1-security-baseline"
#   .\scripts\reset_postgres_password.ps1

$pgHba = "C:\Program Files\PostgreSQL\16\data\pg_hba.conf"
$psql = "C:\Program Files\PostgreSQL\16\bin\psql.exe"

if (-not (Test-Path $pgHba)) {
    Write-Error "pg_hba.conf not found at $pgHba"
    exit 1
}
if (-not (Test-Path $psql)) {
    Write-Error "psql not found at $psql"
    exit 1
}

Write-Host "Step 1: Backing up pg_hba.conf..."
Copy-Item $pgHba "$pgHba.bak" -Force

Write-Host "Step 2: Switching to trust auth (temporary)..."
(Get-Content $pgHba) -replace 'scram-sha-256', 'trust' | Set-Content $pgHba

Write-Host "Step 3: Restarting PostgreSQL service..."
Restart-Service postgresql-x64-16 -Force
Start-Sleep -Seconds 3

Write-Host "Step 4: Setting postgres password to 'postgres'..."
& $psql -U postgres -d postgres -c "ALTER USER postgres PASSWORD 'postgres';"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to set password. Restoring pg_hba.conf..."
    Copy-Item "$pgHba.bak" $pgHba -Force
    Restart-Service postgresql-x64-16 -Force
    exit 1
}

Write-Host "Step 5: Restoring scram-sha-256 auth..."
Copy-Item "$pgHba.bak" $pgHba -Force

Write-Host "Step 6: Restarting PostgreSQL service..."
Restart-Service postgresql-x64-16 -Force

Write-Host ""
Write-Host "Done! PostgreSQL password is now 'postgres'."
Write-Host "Update your .env: DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db"
