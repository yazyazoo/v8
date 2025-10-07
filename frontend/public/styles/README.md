README - styles
=================

Caricamento consigliato dei CSS
--------------------------------
Si consiglia questo ordine di caricamento per garantire che i token e gli override di tema vengano applicati correttamente:

1. `styles/tokens/themes/default.css`  (il tema canonico; al suo interno importa `colors.css`)
2. `styles/tokens/typography.css`
3. `styles/layout.css`
4. `styles/grid.css`

Rationale: il tema (e i token importati dal tema) devono essere disponibili prima dei fogli component in modo che gli override vengano ereditati correttamente.

Scopo
-----
Questa cartella contiene i fogli di stile per l'app client.
La regola fondamentale del progetto:

  * Tutti i valori di design (colori, spaziature, dimensioni, radius, box-shadow, blur, ecc.) devono essere definiti SOLO nei file sotto `styles/tokens/`.
  * Tutti i file CSS al di fuori di `styles/tokens/` (es. `grid.css`, `layout.css`) devono usare soltanto variabili CSS (`var(--...)`) e NON contenere valori hardcoded.

Policy aggiuntiva del progetto:

  * tokens in `styles/tokens` sono la fonte di verità; `grid.config.json` contiene runtime-only values (pxPerMin, zoom, buffers).

Struttura
---------
- styles/
  - tokens/         # design tokens: colors.css, variables.css, typography.css, themes/
  - themes/         # theme wrappers che importano tokens/themes/*
  - grid.css        # stili della griglia: usa solo var(--...)
  - layout.css      # layout generico: usa solo var(--...)

Come aggiungere/modificare un token
-----------------------------------
1. Aggiungi la variabile semantica in `styles/tokens/variables.css` o `styles/tokens/colors.css` (a seconda del tipo).
   Esempio:
     --card-border-radius: 6px;
2. Usa la variabile nei fogli consumer:
     border-radius: var(--card-border-radius);
3. Verifica che nessun altro file contenga lo stesso valore hardcoded.

Verifica rapida (PowerShell)
---------------------------
Dalla root del progetto, esegui per trovare eventuali valori hardcoded fuori da tokens:

```powershell
Get-ChildItem -Path .\frontend\public\styles -Recurse -Include *.css |
  Where-Object { $_.FullName -notmatch '\\tokens\\' } |
  Select-String -Pattern 'rgba\(|box-shadow:|backdrop-filter|[0-9]+px\b|[0-9]+%|#[0-9a-fA-F]{3,6}\b' |
  Format-Table Path, LineNumber, Line -AutoSize
```

CI / pre-commit
---------------
Consiglio di aggiungere uno script che esegua il comando di verifica sopra e fallisca il build/commit se trova risultati.

Note
----
- Mantieni il naming dei token semantico (es. `--diag-height`, `--card-bg`, `--px-per-min-base`) per renderli riutilizzabili.
- Se aggiungi nuove varianti di tema, aggiungile in `styles/tokens/themes/` e importa il tema in `styles/themes/*.css`.

