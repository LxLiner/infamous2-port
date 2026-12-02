# One input-latency probe run (input064 session helper; work/maps/input-latency.md section 5), under the game lock:
#   powershell -File tools\ilp_run.ps1 -Tag ilp-base [-Extra "PS3RECOMP_FPS_CAP=60"] [-Steps <file>] [-Save <label>|none]
# Runs tools\input_probe.steps with PS3_INPUT_PROBE=1 and a virtual pad (real pads untouched), then prints the
# run's [inprobe] lines (stderr) so the stage percentiles are on screen.
param([Parameter(Mandatory = $true)][string]$Tag, [string]$Extra = "", [string]$Steps = "", [string]$Save = "first-save", [switch]$NoVirt)
$wt = Split-Path -Parent $PSScriptRoot
$main = (Resolve-Path (Join-Path $wt "..\..")).Path
$virt = @(); $t = 30.0; $v = 1
while ($virt.Count -lt 63 -and $t -lt 206) { $virt += ('{0:0.0}:rightx={1}' -f $t, $(if ($v) { 24000 } else { 0 })); $v = 1 - $v; $t += 2.0 }
$ex = "PS3_INPUT_PROBE=1;PS3_PAD_SDL=1;PS3_PAD_VIRTUAL=" + ($virt -join ',')
if ($NoVirt) { $ex = "PS3_INPUT_PROBE=1" }
if ($Extra) { $ex += ";" + $Extra }
$st = if ($Steps) { (Resolve-Path $Steps).Path } else { Join-Path $wt "tools\input_probe.steps" }
$exe = Join-Path $wt "work\port\build\Infamous2Recomp.exe"
$sv = if ($Save -eq "none") { "" } else { "-SaveFrom '" + (Join-Path $main "work\saves\$Save\gamedata") + "'" }
$cmd = "& '$wt\tools\fast.ps1' -Tag '$Tag' -Steps '$st' -Exe '$exe' $sv -Extra '$ex'"
& powershell -NoProfile -File (Join-Path $main "tools\with_game_lock.ps1") -Who "input064" -Cmd $cmd | Select-Object -Last 6
$rec = Get-ChildItem (Join-Path $wt "native\recordings") -Directory -Filter "$Tag*" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not $rec) { "no recording folder for $Tag"; exit 1 }
"recording: $($rec.FullName)"
Get-ChildItem $rec.FullName -File | Where-Object { $_.Name -match 'stderr' } | ForEach-Object {
    Select-String -Path $_.FullName -Pattern '\[inprobe\]|present mode:|frames in flight|frame cap' | ForEach-Object { $_.Line -replace '^[0-9.]+\t', '' }
} | Select-Object -Unique -Last 40
