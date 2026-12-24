[CmdletBinding()]
param([string] $Editor = $env:UNITY_EDITOR)
$ErrorActionPreference = 'Stop'

$version = '6000.3.30f1'
if (-not $Editor) {
    $Editor = Join-Path $env:ProgramFiles "Unity\Hub\Editor\$version\Editor\Unity.exe"
}
if (-not (Test-Path -LiteralPath $Editor -PathType Leaf)) {
    throw "Unity $version not found. Provide the path to Unity.exe with -Editor."
}
$Editor = (Resolve-Path -LiteralPath $Editor).ProviderPath
$folder = Join-Path $PSScriptRoot 'Logs'
$null = New-Item -ItemType Directory -Path $folder -Force
$log = Join-Path $folder 'Build.log'
$arguments = @(
    '-batchmode', '-buildTarget', 'Win64',
    '-projectPath', ('"{0}"' -f $PSScriptRoot),
    '-executeMethod', 'BayLab.BuildPlayer.Windows',
    '-quit', '-logFile', ('"{0}"' -f $log)
)
$run = Start-Process -FilePath $Editor -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -Wait -PassThru
$player = Join-Path $PSScriptRoot 'Build\BayLab.exe'
if ($run.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $player -PathType Leaf) -or
    -not (Test-Path -LiteralPath $log -PathType Leaf) -or
    -not (Select-String -LiteralPath $log -SimpleMatch '[Bay] Player' -Quiet)) {
    if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 50 }
    throw "Unity build failed ($($run.ExitCode)). See $log"
}
Write-Output $player
