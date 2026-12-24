# Optional art pass for the two bilingual direction boards. Windows / PowerShell 7.
param([string] $Stage = (Join-Path $PSScriptRoot '..\stage'))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$scene = Get-Content -Raw -Encoding utf8 (Join-Path $Stage 'scene.json') | ConvertFrom-Json
$boards = @($scene.meshes | Where-Object { $_.id -in @(247,248) })
if ($boards.Count -ne 2 -or $boards[0].map -ne $boards[1].map -or
    $boards[0].map -notmatch '^textures/Atlas_[a-f0-9]+\.png$') {
    throw 'Check board UVs and surface assignment'
}
$canvas = [System.Drawing.Bitmap]::new(1024,512)
$draw = [System.Drawing.Graphics]::FromImage($canvas)
$draw.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$draw.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$draw.Clear([System.Drawing.Color]::FromArgb(20,86,147))
$ink = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(243,247,245))
$edge = [System.Drawing.Pen]::new($ink,8)
$chinese = [System.Drawing.Font]::new('Microsoft YaHei',81,'Bold','Pixel')
$latin = [System.Drawing.Font]::new('Arial',33,'Bold','Pixel')
if ($chinese.Name -notmatch 'YaHei|雅黑') { throw 'Needs a CJK typeface installed on the authoring machine' }
try {
    $draw.DrawRectangle($edge,14,14,996,484)
    $draw.DrawLine([System.Drawing.Pen]::new($ink,2),48,256,972,256)
    function Write-DestinationRow([int] $Y, [string] $Title, [string] $English) {
        $draw.FillPolygon($ink,[System.Drawing.Point[]]@(
            [System.Drawing.Point]::new(107,$Y+66), [System.Drawing.Point]::new(168,$Y+134),
            [System.Drawing.Point]::new(123,$Y+119), [System.Drawing.Point]::new(123,$Y+202),
            [System.Drawing.Point]::new(91,$Y+202), [System.Drawing.Point]::new(91,$Y+119),
            [System.Drawing.Point]::new(46,$Y+134)))
        $draw.DrawString($Title,$chinese,$ink,208,($Y+44))
        $draw.DrawString($English,$latin,$ink,222,($Y+159))
    }
    Write-DestinationRow 0 '珠海大剧院' 'ZHUHAI GRAND THEATRE'
    Write-DestinationRow 233 '海韵城' 'HI CITY'
    $dest = Join-Path $Stage $boards[0].map
    $canvas.Save($dest,[System.Drawing.Imaging.ImageFormat]::Png)
    Write-Output $dest
} finally {
    foreach ($obj in @($latin,$chinese,$ink,$edge,$draw,$canvas)) { $obj.Dispose() }
}
