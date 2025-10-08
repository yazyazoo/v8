#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
"""
epg_full_pipeline.py (safe-write)
- Scarica i .gz dagli URL configurati
- Scompatta
- Merge XMLTV
- Prune facoltativo (config o --prune-days)
- Dedup per display-name (semplice)
- Genera 4 file di output:
  * epg_merged.xml (XMLTV format)
  * epg_merged.json (webapp format)
  * epg_index.json (indice ottimizzato)
  * epg_merged.json.gz (compressed webapp format)
Dipendenze: solo stdlib.

Sicurezza:
- Se i download falliscono o l'output è vuoto, NON sovrascrive i file esistenti.
- Scrive su file .tmp e poi sostituisce atomicamente gli output finali solo se validi.

Config JSONC obbligatoria (default: epg_config.jsonc)
CLI override: --outdir, --prune-days
"""

import os, argparse, gzip, shutil, sys, re, tempfile
from urllib.request import urlopen, Request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

DEFAULT_URLS = [
    "https://epg-guide.com/test/it_fatshotty_full.gz",
    "http://epg-guide.com/test/it_sky_full.gz",
    ]

DEFAULT_OPTIONALS = {
    "network": {"user_agent": "Mozilla/5.0"},
    # output viene sempre fornito dal config file - nessun default hardcoded
    "prune": {"enabled": True, "future_days": 7},
    "behavior": {"remove_compressed": True, "dedup_by_display_name": True},
}

def log(msg): print(msg, flush=True)
def ensure_dir(path): os.makedirs(path, exist_ok=True)

def download(url, outpath, user_agent: str = "Mozilla/5.0"):
    log(f"Scarico {url}")
    req = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen(req, timeout=60) as r, open(outpath, "wb") as f:
            shutil.copyfileobj(r, f)
        if os.path.getsize(outpath) == 0:
            log(f"ERRORE: file scaricato vuoto: {outpath}")
            return None
        return outpath
    except Exception as e:
        log(f"ERRORE download {url}: {e}")
        return None

def gunzip(path):
    outpath = path[:-3] if path.lower().endswith('.gz') else path + '.xml'
    with gzip.open(path, "rb") as f_in, open(outpath, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    if os.path.getsize(outpath) == 0:
        raise RuntimeError(f"decompressione vuota: {outpath}")
    return outpath

def parse_dt(s: str):
    """Parsa YYYYmmddHHMMSS ignorando il TZ; ritorna datetime naive."""
    if not s: return None
    try: return datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    except ValueError: return None

def parse_xmltv(path):
    tree = ET.parse(path); root = tree.getroot()
    chans = root.findall("channel"); progs = root.findall("programme")
    log(f"Parsed {os.path.basename(path)} - canali: {len(chans)}, programmi: {len(progs)}")
    return chans, progs

def channel_has_icon(ch) -> bool:
    try: return any(ic.get('src') for ic in ch.findall('icon'))
    except Exception: return False

def norm_name(s: str):
    return (s or "").strip().lower().replace(".","").replace(" ","").replace("-","").replace("_","")

def merge_channels_prefer_logos_and_build_idmap(channels):
    by_key = {}
    for ch in channels:
        names = [c.text for c in ch.findall('display-name') if c.text]
        if not names: continue
        key = norm_name(names[0]); cid = ch.get('id', '')
        has_icon = channel_has_icon(ch)
        if key not in by_key:
            by_key[key] = {'canonical': ch, 'has_icon': has_icon, 'ids': set([cid]) if cid else set()}
        else:
            meta = by_key[key]
            meta['ids'].add(cid)
            if not meta['has_icon'] and has_icon:
                meta['canonical'] = ch
                meta['has_icon'] = True
    id_map = {}
    canonical_channels = []
    for _, meta in by_key.items():
        can = meta['canonical']; canonical_channels.append(can)
        can_id = can.get('id', '')
        for old_id in meta['ids']:
            if old_id and can_id: id_map[old_id] = can_id
    return canonical_channels, id_map

def elementtree_to_json(root):
    """Converte root <tv> in JSON compatibile con la webapp: {channels:[], programmes:{}}.
       - channel: {id,name,icon}
       - programme: per canale: [{s,e,t,d,i}]
       s,e = epoch ms (naive, TZ ignorato)
    """
    channels_json = []
    programmes_json = {}

    # Canali
    for ch in root.findall("channel"):
        cid = ch.get("id") or ""
        # pick best display-name (prefer lang='it' then first)
        names = ch.findall("display-name")
        name = ""
        for n in names:
            if (n.get("lang") or "").lower() == "it" and (n.text or "").strip():
                name = n.text.strip(); break
        if not name and names:
            name = (names[0].text or "").strip()
        icon = ""
        ic = ch.find("icon")
        if ic is not None: icon = ic.get("src") or ""
        channels_json.append({"id": cid, "name": name or cid, "icon": icon})

    # Programmi
    for p in root.findall("programme"):
        cid = p.get("channel") or ""
        start = p.get("start", "")
        stop = p.get("stop", "")
        t_el = p.find("title")
        d_el = p.find("desc")
        title = (t_el.text or "").strip() if t_el is not None and t_el.text else ""
        desc = (d_el.text or "").strip() if d_el is not None and d_el.text else ""
        icon = ""
        icp = p.find("icon")
        if icp is not None: icon = icp.get("src") or ""
        category_el = p.find("category")
        category = (category_el.text or "").strip() if category_el is not None and category_el.text else ""
        episode_num_el = p.find("episode-num")
        episode_num = (episode_num_el.text or "").strip() if episode_num_el is not None and episode_num_el.text else ""
        sdt = parse_dt(start)
        edt = parse_dt(stop)
        if not sdt or not edt: continue
        # epoch ms
        start_epoch = int(sdt.timestamp()*1000)
        stop_epoch = int(edt.timestamp()*1000)
        programmes_json.setdefault(cid, []).append({
            "start": start,
            "stop": stop,
            "channel": cid,
            "title": title,
            "desc": desc,
            "icon": icon,
            "category": category,
            "episode-num": episode_num,
            "start_epoch": start_epoch,
            "stop_epoch": stop_epoch
        })

    # Ordina i programmi per inizio
    for cid, arr in programmes_json.items():
        if arr:
            arr.sort(key=lambda x: x["start_epoch"])

    return {"channels": channels_json, "programmes": programmes_json}

def build_epg_index(json_data: dict, granularity_min: int = 30) -> dict:
    """Costruisce un indice leggero per canale.
    - minStartMs: base comune
    - channels[cid]: { startsMin[], endsMin[], ptr[] per slot da granularity_min }
    """
    programmes = json_data.get("programmes", {})
    channels = json_data.get("channels", [])
    # minStart / maxEnd globali
    min_start = None; max_end = 0
    for arr in programmes.values():
        for p in arr:
            s = int(p.get("start_epoch", 0))
            e = int(p.get("stop_epoch", 0))
            if not min_start or s < min_start:
                min_start = s
            if e > max_end:
                max_end = e
    if min_start is None:
        raise RuntimeError("Indice: min_start assente")
    total_minutes = max(0, int((max_end - min_start) / 60000))
    g = max(1, int(granularity_min))
    slots = max(1, (total_minutes // g) + 2)

    out_channels = {}
    for ch in channels:
        cid = ch.get("id")
        arr = programmes.get(cid, [])
        n = len(arr)
        starts = [ int((p["start_epoch"] - min_start) / 60000) for p in arr ]
        ends   = [ int((p["stop_epoch"] - min_start) / 60000) for p in arr ]
        ptr = [0]*slots
        i = 0
        for slot in range(slots):
            slot_start = slot * g
            while i < n and starts[i] < slot_start:
                i += 1
            ptr[slot] = i
        out_channels[cid] = {"startsMin": starts, "endsMin": ends, "ptr": ptr}

    return {"version": 1, "minStartMs": min_start, "granularityMin": g, "channels": out_channels}

def write_xml_atomic(root: ET.Element, final_path: str):
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="epg_", suffix=".xml", dir=os.path.dirname(final_path))
    os.close(tmp_fd)
    ET.ElementTree(root).write(tmp_path, encoding="utf-8", xml_declaration=True)
    if os.path.getsize(tmp_path) == 0:
        os.remove(tmp_path)
        raise RuntimeError("XML generato vuoto")
    os.replace(tmp_path, final_path)

def write_json_atomic(data: dict, final_path: str):
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="epg_", suffix=".json", dir=os.path.dirname(final_path))
    os.close(tmp_fd)
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    if os.path.getsize(tmp_path) == 0:
        os.remove(tmp_path)
        raise RuntimeError("JSON generato vuoto")
    os.replace(tmp_path, final_path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="pipeline/epg_config.jsonc", help="Percorso file di configurazione JSONC")
    ap.add_argument("--outdir", default=None, help="Sovrascrive output.outdir da config")
    ap.add_argument("--prune-days", type=int, default=None, help="Sovrascrive prune.past_days da config (0 = nessun prune passato)")
    args = ap.parse_args()

    # JSONC -> JSON
    def strip_json_comments(text: str) -> str:
        out = []; in_str = False; in_line = False; in_block = False; esc = False; i = 0
        while i < len(text):
            ch = text[i]; nxt = text[i+1] if i+1 < len(text) else ''
            if in_line:
                if ch == '\n': in_line = False; out.append(ch)
                i += 1; continue
            if in_block:
                if ch == '*' and nxt == '/': in_block = False; i += 2
                else: i += 1
                continue
            if in_str:
                out.append(ch)
                if ch == '"' and not esc: in_str = False
                esc = (ch == '\\' and not esc)
                i += 1; continue
            if ch == '"':
                in_str = True; out.append(ch); i += 1; continue
            if ch == '/' and nxt == '/':
                in_line = True; i += 2; continue
            if ch == '/' and nxt == '*':
                in_block = True; i += 2; continue
            out.append(ch); i += 1
        return ''.join(out)

    # Carica config obbligatoria
    cfg_path = args.config
    try:
        if not os.path.exists(cfg_path):
            log(f"ERRORE: file di configurazione mancante: {cfg_path}")
            sys.exit(1)
        with open(cfg_path, 'r', encoding='utf-8') as f:
            raw = f.read()
        log(f"DEBUG: modulo json = {json}, tipo = {type(json)}")
        data = json.loads(strip_json_comments(raw))
        if not isinstance(data, dict):
            log("ERRORE: la configurazione deve essere un oggetto JSON")
            sys.exit(1)
        cfg = data
    except Exception as e:
        log(f"ERRORE: impossibile leggere/parlare la config {cfg_path}: {e}")
        sys.exit(1)

    # Defaults opzionali
    for sect in ("network", "output", "prune", "behavior"):
        if sect not in cfg or not isinstance(cfg.get(sect), dict):
            cfg[sect] = {}
        for k, v in DEFAULT_OPTIONALS.get(sect, {}).items():
            cfg[sect].setdefault(k, v)

    # Override CLI
    if args.outdir:
        cfg["output"]["outdir"] = args.outdir
    if args.prune_days is not None:
        cfg["prune"]["past_days"] = max(0, args.prune_days)

    outdir = os.path.abspath(cfg["output"]["outdir"]) or os.getcwd()
    ensure_dir(outdir)

    urls = cfg.get("urls") or DEFAULT_URLS
    user_agent = cfg["network"]["user_agent"]
    remove_compressed = bool(cfg["behavior"].get("remove_compressed", True))
    dedup = bool(cfg["behavior"].get("dedup_by_display_name", True))
    prune_enabled = bool(cfg["prune"].get("enabled", True))
    if "past_days" not in cfg["prune"]:
        log("ERRORE: manca 'prune.past_days' nella config e non è stato specificato --prune-days")
        sys.exit(1)
    past_days = int(cfg["prune"]["past_days"])
    future_days = int(cfg["prune"].get("future_days", 7))
    out_filename_xml = cfg["output"].get("filename", "epg_merged.xml")
    out_xml_path = os.path.join(outdir, out_filename_xml)
    out_json_path = os.path.join(outdir, "epg_merged.json")
    out_index_path = os.path.join(outdir, "epg_index.json")

    log("=== CONFIG ===")
    log(f"config: {os.path.abspath(cfg_path)}")
    log(f"outdir: {outdir}")
    log(f"output xml: {out_xml_path}")
    log(f"output json: {out_json_path}")
    log(f"output index: {out_index_path}")
    log(f"urls: {urls}")
    log(f"user_agent: {user_agent}")
    log(f"prune: enabled={prune_enabled} past_days={past_days} future_days={future_days}")
    log(f"behavior: remove_compressed={remove_compressed} dedup_by_display_name={dedup}")

    # Download
    gz_files = []
    for url in urls:
        fname = os.path.join(outdir, os.path.basename(url.split('?')[0]) or "source.gz")
        downloaded = download(url, fname, user_agent=user_agent)
        if downloaded:
            gz_files.append(downloaded)
        else:
            log(f"Avviso: download fallito per {url}")

    if not gz_files:
        log("ERRORE FATALE: nessun file scaricato. Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    # Decompress
    xml_files = []
    for f in gz_files:
        try:
            out = gunzip(f)
            xml_files.append(out)
            if remove_compressed:
                try: os.remove(f)
                except Exception as e_rm: log(f"Avviso: errore rimozione {f}: {e_rm}")
        except Exception as e:
            log(f"Errore decompressione {f}: {e}")

    if not xml_files:
        log("ERRORE FATALE: decompressione fallita. Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    # Parse & merge
    all_channels, all_programmes = [], []
    for xf in xml_files:
        try:
            chans, progs = parse_xmltv(xf)
            all_channels.extend(chans)
            all_programmes.extend(progs)
        except Exception as e:
            log(f"Errore parse {xf}: {e}")

    if not all_channels or not all_programmes:
        log("ERRORE FATALE: merge vuoto (0 canali o 0 programmi). Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    # Prune
    if prune_enabled and (past_days > 0 or future_days is not None):
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        past_cutoff = today - timedelta(days=past_days) if past_days > 0 else None
        future_cutoff = today + timedelta(days=future_days) if (future_days is not None and future_days >= 0) else None
        kept = []
        for p in all_programmes:
            start = parse_dt(p.get("start",""))
            stop  = parse_dt(p.get("stop",""))
            if past_cutoff and stop and stop < past_cutoff:  # vecchi
                continue
            if future_cutoff and start and start > future_cutoff:  # troppo avanti
                continue
            kept.append(p)
        log(f"Prune: rimossi={len(all_programmes)-len(kept)}  tenuti={len(kept)}")
        all_programmes = kept

    if not all_programmes:
        log("ERRORE FATALE: nessun programma dopo prune. Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    # Dedup canali e rimappa id programma
    id_map = {}
    if dedup:
        all_channels, id_map = merge_channels_prefer_logos_and_build_idmap(all_channels)

    # Costruisci root XML
    root = ET.Element("tv")
    for c in all_channels:
        root.append(c)
    if id_map:
        for p in all_programmes:
            ch_id = p.get('channel')
            if ch_id in id_map: p.set('channel', id_map[ch_id])
            root.append(p)
    else:
        for p in all_programmes: root.append(p)

    # Validazione minima
    chan_count = len(root.findall("channel"))
    prog_count = len(root.findall("programme"))
    log(f"Output previsto: canali={chan_count} programmi={prog_count}")
    if chan_count == 0 or prog_count == 0:
        log("ERRORE FATALE: output vuoto. Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    # Scrittura atomica XML e JSON
    try:
        write_xml_atomic(root, out_xml_path)
        log(f"File XMLTV scritto: {out_xml_path}")
        json_data = elementtree_to_json(root)
        if not json_data["channels"] or not json_data["programmes"]:
            raise RuntimeError("JSON trasformato vuoto")
        write_json_atomic(json_data, out_json_path)
        log(f"File JSON scritto: {out_json_path}")
        # Costruisci e scrivi l'indice
        try:
            index = build_epg_index(json_data, granularity_min=30)
            write_json_atomic(index, out_index_path)
            log(f"File Indice scritto: {out_index_path}")
        except Exception as idxerr:
            log(f"AVVISO: indice non scritto: {idxerr}")
        # Scrittura gzip
        import gzip
        gz_path = out_json_path + '.gz'
        try:
            with open(out_json_path, "rb") as f_in, gzip.open(gz_path, "wb") as f_out:
                f_out.writelines(f_in)
            log(f"File GZIP scritto: {gz_path}")
        except Exception as gzerr:
            log(f"ERRORE SCRITTURA GZIP: {gzerr}")
    except Exception as e:
        log(f"ERRORE SCRITTURA: {e}. Output non modificato.")
        log("Pipeline terminata con errori (rc=1)")
        sys.exit(1)

    log("Pipeline completata con successo (rc=0)")
    sys.exit(0)

if __name__ == "__main__":
    main()
