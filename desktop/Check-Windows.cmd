@echo off
setlocal
cd /d "%~dp0" || exit /b 1
"Counter\engine\python.exe" -I -S -B -X utf8 "windows_check.py"
set "result=%errorlevel%"
echo Finished with exit code %result%.
pause
exit /b %result%
