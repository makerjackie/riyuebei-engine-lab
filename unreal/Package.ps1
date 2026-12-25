#requires -Version 7.0
# Build a local Win64 player sample. Run after Build and Bake, never in
# parallel with another process using this PearlLab project.
[CmdletBinding()]
param(
    [string] $Engine = $env:UE_ROOT,
    [string] $Stage = (Join-Path $PSScriptRoot '..\stage'),
    [string] $OutputDir = (Join-Path $PSScriptRoot ('..\artifacts\ue-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [ValidateRange(1,2)] [int] $Workers = 1,
    [switch] $SkipSmoke
)

$ErrorActionPreference = 'Stop'
if (!$IsWindows) { throw 'This sample targets Windows x64.' }
if (!$Engine) { $Engine = Join-Path $env:ProgramFiles 'Epic Games\UE_5.9' }
if (Test-Path -LiteralPath "$Engine\Engine") { $Engine = Join-Path $Engine 'Engine' }
$Engine = (Resolve-Path -LiteralPath $Engine).ProviderPath
$Stage = (Resolve-Path -LiteralPath $Stage).ProviderPath
$project = Join-Path $PSScriptRoot 'PearlLab.uproject'
$build = Join-Path $Engine 'Build\BatchFiles\Build.bat'
$uat = Join-Path $Engine 'Build\BatchFiles\RunUAT.bat'
$generated = Join-Path $PSScriptRoot 'Content\Generated'
foreach ($file in @($project, $build, $uat, "$Stage\scene.json", "$Stage\shots.json",
        "$PSScriptRoot\Binaries\Win64\UnrealEditor-PearlLab.dll",
        "$generated\SM_Block000.uasset", "$generated\Harbour.umap", "$generated\T_ember.uasset")) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing $file. Check the engine, Stage, Build and Bake." }
}
if (Test-Path -LiteralPath $OutputDir) { throw 'Choose a new output directory for each player measurement.' }
$out = (New-Item -ItemType Directory -Path $OutputDir).FullName
$archive = Join-Path $out 'archive'
$report = [ordered]@{ target = 'PearlLab Win64 Shipping'; workers = $Workers; started = (Get-Date).ToString('o') }
function Save-PearlReport {
    $report | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath "$out\measurement.json" -Encoding utf8
}
function Invoke-PearlStep([string]$Name, [string]$Tool, [string[]]$Arguments) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $log = Join-Path $out "$Name.log"
    Write-Host "Starting $Name, log $log"
    & $Tool @Arguments *> $log
    $exit = $LASTEXITCODE
    $report[$Name] = @{ seconds = [Math]::Round($timer.Elapsed.TotalSeconds, 3); exitCode = $exit }
    Save-PearlReport
    if ($exit) {
        Get-Content -LiteralPath $log -Tail 24
        throw "$Name failed ($exit). See $log"
    }
}

$env:UE_DISABLE_ANALYTICS = '1'
# Separate the game build from the cook so UAT cannot start another,
# unconstrained compile. The installed editor and matched DLLs are reused.
Invoke-PearlStep 'build' $build @('PearlLab', 'Win64', 'Shipping', "-Project=$project",
    '-WaitMutex', "-MaxParallelActions=$Workers", '-NoUBA', '-NoXGE', '-NoLiveCoding',
    '-NoEngineChanges', '-NoHotReloadFromIDE')
$cookOptions = "-corelimit=$Workers -CookProcessCount=1 -Multiprocess -NullRHI -NoSplash -NoSound -NoCrashDialog"
Invoke-PearlStep 'cookStageArchive' $uat @('BuildCookRun', "-project=$project",
    '-platform=Win64', '-clientconfig=Shipping', '-target=PearlLab', '-map=/Game/Generated/Harbour',
    '-skipbuild', '-skipbuildeditor', '-nocompileeditor', '-nocompileuat', '-unattended',
    '-nop4', '-utf8output', '-nodebuginfo', '-cook', "-AdditionalCookerOptions=$cookOptions",
    '-stage', '-pak', '-iostore', '-compressed', '-archive', "-archivedirectory=$archive")

$launchers = @(Get-ChildItem -LiteralPath $archive -Recurse -File -Filter 'PearlLab.exe' |
    Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName 'PearlLab\Content\Paks') })
if ($launchers.Count -ne 1) { throw "Expected one packaged launcher in $archive" }
$exe = $launchers[0]
$player = $exe.DirectoryName
# StageData resolves ProjectDir/../stage relative to the packaged game.
# Source geometry and textures are already inside the cooked containers.
$layout = (New-Item -ItemType Directory -Path "$player\stage").FullName
foreach ($name in 'scene.json', 'shots.json') {
    Copy-Item -LiteralPath "$Stage\$name" -Destination $layout
}
foreach ($name in 'LICENSE', 'docs\credits.md') {
    $source = Join-Path $PSScriptRoot "..\$name"
    if (Test-Path -LiteralPath $source -PathType Leaf) { Copy-Item -LiteralPath $source -Destination $player }
    else { Write-Warning "Source notice missing: $name. Use this package for local testing only." }
}
$files = @(Get-ChildItem -LiteralPath $player -Recurse -File)
if ($files.Extension -contains '.pdb') { throw "Debug data in $player. Exclude it before measuring." }
$report['playerFiles'] = $files.Count
$report['playerBytes'] = ($files | Measure-Object -Property Length -Sum).Sum
$zip = Join-Path $out 'PearlLab-Win64-Shipping.zip'
$timer = [Diagnostics.Stopwatch]::StartNew()
[IO.Compression.ZipFile]::CreateFromDirectory($player, $zip, [IO.Compression.CompressionLevel]::Optimal, $false)
$report['zipSeconds'] = [Math]::Round($timer.Elapsed.TotalSeconds, 3)
$report['zipBytes'] = (Get-Item -LiteralPath $zip).Length
$report['sha256'] = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
$report['smoke'] = if ($SkipSmoke) { 'unverified' } else { 'pending' }
Save-PearlReport

# Only test the exact files that went into the ZIP. No explicit Stage override
# or editor dependency may mask a missing resource in the packaged player.
if (!$SkipSmoke) {
    $proof = (New-Item -ItemType Directory -Path "$out\smoke").FullName
    $timer.Restart()
    $flags = @('-unattended','-NoCrashDialog','-NoSplash','-NoSound','-NoSteam','-NoAnalytics',
        '-NoLoadingScreen','-NoMovie','-NoVSync','-RenderOffscreen','-Multiprocess',"-corelimit=$Workers",
        '-windowed','-ForceRes','-ResX=1280','-ResY=720','-dx12','-SM6',
        '-PearlShot=bay','-PearlFirst=150','-PearlEnd=151','-PearlWarmup=48',('-PearlOut="' + $proof + '"'))
    $proc = Start-Process -FilePath $exe.FullName -WorkingDirectory $player -ArgumentList $flags -WindowStyle Hidden -PassThru -Wait
    $report['smokeSeconds'] = [Math]::Round($timer.Elapsed.TotalSeconds, 3)
    $report['smoke'] = 'failed'
    Save-PearlReport
    $frame = Join-Path $proof '00150.png'
    if ($proc.ExitCode -or !(Test-Path -LiteralPath $frame -PathType Leaf)) { throw "Player smoke failed. Check $proof" }
    Add-Type -AssemblyName System.Drawing
    $bitmap = [Drawing.Bitmap]::new($frame)
    try {
        if ($bitmap.Width -ne 1280 -or $bitmap.Height -ne 720) { throw "Wrong image dimensions. Check $frame" }
    } finally { $bitmap.Dispose() }
    $report['smoke'] = 'bay 150, decoded 1280x720'
}
$report['finished'] = (Get-Date).ToString('o')
Save-PearlReport
Get-Content -LiteralPath "$out\measurement.json"
