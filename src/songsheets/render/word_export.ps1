# Exports one .docx to PDF through a hidden Word, read-only. Run by songsheets.render.word,
# which gives it a time limit and stops the Word it started. Exit 3: Word is not installed
# (its COM class is not registered). Any other failure to start Word exits 1.
# -ProgId exists so a test can ask for a class that is not registered, without Word.
#
# The pid file holds one of: "<id> <start time>" (or "<id>" when the start time cannot be
# read), naming the Word this run started; nothing, when no single Word can be named;
# "none", when New-Object failed and no Word was started; or "keep" followed by what it
# held before, when Word holds a document this run did not open and was left running.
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
    # No Word was started, so the caller looks for none. A failure to say so must not
    # change the exit code.
    try { Set-Content -LiteralPath $PidFile -Value 'none' -Encoding ascii } catch { }
    if ($registered) { exit 1 }
    exit 3
}
# From here on the finally block always runs. $named is the id and start time of the
# Word this run started, or empty when it cannot be told from the rest. A Word is named
# only when it is the single new one, has no window, and was started by COM (/Automation
# as a whole argument): the same rule as stray_pids in word.py, so a Word the user opens
# meanwhile is never named.
$named = ''
$doc = $null
try {
    $commandLines = @{}
    Get-CimInstance Win32_Process -Filter "Name='WINWORD.EXE'" -ErrorAction SilentlyContinue |
        ForEach-Object { $commandLines[[int]$_.ProcessId] = [string]$_.CommandLine }
    $candidates = @(Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object {
        ($before -notcontains $_.Id) -and (-not $_.MainWindowTitle) -and
        ($commandLines[$_.Id] -match '(?i)(^|\s)/automation(\s|$)')
    })
    if ($candidates.Count -eq 1) {
        $named = [string]$candidates[0].Id
        # The start time lets the caller refuse a reused id; without it the id alone is used.
        try { $named += ' ' + $candidates[0].StartTime.ToFileTimeUtc() } catch { }
    }
    # Written before anything is opened, so the caller can stop that Word if anything below
    # hangs or fails. Empty when no single Word can be named: the caller then looks for it.
    Set-Content -LiteralPath $PidFile -Value $named -Encoding ascii
    $word.Visible = $false
    $word.DisplayAlerts = 0
    # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
    $doc = $word.Documents.Open($Docx, $false, $true, $false)
    try { $doc.ExportAsFixedFormat($Pdf, 17) } finally { $doc.Close([ref]$false); $doc = $null }
} finally {
    # $word is the Word New-Object started, always a new one, so quitting it closes only
    # ours, unless Office handed it a document the user opened meanwhile. So count the
    # documents that are not ours ($doc is still set if closing it failed).
    $others = $word.Documents.Count
    if ($null -ne $doc) { $others -= 1 }
    if ($others -le 0) {
        $word.Quit([ref]$false)
    } else {
        Set-Content -LiteralPath $PidFile -Value ("keep $named".Trim()) -Encoding ascii
        [Console]::Error.WriteLine(
            "Word holds $others document(s) this run did not open, so it was left running.")
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
exit 0
