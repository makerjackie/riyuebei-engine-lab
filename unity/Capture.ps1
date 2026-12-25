[CmdletBinding()]
param(
    [string] $Shot = 'bay',
    [int] $First = 0,
    [int] $End = -1,
    [ValidateRange(1,3)][int] $Scale = 2,
    [ValidateRange(-8,8)][double] $ExposureEV = 0,
    [string] $Stage = (Join-Path $PSScriptRoot '..\stage'),
    [string] $OutputDir,
    [ValidateSet('720','1080')][int] $Height = 720
)
$ErrorActionPreference = 'Stop'

$player = Join-Path $PSScriptRoot 'Build\BayLab.exe'
if (-not (Test-Path -LiteralPath $player -PathType Leaf)) { throw 'Run Build.ps1 first.' }
$Stage = (Resolve-Path -LiteralPath $Stage).ProviderPath
$catalog = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $Stage 'shots.json') | ConvertFrom-Json
$take = @($catalog.shots | Where-Object { $_.id -ceq $Shot })
if ($take.Count -ne 1 -or [string]::IsNullOrWhiteSpace($Shot) -or
    $Shot.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or $Shot.EndsWith('.') -or $Shot.EndsWith(' ')) {
    throw "Invalid shot $Shot"
}
$count = $take[0].frames.Count
if ($End -eq -1) { $End = $count }
if ($First -lt 0 -or $End -le $First -or $End -gt $count) { throw "Expected 0 <= First < End <= $count" }
if (-not $OutputDir) {
    $folder = if ($Height -eq 720) { 'Captures' } else { 'Captures-1080' }
    $OutputDir = Join-Path $PSScriptRoot "$folder\$Shot"
}
$directory = New-Item -ItemType Directory -Path $OutputDir -Force
$log = Join-Path $directory.FullName "Unity-$First-$End.log"
$arguments = @(
    '-batchmode', '-force-d3d11', '-job-worker-count', '2', '-stage', ('"{0}"' -f $Stage),
    '-shot', ('"{0}"' -f $Shot), '-first', $First, '-end', $End, '-scale', $Scale, '-height', $Height,
    '-ev', $ExposureEV.ToString([Globalization.CultureInfo]::InvariantCulture),
    '-out', ('"{0}"' -f $directory.FullName), '-logFile', ('"{0}"' -f $log)
)
$run = Start-Process -FilePath $player -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -Wait -PassThru
if ($run.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $log -PathType Leaf) -or
    -not (Select-String -LiteralPath $log -SimpleMatch '[Bay] Complete' -Quiet)) {
    if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 50 }
    throw "Unity capture failed ($($run.ExitCode)). See $log"
}
for ($i = $First; $i -lt $End; $i++) {
    $file = Join-Path $directory.FullName ('{0:D5}.png' -f $i)
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing frame $file" }
    # An older player silently ignores -height. Verify the actual PNG IHDR.
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($file))
    try {
        $reader.BaseStream.Position = 16
        $w = [Net.IPAddress]::NetworkToHostOrder($reader.ReadInt32())
        $h = [Net.IPAddress]::NetworkToHostOrder($reader.ReadInt32())
        if ($w -ne ($Height * 16 / 9) -or $h -ne $Height) {
            throw "Unexpected ${w}x${h} frame at $file. Rebuild with Build.ps1."
        }
    } finally { $reader.Dispose() }
}
Write-Output $directory.FullName
