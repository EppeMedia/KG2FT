# sysmlv2ft.ps1
# Windows runner for the SysML v2 pipeline


Write-Host "SysMLv2FT v0.1 (Windows)"

# 1. Path to THIS project 
$ProjectDir = ""

# 2. Path to the BFL query solver project. OPTIONAL (leave as "" if you don't want to run it.)
$BflDir = ""

$BflOutDir = Join-Path $ProjectDir "out"

Set-Location $ProjectDir
& "$ProjectDir\.venv\Scripts\Activate.ps1"
python sysmlv2ft.py @args
if ($LASTEXITCODE -ne 0) {
    Write-Host "sysmlv2ft.py failed - stopping before the BFL step."
    exit 1
}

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
