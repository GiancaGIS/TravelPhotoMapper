@echo off
setlocal EnableExtensions DisableDelayedExpansion
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -I -B "%~dp0build_tools\third_party\build_dependency_sources.py" %*
) else (
    py -3 -I -B "%~dp0build_tools\third_party\build_dependency_sources.py" %*
)
exit /b %errorlevel%
