# EPG Webapp – Guida Rapida

## Directory di lavoro
```
c:\epg\chatgpt\epg\v8\
```
*Lavora solo qui; non c’è più la vecchia cartella `backup`.*

## Struttura principale
- `frontend/public/`
  - `index.html` (entry point)
  - `scripts/` (`grid.js`, `diag.js`, `timeline_virtual_overlay.js`, `config/…`)
  - `styles/` (token + component CSS)
  - `config/grid.config.json` (configurazione runtime caricata via fetch)
  - `data/epg_*.json` (dataset EPG generati dalla pipeline)
- `pipeline/`  (script Python per acquisizione/merge dati)
- `scripts_utils/` (tool a supporto: calcoli, generatori)
- `docs/` (documentazione extra)

## Caricamento frontend (sequenza)
1. **CSS: token + component**
   ```html
   <link rel="stylesheet" href="styles/tokens/themes/default.css">
   <link rel="stylesheet" href="styles/diag.css">
   <link rel="stylesheet" href="styles/layout.css">
   <link rel="stylesheet" href="styles/grid.css">
   <link rel="stylesheet" href="styles/timeline.css">
   ```
   `themes/default.css` importa automaticamente `colors.css`, `grid.css`, `diag.css`, `timeline.css`, `typography.css`.
2. **JS**
   ```html
   <script src="scripts/diag.js" defer></script>
   <script src="scripts/grid.js" defer></script>
   <script type="module" src="scripts/timeline_virtual_overlay.js"></script>
   ```

## Ruolo dei moduli
### CSS
- **tokens/colors.css** – palette globale.
- **tokens/grid.css** – dimensioni card, label, separatori.
- **tokens/diag.css** – altezza/padding/blur diagnostica.
- **tokens/timeline.css** – altezze strip, tacche, label timeline.
- **tokens/typography.css** – font stack e dimensioni base.
- **diag.css** – applica i token alla barra diagnostica.
- **layout.css** – posiziona overlay timeline + viewport griglia.
- **grid.css** – stile card e channel label (usa solo token).
- **timeline.css** – look “cronografo” per la timeline overlay.

### JavaScript
- **grid.js**
  - legge `config/grid.config.json` e `data/epg_merged.json`;
  - calcola range temporali, esegue virtualizzazione e popolamento card;
  - aggiorna `window.state` e dispatcha `epg:state-ready` + `epg:diag-update`.
- **diag.js**
  - ascolta `epg:diag-update` e aggiorna i contatori in `#diag`.
- **timeline_virtual_overlay.js** (module)
  - importa `scripts/config/timeline.config.js`;
  - costruisce overlay timeline (date/ore/tacche) in base a `window.state` e allo scroll.
- **scripts/config/timeline.config.js**
  - parametri runtime (base step, overscan, ecc.) modificabili da un unico punto.

## Funzionamento generale
- La diagnostica è sempre fissa in alto; riceve gli update via evento.
- La timeline è un overlay sincronizzato con lo scroll orizzontale (solo viewport visibile).
- La griglia EPG mostra card per canale/orario con virtualizzazione (`translate3d`).
- `window.state` è la single source of truth condivisa dai moduli (px/min, dataset start, viewport corrente).

## Pipeline dati
`pipeline2/pipeline2.py` scarica/merge i flussi XMLTV e produce:
- `data/epg_merged.json` (schema XML nativo: `start`, `stop`, `title`, `desc`, `start_epoch`, ecc.).
- `data/epg_merged_index.json` (indice temporale per virtualizzazione griglia).
- Altri artefatti (`epg_merged_raw.json`, `epg_merged.xml`, `report_merge.json`, `merged_order.json`).

## Avvio rapido
```powershell
cd c:\epg\chatgpt\epg\v8\frontend
node ..\server.js
```
Apri [http://localhost:8080/](http://localhost:8080/) per testare.

## Best practice
- Se modifichi stile o layout, agisci prima sui token: evita valori hardcoded.
- Ogni refactor della timeline/diag/griglia deve mantenere l’evento `epg:diag-update` e il popolamento di `window.state`.
- Non modificare `config/grid.config.json` per valori estetici: è solo runtime (px/min, zoom, buffer).
- Quando aggiungi moduli CSS o JS nuovi, documentali qui e in `frontend/public/styles/README.md`.
