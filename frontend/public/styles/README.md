# Styles Guide - EPG Webapp

Questo documento descrive la struttura dei CSS nel frontend EPG e l'ordine corretto di importazione. I valori di design (colori, dimensioni, spaziature, blur, ecc.) **devono vivere esclusivamente nei token** sotto `styles/tokens/`. Tutti i fogli fuori da quella cartella usano solo `var(--.)`.

## Ordine di caricamento consigliato
1. `styles/tokens/themes/default.css` - importa automaticamente `colors.css`, `grid.css`, `sidebar.css`, `diag.css`, `timeline.css`, `typography.css`.
2. Fogli component: `styles/diag.css`, `styles/layout.css`, `styles/grid.css`, `styles/timeline.css`.

## Struttura directory
```
styles/
+- tokens/
¦  +- colors.css      # palette base
¦  +- grid.css        # token griglia (card, row, label)
¦  +- sidebar.css     # larghezza/padding barra canali
¦  +- diag.css        # token diagnostica (altezza, blur, colori)
¦  +- timeline.css    # token timeline (tacche, label, strip)
¦  +- typography.css  # font stack e dimensioni base
¦  +- themes/default.css
+- diag.css           # stile pannello diagnostica (usa solo var)
+- layout.css         # posizionamento macro (viewport, strip)
+- grid.css           # stile griglia/card (usa solo var)
+- timeline.css       # stile overlay timeline (usa solo var)
```

## Ruolo dei file
- **tokens/colors.css** - palette principale e variabili colore generiche.
- **tokens/grid.css** - dimensioni card, padding, label, row separator, z-index griglia.
- **tokens/sidebar.css** - larghezza e spaziatura della barra canali.
- **tokens/diag.css** - altezza pannello, padding, blur/saturazione, box-shadow, colori.
- **tokens/timeline.css** - altezza strip, layout righe, tacche e label timeline.
- **tokens/typography.css** - font base/secondari, dimensioni testo.
- **diag.css** - applica i token della diagnostica al pannello (`#diag`, `#diag-inner`).
- **layout.css** - posiziona timeline, container griglia e layer generali.
- **grid.css** - styling delle card, channel label e separatori usando i token.
- **timeline.css** - stile dell'overlay cronografico (tacche, label) basato sui token timeline.

## Come aggiungere/modificare un token
1. Scegli il file token corretto (es. `grid.css` per padding card).
2. Aggiungi la variabile: `--grid-card-border-radius: 6px;`.
3. Usa la variabile in un foglio consumer: `border-radius: var(--grid-card-border-radius);`.
4. Verifica che non restino valori hardcoded nei CSS component.

## Best practice
- **Niente valori hardcoded** fuori da `styles/tokens/`.
- `frontend/public/config/grid.config.json` contiene solo configurazioni runtime (px/min, zoom, buffer). Non duplicare valori estetici lì.
- Se serve un nuovo tema, crea il relativo file in `styles/tokens/themes/` che importi i token necessari e usalo al posto del default.

## Verifica rapida (PowerShell)
```powershell
Get-ChildItem -Path .\frontend\public\styles -Recurse -Include *.css |
  Where-Object { $_.FullName -notmatch '\\tokens\\' } |
  Select-String -Pattern 'rgba\(|box-shadow:|backdrop-filter|[0-9]+px\b|[0-9]+%|#[0-9a-fA-F]{3,6}\b' |
  Format-Table Path, LineNumber, Line -AutoSize
```
Se il comando produce output, controlla i file indicati e sposta i valori nei token.
