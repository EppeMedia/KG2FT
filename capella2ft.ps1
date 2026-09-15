# capella2ft.ps1
# EDIT the three paths below to match your machine.

Write-Host "Capella2FT v0.1 (Windows)"

#    Path to this project
$ProjectDir = "C:\Users\user1\KG2FT"
 
#    Path to the BFL query solver project. OPTIONAL - leave as "" (empty
#    quotes) if you don't have this yet or don't want to run it. The fault
#    tree (.galileo files) will still be generated either way.
$BflDir = ""
 
$BflOutDir = Join-Path $ProjectDir "out"
 
Set-Location $ProjectDir
& "$ProjectDir\.venv\Scripts\Activate.ps1"
python capella2ft.py @args
if ($LASTEXITCODE -ne 0) {
    Write-Host "capella2ft.py failed - stopping before the BFL step."
    exit 1
}
 
# BFL query solver: only runs if $BflDir is set AND .bfl files exist ---
if ([string]::IsNullOrWhiteSpace($BflDir)) {
    Write-Host "No BFL solver configured (`$BflDir is empty) - skipping query step."
    Write-Host "Your fault tree(s) are the .galileo files in $BflOutDir"
}
else {
    $bflFiles = Get-ChildItem -Path $BflOutDir -Filter "*.bfl" -File -ErrorAction SilentlyContinue
 
    if (-not $bflFiles) {
        Write-Host "No .bfl files were produced (you likely ran without .pbfl files) - skipping BFL step."
        Write-Host "Your fault tree(s) are the .galileo files in $BflOutDir"
    }
    else {
        Set-Location $BflDir
        & "$BflDir\.venv\Scripts\Activate.ps1"
        Set-Location "$BflDir\src"
 
        foreach ($file in $bflFiles) {
            python run_bfl.py $file.FullName
        }
    }
}
 
Write-Host "Done!"