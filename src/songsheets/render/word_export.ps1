# Exports one .docx to PDF through a hidden Word, read-only. Run by songsheets.render.word,
# which gives it a time limit and stops the Word it started. Exit 3: Word is not installed.
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf,
    [Parameter(Mandatory = $true)][string]$PidFile
)
$ErrorActionPreference = 'Stop'
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
try {
    $word = New-Object -ComObject Word.Application
} catch {
    [Console]::Error.WriteLine("Word could not be started: $($_.Exception.Message)")
    exit 3
}
# The Word this run started, written before anything is opened, so the caller can stop it
# if anything below hangs or fails. Empty when COM attached to a Word already running.
$ours = @(Get-Process WINWORD -ErrorAction SilentlyContinue |
    Where-Object { $before -notcontains $_.Id } | ForEach-Object Id)
Set-Content -LiteralPath $PidFile -Value ($ours -join ',') -Encoding ascii
try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
    $doc = $word.Documents.Open($Docx, $false, $true, $false)
    try { $doc.ExportAsFixedFormat($Pdf, 17) } finally { $doc.Close([ref]$false) }
} finally {
    # Never quit a Word this run did not start: it may be the user's.
    if ($ours.Count -gt 0) { $word.Quit([ref]$false) }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
exit 0
