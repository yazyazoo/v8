# EPG TV Guide – Interfaccia Utente

Questa webapp offre una guida TV interattiva pensata per la massima fluidità e chiarezza nella consultazione dei palinsesti.

## Layout dell’interfaccia

- **Sidebar Canali**  
  Sul lato sinistro è presente una colonna fissa che mostra la lista dei canali TV, ciascuno con logo e nome. La sidebar non scorre orizzontalmente e rimane sempre visibile.

- **Timeline Oraria**  
  Nella parte superiore della griglia, una barra oraria mostra le fasce temporali (es. ogni mezz’ora/ora) allineate perfettamente con i programmi. La timeline scorre orizzontalmente insieme ai programmi, ma rimane fissa verticalmente.

- **Griglia Programmi**  
  La sezione principale è una griglia orizzontale dove ogni riga rappresenta un canale e ogni card rappresenta un programma.  
  **Larghezza card e timeline sono calcolate tramite il parametro px/min:**  
  - Ogni minuto di programmazione corrisponde a un numero fisso di pixel (es. 2px/min).
  - La larghezza di ogni card è proporzionale alla durata del programma.
  - Le tacche della timeline sono posizionate usando lo stesso rapporto px/min, garantendo allineamento perfetto tra orari e card.

- **Scroll e Navigazione**  
  - Lo scroll orizzontale permette di esplorare la programmazione di tutte le ore.
  - Lo scroll verticale consente di navigare tra i canali.
  - La barra oraria e la sidebar restano sempre visibili durante la navigazione.

- **Linea “Adesso”**  
  Una linea verticale evidenzia l’orario corrente (“now”), permettendo di individuare rapidamente i programmi in onda.

- **Caricamento Progressivo**  
  La griglia si popola in modo progressivo: i programmi vicini all’orario corrente sono mostrati subito, mentre quelli più lontani vengono caricati in background per garantire reattività.

## Pipeline dati

- **Funzione**  
  La pipeline genera i dati EPG a partire da fonti XMLTV, li unisce, li ottimizza e li esporta in formato JSON e XML.

- **Nome file principale**  
  - `epg_full_pipeline.py` (script Python che esegue tutte le fasi)
  - Output:  
    - `epg_merged.json` (dati ottimizzati per la webapp)
    - `epg_merged.xml` (formato XMLTV standard)
    - `epg_merged.json.gz` (versione compressa per download veloce)

- **Cartella `/data`**  
  Contiene tutti i file generati dalla pipeline:
  - Dati EPG in formato JSON, XML e GZ.
  - File di log, file temporanei e altri output intermedi.

- **Fonte dei dati**  
  I dati EPG provengono da fonti XMLTV configurate nel file di configurazione (`epg_config.jsonc`). La pipeline scarica, unisce e normalizza i dati per renderli compatibili con la webapp.
