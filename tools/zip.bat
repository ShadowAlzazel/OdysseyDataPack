@echo off
rem Builds OdysseyDataPack.zip in the repo root and prints its SHA-1.
rem Double-click it, or run tools\zip.bat from anywhere.

setlocal enabledelayedexpansion
set "SYS=%SystemRoot%\System32"
set "ZIP=%~dp0..\OdysseyDataPack.zip"
cd /d "%~dp0..\OdysseyDataPack" || goto fail

rem Top-level names are listed one by one so pack.mcmeta sits at the zip root.
set "FILES="
for /f "delims=" %%F in ('dir /b') do if /i not "%%F"=="spyglass.json" set FILES=!FILES! "%%F"

if exist "%ZIP%" del "%ZIP%"
if exist "%ZIP%" goto fail
"%SYS%\tar.exe" -a -cf "%ZIP%" %FILES% || goto fail

for %%Z in ("%ZIP%") do echo Built %%~fZ
"%SYS%\certutil.exe" -hashfile "%ZIP%" SHA1 || goto fail
pause
exit /b 0

:fail
echo Failed. If a server or game has the old zip open, close it and try again.
pause
exit /b 1
