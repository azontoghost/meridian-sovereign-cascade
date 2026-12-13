param([ValidateSet("auto","live","offline")][string]$Mode = "auto")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
python pipeline/python/01_sovereign_macro.py --mode $Mode
python pipeline/python/02_compound_hazards.py --mode $Mode
python -c "import pandas as pd; pd.read_parquet('data/sovereign_macro.parquet').to_csv('data/_m2_macro.csv', index=False); pd.read_parquet('data/compound_shocks.parquet').to_csv('data/_m2_shocks.csv', index=False)"
& "C:\Program Files\R\R-4.5.2\bin\x64\Rscript.exe" --vanilla pipeline/r/03_evt_network_contagion.R
python -c "import pandas as pd; pd.read_csv('data/sovereign_panel.csv').to_parquet('data/sovereign_panel.parquet', index=False); pd.read_csv('data/sovereign_panel.csv').to_csv('data/_s4_panel.csv', index=False)"
Remove-Item 'data\_m2_macro.csv','data\_m2_shocks.csv' -ErrorAction SilentlyContinue
$proc = Start-Process -FilePath "C:\Program Files\Stata17\StataMP-64.exe" -ArgumentList '/e','do','pipeline/stata/04_sovereign_lp.do' -WorkingDirectory $Root -Wait -PassThru
Remove-Item 'data\_s4_panel.csv' -ErrorAction SilentlyContinue
python pipeline/python/05_figures.py
pytest -v
