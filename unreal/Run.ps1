# PowerShell 7, Windows. Point -Engine at the UE installation, not an editor executable.
[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [ValidateSet('Build','Bake','Preview','Capture')] [string] $Action = 'Preview',
    [string] $Engine = $env:UE_ROOT,
    [string] $Stage = (Join-Path $PSScriptRoot '..\stage'),
    [string] $Shot = 'bay',
    [int] $First = 0,
    [int] $End = -1,
    [ValidateRange(1,240)] [int] $Warmup = 48,
    [ValidateSet('All','Textures','Materials','Geometry','Ocean')] [string] $Part = 'All',
    [string] $OutputDir = '',
    [ValidateRange(1,12)] [int] $Workers = 2,
    [ValidateSet(720,1080)] [int] $Height = 720,
    [ValidatePattern('^[a-z0-9_-]+$')] [string] $Preset,
    [switch] $SharedHost
)

$ErrorActionPreference = 'Stop'
if (!$Engine) { $Engine = Join-Path $env:ProgramFiles 'Epic Games\UE_5.9' }
if (Test-Path (Join-Path $Engine 'Engine')) { $Engine = Join-Path $Engine 'Engine' }
$Engine = (Resolve-Path -LiteralPath $Engine).ProviderPath
$project = Join-Path $PSScriptRoot 'PearlLab.uproject'
$bin = Join-Path $Engine 'Binaries\Win64\UnrealEditor-Cmd.exe'
if (!(Test-Path $bin -PathType Leaf)) { throw "Check -Engine or UE_ROOT. Could not find $bin" }
$env:UE_DISABLE_ANALYTICS = '1'
if ($Action -eq 'Build') {
    $build = Join-Path $Engine 'Build\BatchFiles\Build.bat'
    & $build PearlLabEditor Win64 Development "-Project=$project" -WaitMutex "-MaxParallelActions=$Workers" -NoHotReloadFromIDE -NoLiveCoding -NoEngineChanges -NoUBA
    if ($LASTEXITCODE) { throw "Compilation failed ($LASTEXITCODE)" }
    return
}
if (!(Test-Path "$PSScriptRoot\Binaries\Win64\UnrealEditor-PearlLab.dll")) {
    throw 'Run ./Run.ps1 Build first'
}
$Stage = (Resolve-Path -LiteralPath $Stage).ProviderPath
$tracks = Get-Content (Join-Path $Stage 'shots.json') -Encoding utf8 -Raw | ConvertFrom-Json
$all = @($tracks.shots | Where-Object { $_.id -ceq $Shot })
if ($Shot -cnotmatch '^[a-z0-9_-]+$' -or $all.Count -ne 1) { throw "Unknown shot $Shot" }
if ($End -eq -1) { $End = $all[0].frames.Count }
if ($First -lt 0 -or $End -le $First -or $End -gt $all[0].frames.Count) { throw 'Invalid [first, end) range' }
$common = @($project, '-NoSplash','-NoSound','-NoScreenMessages','-NoSteam','-NoLiveCoding',
    '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False',
    '-NoSourceControl','-NoP4','-NoAnalytics','-NoLoadingScreen','-NoMovie','-nopause',
    '-stdout','-UTF8Output','-FullStdOutLogOutput','-corelimit=6', "-PearlStage=$Stage")
if ($SharedHost) { $common += '-Multiprocess' }
$logs = (New-Item -Type Directory -Path (Join-Path $PSScriptRoot 'Saved\Pearl') -Force).FullName
if ($Action -eq 'Bake') {
    $log = Join-Path $logs "Bake-$Part.log"
    # The Water plugin skips generating its water-info mesh without a rendering RHI.
    if ($Part -in @('Ocean','All')) {
        $common += @('-AllowCommandletRendering','-RenderOffscreen','-dx12','-SM6')
    } else { $common += '-nullrhi' }
    & $bin @common -unattended -NoCrashDialog -run=PearlBake -NoAssetRegistryCache "-Part=$Part" "-abslog=$log"
    if ($LASTEXITCODE -or !(Select-String -LiteralPath $log -SimpleMatch "PEARL_BAKED $Part" -Quiet)) {
        throw "Baking failed. Check $log"
    }
    return
}
if ($Preset) { $common += "-PearlPreset=$Preset" }
$Width = [int]($Height * 16 / 9)
$common += @('-game',"-ResX=$Width","-ResY=$Height",'-windowed','-ForceRes','-dx12','-SM6',"-PearlShot=$Shot")
if ($Action -eq 'Preview') {
    & $bin @common
    if ($LASTEXITCODE) { throw "Preview failed ($LASTEXITCODE)" }
    return
}
if (!$OutputDir) { $OutputDir = Join-Path $PSScriptRoot "Saved\Captures\$Shot" }
$folder = (New-Item -ItemType Directory -Force -Path $OutputDir).FullName
$log = Join-Path $logs "Capture-$Shot-$First-$End.log"
& $bin @common -unattended -NoCrashDialog -NoVSync -RenderOffscreen "-PearlFirst=$First" "-PearlEnd=$End" "-PearlWarmup=$Warmup" "-PearlOut=$folder" "-abslog=$log"
if ($LASTEXITCODE -or !(Test-Path -LiteralPath $log -PathType Leaf) -or
    !(Select-String -LiteralPath $log -SimpleMatch 'PEARL_OCEAN /Water/Materials/WaterSurface/Water_Material_Ocean.Water_Material_Ocean GerstnerWaterWaves' -Quiet) -or
    !(Select-String -LiteralPath $log -SimpleMatch "PEARL_DONE $Shot" -Quiet) -or
    (Select-String -LiteralPath $log -Pattern 'Failed to compile Material|LogShaderCompilers: Warning: Failed to compile|LogTemp: Error:|Fatal error:|Critical error|: error: ' -Quiet)) {
    throw "Capture failed, or an engine material was substituted. Check $log"
}
$trace = @(Select-String -LiteralPath $log -SimpleMatch 'PEARL_FRAME ')
if ($trace.Count -ne ($End-$First)) { throw "Frame count mismatch. Check $log" }
for ($f=$First; $f -lt $End; $f++) {
    $path = Join-Path $folder ('{0:D5}.png' -f $f)
    if (!(Test-Path $path -PathType Leaf)) { throw "Missing frame $path" }
    if ($trace[$f-$First].Line -notmatch "PEARL_FRAME $f locationErrorCm=(\d+\.\d+) HFOV=(\d+\.\d+) waterTime=([-0-9.]+)") {
        throw "Missing camera telemetry at $f. Check $log"
    }
    if ([Math]::Abs([double]$Matches[3] - [double]$all[0].frames[$f].time) -gt 0.001) {
        throw "Water clock mismatch at $f. Check $log"
    }
    $angle = $all[0].frames[$f].vfov * [Math]::PI / 360.0
    $expected = [Math]::Atan([Math]::Tan($angle) * 16.0 / 9.0) * 360.0 / [Math]::PI
    if ($trace[$f-$First].Line -notlike "*size=${Width}x$Height*" -or [double]$Matches[1] -gt 0.01 -or [Math]::Abs([double]$Matches[2] - $expected) -gt 0.001) {
        throw "Camera mismatch at $f. Check $log"
    }
}
Write-Output "Captured $($End-$First) frames in $folder"
