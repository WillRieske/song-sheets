# Exports one .docx to PDF through a hidden Word, read-only. Run by songsheets.render.word,
# which gives it a time limit and stops the Word it started. Exit 3: Word is not installed
# (its COM class is not registered). Any other failure to start Word exits 1.
# -ProgId exists so a test can ask for a class that is not registered, without Word.
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf,
    [Parameter(Mandatory = $true)][string]$PidFile,
    [string]$ProgId = 'Word.Application'
)
$ErrorActionPreference = 'Stop'
$classNotRegistered = -2147221164  # 0x80040154 REGDB_E_CLASSNOTREG
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
try {
    $word = New-Object -ComObject $ProgId
} catch {
    $cause = $_.Exception
    $registered = $true
    while ($null -ne $cause) {
        if ($cause.HResult -eq $classNotRegistered) { $registered = $false }
        $cause = $cause.InnerException
    }
    [Console]::Error.WriteLine("Word could not be started: $($_.Exception.Message)")
    if ($registered) { exit 1 }
    exit 3
}
# From here on the finally block always runs. $ours holds the id of the Word this run
# started, or nothing when it cannot be told from the rest. A Word is ours only when it is
# the single new one, has no window, and was started by COM (/Automation): the same rule as
# stray_pids in word.py, so a Word the user opens meanwhile is never taken for ours.
$ours = @()
try {
    $commandLines = @{}
    Get-CimInstance Win32_Process -Filter "Name='WINWORD.EXE'" -ErrorAction SilentlyContinue |
        ForEach-Object { $commandLines[[int]$_.ProcessId] = [string]$_.CommandLine }
    $candidates = @(Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object {
        ($before -notcontains $_.Id) -and (-not $_.MainWindowTitle) -and
        ($commandLines[$_.Id] -match '(?i)(^|\s)/automation(\s|$)')
    } | ForEach-Object Id)
    if ($candidates.Count -eq 1) { $ours = $candidates }
    # Written before anything is opened, so the caller can stop that Word if anything below
    # hangs or fails. An empty file means no Word could be named (COM may have attached to
    # one already running); then the caller stops nothing and this script does not Quit.
    Set-Content -LiteralPath $PidFile -Value ($ours -join ',') -Encoding ascii
    $word.Visible = $false
    $word.DisplayAlerts = 0
    # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
    $doc = $word.Documents.Open($Docx, $false, $true, $false)
    try { $doc.ExportAsFixedFormat($Pdf, 17) } finally { $doc.Close([ref]$false) }
} finally {
    # Quit only a Word known to be ours: an attached one may be the user's.
    if ($ours.Count -eq 1) { $word.Quit([ref]$false) }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
exit 0
