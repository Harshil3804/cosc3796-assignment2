@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean Mario.spec
if errorlevel 1 exit /b 1
echo Built "%~dp0dist\MarioOneClick\MarioOneClick.exe"
