pipeline2

Questo script scarica e fonde 3 feed XMLTV (.gz), esegue prune, dedup canali e programmi, e produce JSON/CSV di output.

Output nella cartella pipeline2:
- pipeline2.py
- epg_merged2.json
- epg_merged2.xml.gz
- epg_merged2.xml (XMLTV compatibile)
- epg_merged_index2.json
- merged_order2.json (opzionale)
- report_merge2.json

Installazione (Windows PowerShell):

# creare virtualenv
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt

Esecuzione:
python pipeline2.py

Note:
- Non modifica file esistenti nella repo; scrive solo in `pipeline2`.
- Usa `frontend/public/data/merged_order.json` come sorgente aliases.

