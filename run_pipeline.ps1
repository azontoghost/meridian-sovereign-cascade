param([ValidateSet("auto","live","offline")][string]$Mode = "auto")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Invoke-Checked {
    param([string]$Label, [scriptblock]$Cmd)
    & $Cmd
    if ($LASTEXITCODE -ne 0) {
        throw "[$Label] failed with exit code $LASTEXITCODE"
    }
}

Invoke-Checked "Stage 01 Macro & BIS" { python pipeline/python/01_sovereign_macro.py --mode $Mode }
Invoke-Checked "Stage 02 Compound Hazards & IV" { python pipeline/python/02_compound_hazards.py --mode $Mode }
Invoke-Checked "Prep Stage 03 CSVs" {
    python -c "import pandas as pd; pd.read_parquet('data/sovereign_macro.parquet').to_csv('data/_m2_macro.csv', index=False); pd.read_parquet('data/compound_shocks.parquet').to_csv('data/_m2_shocks.csv', index=False); pd.read_parquet('data/bis_creditor_weights.parquet').to_csv('data/_m2_bis.csv', index=False)"
}
Invoke-Checked "Stage 03 EVT & Network Contagion (R)" {
    & "C:\Program Files\R\R-4.5.2\bin\x64\Rscript.exe" --vanilla pipeline/r/03_evt_network_contagion.R
}
Invoke-Checked "Prep Stage 04 CSV" {
    python -c "import pandas as pd; pd.read_csv('data/sovereign_panel.csv').to_parquet('data/sovereign_panel.parquet', index=False); pd.read_csv('data/sovereign_panel.csv').to_csv('data/_s4_panel.csv', index=False)"
}
Remove-Item 'data\_m2_macro.csv','data\_m2_shocks.csv','data\_m2_bis.csv' -ErrorAction SilentlyContinue

$proc = Start-Process -FilePath "C:\Program Files\Stata17\StataMP-64.exe" -ArgumentList '/e','do','pipeline/stata/04_sovereign_lp.do' -WorkingDirectory $Root -Wait -PassThru
Remove-Item 'data\_s4_panel.csv' -ErrorAction SilentlyContinue
if (Test-Path '04_sovereign_lp.log') {
    Remove-Item '04_sovereign_lp.log' -ErrorAction SilentlyContinue
}
if ($proc.ExitCode -ne 0) {
    throw "[Stage 04 Stata LP] failed with exit code $($proc.ExitCode)"
}

Invoke-Checked "Stage 04b NGFS Stress Tests" { python pipeline/python/04b_ngfs_stress_tests.py }
Invoke-Checked "Stage 04c Monthly Tier-1 Validation" { python pipeline/python/04c_monthly_tier1_validation.py }
Invoke-Checked "Stage 05 Figures & Web Bundle" { python pipeline/python/05_figures.py }
Invoke-Checked "Integrity Test Suite" { pytest -v }
