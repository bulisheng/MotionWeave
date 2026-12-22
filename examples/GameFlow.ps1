param([string]$Root = (Join-Path $PSScriptRoot '..\out\game-example'))
$ErrorActionPreference='Stop'
$kit=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$exe=Join-Path $kit 'Windows\mw.exe'
function Invoke-WeaveGameTool {
    param([string]$Command,[hashtable]$Fields)
    $original=$OutputEncoding
    try {
        $OutputEncoding=[System.Text.UTF8Encoding]::new($false)
        $inputJson=$Fields | ConvertTo-Json -Compress -Depth 12
        if (Test-Path -LiteralPath $exe) {
            $raw=$inputJson | & $exe --root $Root call $Command --json -
        } else {
            $raw=$inputJson | python -B (Join-Path $kit 'mw.py') --root $Root call $Command --json -
        }
        if ($LASTEXITCODE -ne 0){throw "Failed $Command"}
        return $raw | ConvertFrom-Json
    } finally {$OutputEncoding=$original}
}
$actor=Invoke-WeaveGameTool 'mw_art_sample' @{preset='post'}
$world=Invoke-WeaveGameTool 'mw_art_sample' @{preset='windmill'}
$scene=Invoke-WeaveGameTool 'mw_level_create' @{actor=$actor.id;world=$world.id;size=127;lift=36;pace=0.42;follow=0.21}
$result=Invoke-WeaveGameTool 'mw_level_check' @{id=$scene.id;samples=9}
if(-not $result.ok){throw ($result.issues -join ', ')}
$frame=Invoke-WeaveGameTool 'mw_preview' @{id=$scene.id;position=$result.worstPhase}
$bundle=Invoke-WeaveGameTool 'mw_export' @{id=$scene.id;format='both'}
$output=Invoke-WeaveGameTool 'mw_export' @{id=$scene.id;format='project'}
[ordered]@{
    level=$scene.id
    cells=$result.steps
    minVisible=$result.minVisible
    preview=$frame.path
    gamePackage=$bundle.path
    source=$output.path
} | ConvertTo-Json
