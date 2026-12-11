@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Run Setup_Windows.bat first.
 pause
 exit /b 1
)
.venv\Scripts\python.exe -m pip install --upgrade pyinstaller pyinstaller-hooks-contrib || goto fail
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name UniversalConverter --collect-all pint --collect-all pillow_heif --collect-all trimesh --collect-all pypdf --collect-all pymupdf --collect-all tkinterdnd2 --add-data "blender_bridge.py;." universal_converter.py || goto fail
if exist bin xcopy bin dist\UniversalConverter\bin\ /E /I /Y
if exist plugins xcopy plugins dist\UniversalConverter\plugins\ /E /I /Y
copy /Y README.md dist\UniversalConverter\README.md >nul
 echo Built dist\UniversalConverter\UniversalConverter.exe
 echo Keep the whole dist folder. External engines still need installation or bin copies.
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
