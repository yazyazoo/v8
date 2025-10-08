# Scripts Guide – EPG Webapp

Questo README descrive i moduli presenti in `frontend/public/scripts/` e spiega come interagiscono tra loro. Tutti gli script sono caricati da `index.html` nell’ordine seguente:

1. `scripts/diag.js` (defer)
2. `scripts/grid.js` (defer)
3. `scripts/timeline_virtual_overlay.js` (type="module")

> Nota: la configurazione specifica della timeline si trova in `scripts/config/timeline.config.js`. La configurazione runtime caricata via fetch rimane in `frontend/public/config/grid.config.json`.

## Stato condiviso (`window.state`)
`grid.js` popola/aggiorna un oggetto globale `window.state` con:

- `pxPerMinute` – scala orizzontale corrente;
- `datasetStartEpochMs` – epoch ms del primo programma nel dataset;
- `viewportStartMs`, `viewportX`, `viewportWidth` – informazioni sullo scroll visibile;
- flag `__ready` (true quando la griglia ha terminato il bootstrap).

Eventi custom:
- `epg:state-ready` – emesso una sola volta quando `window.state.__ready` diventa `true`.
- `epg:diag-update` – emesso a ogni rendering con i dati per la diagnostica (totali/visibili, tempo di caricamento, conteggio DOM).

## Moduli
### `grid.js`
- legge `config/grid.config.json` e `data/epg_merged.json`;
- calcola range temporale e virtualizza le card visibili;
- aggiorna `window.state` (+ eventi sopra);
- dispatch su `epg:diag-update` con `{ totalCards, totalChannels, totalHours, totalDays, visibleCards, visibleChannels, loadTimeMs, domRealCount }`.

### `diag.js`
- ascolta `epg:diag-update` e aggiorna gli elementi in `#diag` (`diag-total-*`);
- nessun accesso diretto ai dati: usa solo l’evento e `window.state`.

### `timeline_virtual_overlay.js`
- modulo ES importato come `type="module"`;
- importa i parametri da `scripts/config/timeline.config.js` (`baseStepMinutes`, overscan, ecc.);
- costruisce tre overlay (date, ore, tacche) all’interno delle righe timeline prese da `index.html`;
- legge `window.state` per sincronizzarsi con lo scroll orizzontale e reagisce all’evento `epg:state-ready`.

### `scripts/config/timeline.config.js`
- esporta l’oggetto `TIMELINE_CONFIG` con i parametri runtime della timeline (passo base, overscan, cap di larghezza, ecc.);
- modificare qui per cambiare il comportamento dell’overlay senza toccare il codice.

## Best practice
- Mantenere `grid.js` come unica sorgente dati: eventuali nuovi componenti dovrebbero ascoltare gli eventi o leggere `window.state`, non duplicare fetch o calcoli.
- Se si aggiungono altri config JS, inserirli in `scripts/config/` ed esportare costanti/moduli chiari.
- Per nuove funzionalità della timeline, agire prima su `TIMELINE_CONFIG` e sui token CSS (`styles/tokens/timeline.css`) prima di modificare il codice.
- Nei moduli aggiuntivi usare `dispatchEvent`/`addEventListener` per comunicare, evitando dipendenze circolari.

## Configurazione runtime (`frontend/public/config/grid.config.json`)
- JSON servito staticamente, caricato da `grid.js` con `fetch`.
- Contiene valori come `pxPerMinBase`, `initialZoom`, `bufferLeftHours`, ecc.; **non** inserire valori estetici.

Domande o modifiche? Aggiorna questo README per riflettere la nuova architettura.
