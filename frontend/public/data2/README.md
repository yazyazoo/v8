README - EPG Sidebar e Pipeline2
===============================

Questo branch contiene le modifiche alla UI (sidebar, scrollbar scure, allineamento timeline) e i file sorgente della nuova `pipeline2`. Per tenere leggero il repo abbiamo rimosso l'ambiente virtuale e qualsiasi artefatto rigenerabile.

?? Pipeline2
------------
Manteniamo solo:
- `pipeline2/pipeline2.py`
- `pipeline2/README.md`
- `pipeline2/requirements.txt`

Per rigenerare i dati:
```powershell
cd pipeline2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python pipeline2.py
```
Questo produrrà nuovamente `epg_merged2.json`, `epg_merged2.xml`, `epg_merged_index2.json`, ecc.

?? Dataset UI
-------------
Nel branch teniamo i file costruiti al volo per testare la webapp:
- `frontend/public/data2/epg_merged.json`
- `frontend/public/data2/epg_index.json`

Se vuoi rigenerarli basta copiare gli output della pipeline2 appena eseguita:
```powershell
Copy-Item pipeline2\epg_merged2.json frontend/public/data2\epg_merged.json -Force
Copy-Item pipeline2\epg_merged_index2.json frontend/public/data2\epg_index.json -Force
```

?? Config
--------
`frontend/public/config/grid.config.json` è impostato su `data2/epg_merged.json`. Per tornare al dataset “standard” rimetti `data/epg_merged.json`.

?? Ricorda
---------
- Ricreare la virtualenv quando serve.
- Eseguire la pipeline prima di copiare i dati in `data2`.
- Hard refresh (`Ctrl+F5`) dopo aver aggiornato i file per vedere la sidebar e la timeline correttamente allineate.
