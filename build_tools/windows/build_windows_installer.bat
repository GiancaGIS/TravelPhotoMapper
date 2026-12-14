@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0..\.." || exit /b 1

set "SKIP_DEPENDENCIES=0"
set "SKIP_INSTALLER=0"

:parse_arguments
if "%~1"=="" goto arguments_done
if /I "%~1"=="-SkipDependencies" goto skip_dependencies
if /I "%~1"=="--skip-dependencies" goto skip_dependencies
if /I "%~1"=="-SkipInstaller" goto skip_installer
if /I "%~1"=="--skip-installer" goto skip_installer
echo Argomento non riconosciuto: %~1
echo Uso: build_windows.bat [-SkipDependencies] [-SkipInstaller]
exit /b 2

:skip_dependencies
set "SKIP_DEPENDENCIES=1"
shift
goto parse_arguments

:skip_installer
set "SKIP_INSTALLER=1"
shift
goto parse_arguments

:arguments_done
set "PYTHON=%CD%\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo Ambiente Python non trovato. Eseguire prima run_windows.bat.
    exit /b 1
)

set "OPTIONS="
if "%SKIP_INSTALLER%"=="1" set "OPTIONS=--skip-installer"
if "%SKIP_DEPENDENCIES%"=="1" set "OPTIONS=%OPTIONS% --offline"
"%PYTHON%" -I -B build_tools\windows\build_windows.py %OPTIONS%
exit /b %errorlevel%
