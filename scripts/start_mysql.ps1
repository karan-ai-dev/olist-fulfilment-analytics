# Start the local MySQL server (no admin rights needed).
# Run after a restart:  powershell -ExecutionPolicy Bypass -File scripts\start_mysql.ps1
$mysqld = "$env:USERPROFILE\mysql\bin\mysqld.exe"
$ini    = "$env:USERPROFILE\mysql\my.ini"
if (Get-NetTCPConnection -LocalPort 3306 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "MySQL is already running on port 3306."
    exit 0
}
Start-Process -FilePath $mysqld -ArgumentList "--defaults-file=`"$ini`"" -WindowStyle Hidden
for ($i = 0; $i -lt 40; $i++) {
    if (Get-NetTCPConnection -LocalPort 3306 -State Listen -ErrorAction SilentlyContinue) {
        Write-Host "MySQL started on 127.0.0.1:3306."
        exit 0
    }
    Start-Sleep -Milliseconds 500
}
Write-Host "MySQL did not start. See $env:USERPROFILE\mysql-data\mysqld.err"
exit 1
