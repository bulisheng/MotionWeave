param(
    [string]$Root,
    [switch]$UseOpenStudio
)
$ErrorActionPreference = 'Stop'
$tool = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\Windows\mw.exe')).Path
if (-not $Root) {
    $Root = Join-Path (Split-Path -Parent $tool) 'Workspace'
}
function Invoke-MotionWeaveExample {
    param([string]$ToolName, [hashtable]$Fields)
    $oldEncoding = $OutputEncoding
    try {
        $OutputEncoding = [Text.UTF8Encoding]::new($false)
        $payload = $Fields | ConvertTo-Json -Compress -Depth 24
        $raw = $payload | & $tool --root $Root call $ToolName --json -
        if ($LASTEXITCODE -ne 0) { throw "MotionWeave failed in $ToolName" }
        return $raw | ConvertFrom-Json
    }
    finally { $OutputEncoding = $oldEncoding }
}
$role = Invoke-MotionWeaveExample 'mw_art_sample' @{preset='muhe'}
$probe = Invoke-MotionWeaveExample 'mw_contact' @{id=$role.id;clip='alive';joint='wrenchArm';relative='lamp'}
$board = Invoke-MotionWeaveExample 'mw_kickoff' @{title='Lampwright';subject='A mechanic repairing a lantern.';product='web';medium='cel'}
$guide = Invoke-MotionWeaveExample 'mw_brief' @{preset='grove';changes=@{title='Lampwright';colors=@('#F3EBD8','#153F41','#B33C26','#D39A3C')}}
$board = Invoke-MotionWeaveExample 'mw_apply_brief' @{id=$board.id;base=1;direction=$guide.id}
$copy = Invoke-MotionWeaveExample 'mw_actor_pose' @{actor=$role.id;clip='alive';position=0.45;id=$board.id;base=$board.revision}
$copy = Invoke-MotionWeaveExample 'mw_board_patch' @{
    id=$copy.id
    base=$copy.revision
    changes=@{brand='Lampwright';overline='Workshop / 07';title1='Light the';title2='way home'
              description='A river lamp is back in service.';button='View artwork';action='subject'}
}
$option = Invoke-MotionWeaveExample 'mw_variant' @{id=$copy.id;composition='cover'}
$poll = Invoke-MotionWeaveExample 'mw_blind_pair' @{id=$copy.id;other=$option.id;task='Which layout makes the repair easier to see?'}
$proof = Invoke-MotionWeaveExample 'mw_review' @{id=$copy.id}
$packet = Invoke-MotionWeaveExample 'mw_clean_export' @{id=$copy.id}
$town = Invoke-MotionWeaveExample 'mw_art_sample' @{preset='town'}
$path = Invoke-MotionWeaveExample 'mw_map_check' @{id=$town.id}
$focus = 'not requested'
if ($UseOpenStudio) {
    $command = Invoke-MotionWeaveExample 'mw_focus' @{id=$copy.id;action='role';role='review';view='web'}
    for ($i=0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 400
        $focus = (Invoke-MotionWeaveExample 'mw_receipt' @{uid=$command.uid}).status
        if ($focus -ne 'queued') { break }
    }
}
[ordered]@{
    contactMaximum = $probe.maxOffset
    character = $role.id
    board = $copy.id
    map = $town.id
    route = $path.ok
    review = $proof.status
    browserReceipt = $focus
    offlinePoll = $poll.path
    delivery = $packet.path
} | ConvertTo-Json
