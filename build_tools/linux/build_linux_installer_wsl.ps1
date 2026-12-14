[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$Distribution = 'Ubuntu',
    [switch]$PrepareOnly
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$arguments = @('--distribution', $Distribution, '--cd', $root, '--exec',
               'bash', 'build_tools/linux/build_linux_installer.sh')
if ($PrepareOnly) { $arguments += '--prepare-only' }
& wsl.exe @arguments
exit $LASTEXITCODE
