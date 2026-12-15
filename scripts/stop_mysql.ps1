# Stop the local MySQL server cleanly. Asks for the root password
# (stored in %USERPROFILE%\mysql\ROOT_PASSWORD.txt).
& "$env:USERPROFILE\mysql\bin\mysqladmin.exe" -u root -p shutdown
