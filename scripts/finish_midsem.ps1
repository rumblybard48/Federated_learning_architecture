# Exports Midsem_Report_RootGuard.docx to PDF with Word and prints the page and word counts.
# powershell -File scripts/finish_midsem.ps1
$root = Split-Path -Parent $PSScriptRoot
$docx = Join-Path $root "Midsem_Report_RootGuard.docx"
$pdf = Join-Path $root "Midsem_Report_RootGuard.pdf"

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($docx, $false, $true)
    $doc.ExportAsFixedFormat($pdf, 17)
    Write-Output ("pages: " + $doc.ComputeStatistics(2))
    Write-Output ("words: " + $doc.ComputeStatistics(0))
    $doc.Close(0)
} finally {
    $word.Quit()
}
