PYTHON ?= python
RSCRIPT ?= "C:/Program Files/R/R-4.5.2/bin/x64/Rscript.exe"
STATA ?= "C:/Program Files/Stata17/StataMP-64.exe"

.PHONY: all stage1 stage2 stage3 stage4 figures test

all: stage1 stage2 stage3 stage4 figures test

stage1:
	$(PYTHON) pipeline/python/01_sovereign_macro.py --mode auto

stage2: stage1
	$(PYTHON) pipeline/python/02_compound_hazards.py --mode auto

stage3: stage2
	$(PYTHON) -c "import pandas as pd; pd.read_parquet('data/sovereign_macro.parquet').to_csv('data/_m2_macro.csv', index=False); pd.read_parquet('data/compound_shocks.parquet').to_csv('data/_m2_shocks.csv', index=False)"
	$(RSCRIPT) --vanilla pipeline/r/03_evt_network_contagion.R
	$(PYTHON) -c "import pandas as pd; pd.read_csv('data/sovereign_panel.csv').to_parquet('data/sovereign_panel.parquet', index=False)"

stage4: stage3
	$(PYTHON) -c "import pandas as pd; pd.read_parquet('data/sovereign_panel.parquet').to_csv('data/_s4_panel.csv', index=False)"
	$(STATA) /e do pipeline/stata/04_sovereign_lp.do

figures: stage4
	$(PYTHON) pipeline/python/05_figures.py

test:
	pytest -v
