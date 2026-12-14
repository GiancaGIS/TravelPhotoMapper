@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0build_tools\windows\build_windows_installer.bat" %*
exit /b %errorlevel%
