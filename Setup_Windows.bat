@echo off
setlocal
cd /d "%~dp0"
py -m venv .venv || goto fail
.venv\Scripts\python.exe -m pip install --upgrade pip || goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
where winget >nul 2>nul || goto manual
for %%P in (Gyan.FFmpeg ImageMagick.Q16-HDRI TheDocumentFoundation.LibreOffice JohnMacFarlane.Pandoc PhilHarvey.ExifTool BlenderFoundation.Blender UB-Mannheim.TesseractOCR) do (
 winget install --id %%P --exact --accept-package-agreements --accept-source-agreements
 if errorlevel 1 echo Check installation for %%P in Engine status after restarting.
)
:manual
echo Setup finished. Close this window and launch Start_Converter.bat. Restart Windows if PATH updates are missing.
echo For RAR and 7z support, follow Native libarchive setup in README.md.
echo Other optional engines can be installed manually if winget failed.
pause
exit /b 0
:fail
echo Python setup failed. Install 64-bit Python 3.11 or newer and retry.
pause
exit /b 1
