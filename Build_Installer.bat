@echo off
setlocal
cd /d "%~dp0"
if not exist dist\UniversalConverter\UniversalConverter.exe (
 echo Run Build_Windows.bat first.
 pause
 exit /b 1
)
set "ISCC="
for /f "delims=" %%P in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%P"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
 echo Install Inno Setup 6 from https://jrsoftware.org/isinfo.php or winget install JRSoftware.InnoSetup
 pause
 exit /b 1
)
"%ISCC%" Installer.iss || goto fail
echo Built installer_output\UniversalConverter-3.0.0-Setup.exe
pause
exit /b 0
:fail
echo Installer build failed.
pause
exit /b 1
