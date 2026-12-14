@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0build_tools\linux\build_linux_installer.bat" %*
exit /b %errorlevel%
