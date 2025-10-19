pipeline2

Questo script scarica e fonde 3 feed XMLTV (.gz), esegue prune, dedup canali e programmi, e produce JSON/CSV di output.

Output nella cartella pipeline2:
- pipeline2.py
- epg_merged_raw.json
- epg_merged.json
- epg_merged_index.json
- epg_merged.xml (XMLTV compatibile)
- epg_merged.xml.gz
- report_merge.json
- pipeline2.log (sovrascritto a ogni esecuzione)

Installazione (Windows PowerShell):

# creare virtualenv
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt

Esecuzione:
cd C:\epg\chatgpt\epg\v8\pipeline2
\.venv\Scripts\Activate.ps1
python pipeline2.py

Note:
- Non modifica file esistenti nella repo; scrive solo in `pipeline2`.
- Usa `frontend/public/data/merged_order.json` come sorgente aliases.

