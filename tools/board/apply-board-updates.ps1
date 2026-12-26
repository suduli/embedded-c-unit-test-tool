<#
Applies the board changes proposed in docs/board/proposed-board-updates.md.
Dry run by default: prints every command and changes nothing.

  .\tools\board\apply-board-updates.ps1                    # dry run
  .\tools\board\apply-board-updates.ps1 -Apply             # changes with evidence already
  .\tools\board\apply-board-updates.ps1 -Apply -Checked    # also those waiting on your check
#>
[CmdletBinding()]
param([switch]$Apply, [switch]$Checked)

$ErrorActionPreference = 'Stop'
$owner = 'suduli'
$repo = 'suduli/embedded-c-unit-test-tool'
$project = 'PVT_kwHOAy7yx84BrfOd'
$statusField = 'PVTSSF_lAHOAy7yx84BrfOdzhpxvpA'
$status = @{ Backlog = '9497e171'; Review = '07c730e2'; Verification = 'c89494bd'; Done = '98236657' }

function Invoke-Gh {
    param([string[]]$Arguments)
    Write-Host ('gh ' + ($Arguments -join ' '))
    if ($Apply) {
        & gh @Arguments | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "gh failed with exit code $LASTEXITCODE" }
    }
}

function Set-ItemStatus {
    param([string]$Item, [string]$To, [string]$Why, [switch]$NeedsCheck)
    if ($NeedsCheck -and -not $Checked) { Write-Host "skipped ($Why): needs -Checked"; return }
    Write-Host "# $Why -> $To"
    Invoke-Gh @('project', 'item-edit', '--id', $Item, '--project-id', $project,
        '--field-id', $statusField, '--single-select-option-id', $status[$To])
}

Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhUUAx4' Done '#332 Windows golden mismatch'
Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhUbi5c' Done '#494 studio workbench (PR 509 merged)' -NeedsCheck
Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhSfJpc' Done '#477 slow tree build' -NeedsCheck
Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhSfJxo' Done '#479 disabled test copies (PR 490 merged)' -NeedsCheck
Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhT7DXA' Done '#496 coverage in Tree runs (after PR 512 is merged)' -NeedsCheck

# #500: give the issue its real title, fold the two draft tasks into it, then move it to Backlog.
$marker = '## Tasks folded in from drafts'
$body = (& gh issue view 500 --repo $repo --json body --jq .body) -join "`n"
if ($LASTEXITCODE -ne 0) { throw 'cannot read issue 500' }
if ($body -notlike "*$marker*") {
    $body += "`n`n$marker`n`n- [ ] Spike libclang reparse on a large file and measure the gain`n- [ ] Wire reparse into the GUI's stale-source refresh if the gain is worth it`n"
    $file = [System.IO.Path]::GetTempFileName()
    [System.IO.File]::WriteAllText($file, $body)
    Invoke-Gh @('issue', 'edit', '500', '--repo', $repo, '--body-file', $file)
    Remove-Item $file -Confirm:$false
}
Invoke-Gh @('issue', 'edit', '500', '--repo', $repo, '--title', '[IMP-E3.S3] Fast re-analysis while the GUI is open')
Set-ItemStatus 'PVTI_lAHOAy7yx84BrfOdzhT7GLY' Backlog '#500'

# Drafts that are dropped or folded (archived items can be restored on the board).
foreach ($draft in @(
        'PVTI_lAHOAy7yx84BrfOdzhT7DSw',   # [Epic] E1 GUI run loop: dropped
        'PVTI_lAHOAy7yx84BrfOdzhT7EBs',   # E1.S3.T1 diagnostic line parsing: dropped
        'PVTI_lAHOAy7yx84BrfOdzhT7GPU',   # E3.S3.T1: folded into #500
        'PVTI_lAHOAy7yx84BrfOdzhT7GTQ')) {  # E3.S3.T2: folded into #500
    Invoke-Gh @('project', 'item-archive', '5', '--owner', $owner, '--id', $draft)
}

if (-not $Apply) { Write-Host 'Dry run: nothing was changed. Add -Apply to change the board.' }
