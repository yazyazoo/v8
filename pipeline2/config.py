"""Configurazione centralizzata della pipeline EPG.

Le costanti qui definite sono importate dai moduli di servizio generati dal refactoring.
"""

from __future__ import annotations

import os

# Percorsi base del progetto.
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT)
ZZZ = (
    os.path.join(os.path.dirname(ROOT), "zzz")
    if os.path.isdir(os.path.join(os.path.dirname(ROOT), "zzz"))
    else OUT
)

# Definizione delle sorgenti EPG da scaricare e fondere.
FEEDS = [
    ("it_fatshotty_full", "https://epg-guide.com/test/it_fatshotty_full.gz"),
    ("it_sky_full", "http://epg-guide.com/test/it_sky_full.gz"),
]

MERGED_ORDER = os.path.join(
    os.path.dirname(ROOT), "frontend", "public", "data", "merged_order.json"
)

# File di log generato a ogni esecuzione.
LOGFILE = os.path.join(OUT, "pipeline2.log")

# Parametri di business logic.
FUZZY_THRESHOLD = 85  # percentuale minima per un match fuzzy accettato
PRUNE_PAST = -1  # giorni nel passato oltre i quali scartare le trasmissioni
PRUNE_FUTURE = 7  # giorni nel futuro oltre i quali scartare le trasmissioni
FALLBACK_SUFFIX = ".it"
INCLUDE_PROVENANCE = False  # lascito storico: attualmente non utilizziamo il campo
