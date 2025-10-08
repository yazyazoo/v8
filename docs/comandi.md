# Comandi utili per il progetto (PowerShell)

Questo file riassume i comandi terminale più importanti per lavorare con il prototipo EPG su Windows (PowerShell). I comandi presuppongono che la directory corrente sia la root del progetto, ad es. `C:\epg\chatgpt\epg\v8`.

## Prerequisiti
- Node.js installato (versione consigliata >= 14)
- PowerShell (Windows)


## Avviare il server statico di sviluppo
Serve a esporre la cartella del progetto via HTTP per il client (browser).

- Se esiste `server.js` (server Node incluso nel progetto):

```powershell
node .\server.js
# oppure specificare la porta (se server.js la supporta tramite env)
$env:PORT=8080; node .\server.js
```

- Se non c'è `server.js`, si può usare un semplice server statico con `npx`:

```powershell
npx http-server -p 8080 .
# oppure
npx serve -s -l 8080 .
```

Apri poi il browser su: http://localhost:8080


## Eseguire lo script di calcolo dimensioni (Node)
Stampa informazioni su canali, programmi, min/max timestamp e dimensioni in minuti/px.

```powershell
node .\scripts\compute_dimensions.js
```

Se vuoi vedere l'output completo in un file:

```powershell
node .\scripts\compute_dimensions.js > compute_output.txt
notepad compute_output.txt
```


## Avviare/ricaricare il prototipo nel browser
1. Avvia il server statico (vedi sopra).
2. Apri il browser e vai a: `http://localhost:8080`.
3. Per forzare il reload senza cache: Ctrl+F5 (o Shift+F5).


## Eseguire la pipeline (generare i file EPG)
Se vuoi eseguire l'intero pipeline dalla root del repository (genera epg_merged.json, epg_index.json, ecc.), esegui questo comando PowerShell dalla root del progetto:

```powershell
python .\pipeline\epg_full_pipeline.py --config .\pipeline\epg_config.jsonc
```

Per salvare il log dell'esecuzione su file (stdout+stderr):

```powershell
python .\pipeline\epg_full_pipeline.py --config .\pipeline\epg_config.jsonc 2>&1 | Tee-Object pipeline_run.log
```

Nota: il pipeline legge di default `pipeline/epg_config.jsonc` come configurazione.


## Controllo file di configurazione
- Il file di configurazione usato dal client/server è `config/grid.config.json`.
- Per modificare i valori (buffer, zoom, rowHeight) basta editare il JSON e ricaricare il browser.


## Debug rapido della rete e dei file
- Controllare che il file `config/grid.config.json` sia raggiungibile dal browser:

```powershell
Invoke-WebRequest http://localhost:8080/config/grid.config.json -UseBasicParsing
```

- Verificare che il file EPG esista ed sia leggibile (server-side):

```powershell
Test-Path .\frontend\public\data\epg_merged.json
Get-Content .\frontend\public\data\epg_merged.json -TotalCount 20
```
 Se `node .\scripts\compute_dimensions.js` fallisce, assicurati che Node abbia permessi di leggere `frontend\public\data\epg_merged.json`.


## Eseguire lint / formattazione (opzionale)
Se aggiungi eslint/prettier al progetto, i comandi tipici sono:

```powershell
# eslint (se configurato)
npx eslint . --ext .js

# prettier (se installato)
npx prettier --check "**/*.js"
```


## Rimuovere file temporanei o ricostruire assets
Se aggiungi una fase di build (es. generazione CSS da config), aggiungi qui i comandi.


## Consigli per sviluppo locale
- Cambia `config/grid.config.json` per testare buffer e zoom senza ricodificare il client.
- Se modifichi `scripts/grid.js` o altri file client, ricarica la pagina nel browser.
- Usa gli strumenti di sviluppo del browser (F12) per ispezionare il DOM e le performance.


## Troubleshooting
- Se il browser non carica risorse, verifica la porta e che il server sia in ascolto su `localhost`.
- Se `node .\scripts\compute_dimensions.js` fallisce, assicurati che Node abbia permessi di leggere `frontend\public\data\epg_merged.json`.


---

Se vuoi, aggiungo anche:
- uno script `package.json` con le shortcut (`npm run dev`, `npm run compute`) e dipendenze di sviluppo,
- un piccolo server Express già pronto in `server.js` (se preferisci quello a `http-server`).
