#!/usr/bin/env python3
# Esecuzione (PowerShell):
# cd C:\epg\chatgpt\epg\v8\pipeline2
# Opzione A (consigliata, non necessita di attivare la shell):
# C:\epg\chatgpt\epg\v8\pipeline2\.venv\Scripts\python.exe C:\epg\chatgpt\epg\v8\pipeline2\pipeline2.py
# Opzione B (attiva la virtualenv nella sessione, poi esegui):
# .\.venv\Scripts\Activate.ps1
# python pipeline2.py
# I file di output vengono salvati in C:\epg\chatgpt\epg\v8\frontend\public\data

"""pipeline2.py
Scarica 2 feed .gz, li decomprime, li normalizza, rimuove duplicati e genera i file per il frontend.

Output principali:
- epg_merged_raw.json (versione completa)
- epg_merged.json (versione snella per il frontend)
- epg_merged_index.json (indice temporale)
- epg_merged.xml / epg_merged.xml.gz (XMLTV compatibile)
- report_merge.json (statistiche e lista file prodotti)
- pipeline2.log (sovrascritto a ogni run)
"""
import os
import re
import sys
import shutil
import gzip
import json
import hashlib
import logging
from io import BytesIO, TextIOWrapper
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import requests
from lxml import etree
from dateutil import parser as dtparser
from rapidfuzz import fuzz

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT)
DATA_DIR = os.path.join(os.path.dirname(ROOT), 'frontend', 'public', 'data')
ZZZ = os.path.join(os.path.dirname(ROOT), 'zzz') if os.path.isdir(os.path.join(os.path.dirname(ROOT), 'zzz')) else OUT

FEEDS = [
    ("it_fatshotty_full", "https://epg-guide.com/test/it_fatshotty_full.gz"),
    ("it_sky_full", "http://epg-guide.com/test/it_sky_full.gz"),
]
MERGED_ORDER = os.path.join(os.path.dirname(ROOT), 'frontend', 'public', 'data', 'merged_order.json')
LCN_DTT_PATH = os.path.join(ROOT, 'LCN DTT.txt')

LOGFILE = os.path.join(ROOT, 'pipeline2.log')

logger = logging.getLogger('pipeline2')
logger.setLevel(logging.INFO)
logger.handlers.clear()

_formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
_file_handler = logging.FileHandler(LOGFILE, mode='w', encoding='utf-8')
_file_handler.setFormatter(_formatter)
_console_handler = logging.StreamHandler(sys.stdout)
_console_handler.setFormatter(_formatter)

logger.addHandler(_file_handler)
logger.addHandler(_console_handler)
logger.propagate = False

# Parameters based on your choices
FUZZY_THRESHOLD = 85  # percent
PRUNE_PAST = -1  # days
PRUNE_FUTURE = 7  # days
FALLBACK_SUFFIX = '.it'
INCLUDE_PROVENANCE = False  # per scelta


# utils
def normalize_name(s: str) -> str:
    if not s:
        return ''
    s = s.strip().lower()
    # remove diacritics
    import unicodedata
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    # replace punctuation with space
    import re
    s = re.sub(r"[^\w\s]", ' ', s, flags=re.UNICODE)
    s = re.sub(r"\s+", ' ', s)
    return s.strip()


def normalize_channel_id_key(s: str) -> str:
    if not s:
        return ''
    return s.strip().lower()


def slugify(s: str) -> str:
    s = normalize_name(s)
    s = s.replace(' ', '-')
    if not s:
        s = 'channel'
    return s


def short_hash(s: str, length=6) -> str:
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:length]


def canonical_fallback_id(display_name: str) -> str:
    return f"{slugify(display_name)}-{short_hash(display_name)}{FALLBACK_SUFFIX}"


# IO helpers

def element_to_dict(elem):
    """Serialize an lxml element (recursively) into JSON-compatible dict."""
    if elem is None:
        return None
    return {
        'tag': elem.tag,
        'attributes': {k: v for k, v in elem.attrib.items()},
        'text': elem.text or '',
        'tail': elem.tail or '',
        'children': [element_to_dict(child) for child in elem]
    }


def dict_to_element(node):
    """Recreate an lxml element from the dictionary format returned by element_to_dict."""
    if not node:
        return None
    el = etree.Element(node.get('tag', ''), attrib=dict(node.get('attributes', {})))
    text = node.get('text')
    if text:
        el.text = text
    for child in node.get('children') or []:
        child_el = dict_to_element(child)
        if child_el is not None:
            el.append(child_el)
    tail = node.get('tail')
    if tail:
        el.tail = tail
    return el

def download_feed(url: str, dest_path: str, timeout=30):
    logger.info('Downloading %s -> %s', url, dest_path)
    r = requests.get(url, stream=True, timeout=timeout)
    r.raise_for_status()
    with open(dest_path, 'wb') as fh:
        for chunk in r.iter_content(1024 * 64):
            if chunk:
                fh.write(chunk)
    return dest_path


def decompress_gz(src_path: str, dest_path: str):
    logger.info('Decompressing %s -> %s', src_path, dest_path)
    with gzip.open(src_path, 'rb') as f_in, open(dest_path, 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out)
    return dest_path


# parsing streaming

def iterparse_channels_and_programmes(xml_path):
    """Yield channels and programmes as Element objects (not yet serialized)."""
    context = etree.iterparse(xml_path, events=('end',), recover=True)
    for event, elem in context:
        if elem.tag == 'channel':
            yield ('channel', elem)
            elem.clear()
        elif elem.tag == 'programme':
            yield ('programme', elem)
            elem.clear()
    del context


def load_merged_order_aliases(path):
    alias_map = {}
    canonical_by_id = {}
    defaults = {}
    genre_list = []
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            j = json.load(fh)
        defaults = j.get('defaults', {}) or {}
        genre_list = j.get('genres', []) or []
        for it in j.get('order', []):
            cid = it.get('id')
            if not cid:
                continue
            canonical_by_id[cid] = it
            display_name = it.get('display-name')

            def register_alias(value):
                if not value:
                    return
                norm_val = normalize_name(value)
                if not norm_val:
                    return
                alias_map[norm_val] = cid
                compact = norm_val.replace(' ', '')
                if compact:
                    alias_map.setdefault(compact, cid)

            def register_variants(value):
                if not value:
                    return
                register_alias(value)
                camel_split = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', value)
                if camel_split != value:
                    register_alias(camel_split)
                dotted = value.replace('.', ' ')
                if dotted != value:
                    register_alias(dotted)

            register_variants(cid)
            register_variants(display_name)
            for a in it.get('aliases', []) or []:
                register_variants(a)
    except Exception as e:
        logger.warning('Could not load merged_order.json: %s', e)
    return alias_map, canonical_by_id, defaults, genre_list


def apply_lcn_ranks(path, alias_map, canonical_by_id):
    """Aggiorna i rank dei canali usando la lista LCN DTT."""
    if not os.path.exists(path):
        return {}
    lcn_ranks = {}
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            for line in fh:
                if ':' not in line:
                    continue
                left, right = line.split(':', 1)
                left = left.strip()
                right = right.strip()
                if not left.isdigit() or not right:
                    continue
                rank_val = int(left)
                target_norm = normalize_name(right)
                cid = alias_map.get(target_norm)
                if not cid:
                    best_cid = None
                    best_score = 0
                    for alias_norm, candidate_cid in alias_map.items():
                        score = fuzz.ratio(target_norm, alias_norm)
                        if score > best_score:
                            best_score = score
                            best_cid = candidate_cid
                    if best_score < 80:
                        continue
                    cid = best_cid
                existing_rank = lcn_ranks.get(cid)
                if existing_rank is None or rank_val < existing_rank:
                    lcn_ranks[cid] = rank_val
    except Exception as exc:  # noqa: BLE001
        logger.warning('Impossibile interpretare LCN DTT: %s', exc)
        return {}
    for cid, rank_val in lcn_ranks.items():
        canonical_by_id.setdefault(cid, {})['rank'] = rank_val
    return lcn_ranks


# main merge logic

def merge_feeds(feed_files, out_dir):
    # load aliases
    alias_map, canonical_by_id, order_defaults, genre_list = load_merged_order_aliases(MERGED_ORDER)
    canonical_id_lookup = {normalize_channel_id_key(cid): cid for cid in canonical_by_id}
    apply_lcn_ranks(LCN_DTT_PATH, alias_map, canonical_by_id)

    # try to capture the root <tv> from the first feed so we can preserve generator-info-* and other
    # header-level nodes when rebuilding the merged XML
    tv_raw = None
    try:
        first_path = feed_files[0][1]
        tree = etree.parse(first_path)
        root = tree.getroot()
        if root is not None and root.tag == 'tv':
            tv_raw = element_to_dict(root)
    except Exception:
        tv_raw = None

    # maps
    channel_groups = {}  # canonical_id -> list of channel dicts
    oldid_to_canonical = {}
    oldid_normalized_to_canonical = {}
    dynamic_id_lookup = {}

    programmes_by_channel = {}

    # read channels first pass
    for src_name, file_path in feed_files:
        logger.info('Scanning channels in %s', file_path)
        for typ, elem in iterparse_channels_and_programmes(file_path):
            if typ != 'channel':
                continue
            raw_bytes = etree.tostring(elem, encoding='utf-8')
            raw_len = len(raw_bytes or b'')
            raw_dict = element_to_dict(elem)
            # parse minimal fields
            try:
                display = elem.findtext('display-name') or elem.findtext('display-name') or ''
            except Exception:
                display = ''
            norm = normalize_name(display)
            # determine canonical id
            cid = None
            orig_id = elem.get('id') or None
            if orig_id:
                norm_key = normalize_channel_id_key(orig_id)
                cid = canonical_id_lookup.get(norm_key)
                if not cid:
                    orig_norm = normalize_name(orig_id.replace('.', ' '))
                    if orig_norm:
                        cid = alias_map.get(orig_norm) or alias_map.get(orig_norm.replace(' ', ''))
            if not cid and norm:
                cid = alias_map.get(norm) or alias_map.get(norm.replace(' ', ''))
            # fuzzy if not exact
            if not cid and norm:
                best = None
                best_score = 0
                for a_norm, a_cid in alias_map.items():
                    score = fuzz.ratio(norm, a_norm)
                    if score > best_score:
                        best_score = score
                        best = a_cid
                if best_score >= FUZZY_THRESHOLD:
                    cid = best
            if not cid and orig_id:
                norm_key = normalize_channel_id_key(orig_id)
                cid = dynamic_id_lookup.get(norm_key)
                if not cid:
                    cid = orig_id.strip()
                    if cid:
                        dynamic_id_lookup[norm_key] = cid
                    else:
                        cid = None
            # if still no cid, check if any existing canonical matches normalized display exact
            if not cid:
                for existing in channel_groups.keys():
                    if normalize_name(existing) == norm and norm:
                        cid = existing
                        break
            if not cid:
                cid = canonical_fallback_id(display or (src_name + '-' + elem.get('id','')))
            # store mapping from original elem id (if present) to canonical
            if orig_id:
                oldid_to_canonical[orig_id] = cid
                oldid_normalized_to_canonical[normalize_channel_id_key(orig_id)] = cid
            # assemble minimal channel record
            rec = {
                'source': src_name,
                'orig_id': orig_id,
                'display_name': display,
                'norm': norm,
                'icon': (elem.find('icon').get('src') if elem.find('icon') is not None and elem.find('icon').get('src') else None),
                'raw': raw_dict,
                'raw_len': raw_len,
            }
            channel_groups.setdefault(cid, []).append(rec)

    # reduce channel groups to canonical channel
    canonical_channels = {}
    for cid, members in channel_groups.items():
        # pick the richest member by: has icon, has longer display_name, more fields in raw_elem
        def score_member(m):
            sc = 0
            if m.get('icon'):
                sc += 50
            if m.get('display_name'):
                sc += len(m.get('display_name')) / 10
            sc += (m.get('raw_len') or 0) / 1000
            return sc
        best = max(members, key=score_member)
        aliases = []
        for m in members:
            if m.get('display_name') and m.get('display_name') not in aliases:
                aliases.append(m.get('display_name'))
        canonical_channels[cid] = {
            'id': cid,
            'display_name': best.get('display_name') or (members[0].get('display_name') if members else cid),
            'aliases': aliases,
            'icon': best.get('icon'),
            'raw': best.get('raw'),
        }

    # parse programmes and remap channel ids
    now = datetime.now(timezone.utc)
    start_cut = now + timedelta(days=PRUNE_PAST)
    end_cut = now + timedelta(days=PRUNE_FUTURE)

    def programme_to_dict(elem):
        # elem is an Element 'programme'
        p = {}
        p['start'] = elem.get('start')
        p['stop'] = elem.get('stop')
        p['channel_orig'] = elem.get('channel')
        p['attributes'] = dict(elem.attrib)
        p['title'] = elem.findtext('title') or ''
        p['desc'] = elem.findtext('desc') or ''
        # categories might be multiple
        p['category'] = [c.text for c in elem.findall('category') if c is not None and c.text]
        # episode-num and its 'system' attribute
        ep = elem.find('episode-num')
        p['episode_onscreen'] = ep.text if ep is not None else None
        p['episode_num_system'] = ep.get('system') if ep is not None and ep.get('system') else None
        ico = elem.find('icon')
        p['icon'] = ico.get('src') if ico is not None and ico.get('src') else None
        p['raw'] = element_to_dict(elem)
        return p

    total_programmes = 0
    for src_name, file_path in feed_files:
        logger.info('Parsing programmes in %s', file_path)
        for typ, elem in iterparse_channels_and_programmes(file_path):
            if typ != 'programme':
                continue
            total_programmes += 1
            try:
                pd = programme_to_dict(elem)
            except Exception as e:
                logger.warning('Failed to parse programme: %s', e)
                continue
            # map channel
            orig_ch = pd.get('channel_orig')
            mapped = None
            if orig_ch:
                mapped = oldid_to_canonical.get(orig_ch)
                if not mapped:
                    mapped = oldid_normalized_to_canonical.get(normalize_channel_id_key(orig_ch))
            if not mapped:
                # try display-name inside channel reference? fallback: try to find a canonical by name heuristics
                # we skip deep heuristics here; create fallback id
                mapped = canonical_fallback_id(orig_ch or (src_name + '-unknown'))
            # prune by date (parse but keep original strings)
            keep = True
            try:
                if pd.get('stop'):
                    st = dtparser.parse(pd.get('stop'))
                    if st < start_cut:
                        keep = False
                if pd.get('start'):
                    st2 = dtparser.parse(pd.get('start'))
                    if st2 > end_cut:
                        keep = False
            except Exception:
                # if cannot parse, keep but log
                logger.debug('Could not parse programme times: %s', pd.get('start'))
            if not keep:
                continue
            # init channel list
            programmes_by_channel.setdefault(mapped, [])
            pd['channel'] = mapped
            # preserve original attributes before we mutate them for canonical output
            if pd.get('raw') and isinstance(pd.get('raw').get('attributes'), dict):
                # keep a copy of original attributes (if any)
                pd['raw']['orig_attributes'] = dict(pd['raw'].get('attributes') or {})
                pd['raw']['attributes']['channel'] = mapped
                pd['raw']['attributes']['start'] = pd.get('start') or ''
                pd['raw']['attributes']['stop'] = pd.get('stop') or ''
            programmes_by_channel[mapped].append(pd)

    logger.info('Total programmes parsed: %d', total_programmes)

    # dedup programmes per channel (strict)
    def normalize_title(t):
        return normalize_name(t or '')

    def programme_hash_key(p):
        # strict dedup key: normalized title + episode + start/stop
        key = (normalize_title(p.get('title')), p.get('episode_onscreen') or '', p.get('start') or '', p.get('stop') or '')
        return '|'.join(key)

    merged_programmes = {}
    deduped_total = 0
    for cid, items in programmes_by_channel.items():
        seen = {}
        merged_list = []
        for p in items:
            key = programme_hash_key(p)
            if key in seen:
                # merge fields choosing richer
                existing = seen[key]
                # choose icon
                if not existing.get('icon') and p.get('icon'):
                    existing['icon'] = p.get('icon')
                # choose episode
                if not existing.get('episode_onscreen') and p.get('episode_onscreen'):
                    existing['episode_onscreen'] = p.get('episode_onscreen')
                # choose desc longer
                if len(p.get('desc','')) > len(existing.get('desc','')):
                    existing['desc'] = p.get('desc')
                # categories union
                existing['category'] = list(dict.fromkeys((existing.get('category') or []) + (p.get('category') or [])))
                deduped_total += 1
            else:
                seen[key] = p
                merged_list.append(p)
        merged_programmes[cid] = merged_list

    def to_epoch(label: str):
        if not label:
            return None
        try:
            dt = dtparser.parse(label)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1000)
        except Exception:
            return None

    def update_programme_element(elem, entry):
        """Mutate an lxml <programme> element so that it reflects the merged fields."""
        # ensure start/stop/channel already set by caller
        # title
        titles = elem.findall('title')
        if titles:
            titles[0].text = entry['title']
            for extra in titles[1:]:
                elem.remove(extra)
        else:
            t = etree.SubElement(elem, 'title')
            t.text = entry['title']

        # desc
        desc_el = elem.find('desc')
        if entry['desc']:
            if desc_el is None:
                desc_el = etree.SubElement(elem, 'desc')
            desc_el.text = entry['desc']
        elif desc_el is not None:
            elem.remove(desc_el)

        # category list (preserve existing attributes when possible)
        categories = entry.get('categories') or ([entry['category']] if entry['category'] else [])
        existing_cats = elem.findall('category')
        for idx, text in enumerate(categories):
            if idx < len(existing_cats):
                existing_cats[idx].text = text
            else:
                new_cat = etree.SubElement(elem, 'category')
                new_cat.text = text
        for extra in existing_cats[len(categories):]:
            elem.remove(extra)

        # episode num
        ep_text = entry.get('episode-num')
        ep_system = entry.get('system')
        ep_el = elem.find('episode-num')
        if ep_text:
            if ep_el is None:
                ep_el = etree.SubElement(elem, 'episode-num')
            ep_el.text = ep_text
            if ep_system:
                ep_el.set('system', ep_system)
            elif 'system' in ep_el.attrib:
                del ep_el.attrib['system']
        elif ep_el is not None:
            elem.remove(ep_el)

        # icon
        icon_url = entry.get('icon')
        icon_el = elem.find('icon')
        if icon_url:
            if icon_el is None:
                icon_el = etree.SubElement(elem, 'icon')
            icon_el.set('src', icon_url)
        elif icon_el is not None:
            elem.remove(icon_el)

    converted_programmes = {}
    programme_elements = {}
    min_start_epoch = None
    max_stop_epoch = 0
    for cid, items in merged_programmes.items():
        converted_list = []
        element_pairs = []
        for p in items:
            start_raw = p.get('start')
            stop_raw = p.get('stop')
            start_epoch = to_epoch(start_raw)
            stop_epoch = to_epoch(stop_raw)
            if start_epoch is None or stop_epoch is None:
                continue
            if stop_epoch <= start_epoch:
                continue
            if min_start_epoch is None or start_epoch < min_start_epoch:
                min_start_epoch = start_epoch
            if stop_epoch > max_stop_epoch:
                max_stop_epoch = stop_epoch
            categories = p.get('category') or []
            if isinstance(categories, list):
                categories_list = categories
            elif isinstance(categories, str):
                categories_list = [categories] if categories else []
            else:
                categories_list = []
            cat = categories_list[0] if categories_list else ''
            entry = {
                'start': start_raw or '',
                'stop': stop_raw or '',
                'channel': cid,
                'channel_orig': p.get('channel_orig') or '',
                'title': p.get('title') or '',
                'desc': p.get('desc') or '',
                'icon': p.get('icon') or '',
                'category': cat or '',
                'categories': categories_list,
                'episode-num': p.get('episode_onscreen') or '',
                'system': p.get('episode_num_system') or '',
                'start_epoch': start_epoch,
                'stop_epoch': stop_epoch,
                'attributes': p.get('attributes') or {},
                'raw': p.get('raw')
            }
            converted_list.append(entry)
            raw_dict = p.get('raw')
            if raw_dict:
                elem = dict_to_element(raw_dict)
            else:
                elem = etree.Element('programme')
            elem.set('start', entry['start'])
            elem.set('stop', entry['stop'])
            elem.set('channel', cid)
            update_programme_element(elem, entry)
            element_pairs.append((start_epoch, stop_epoch, elem))

        converted_list.sort(key=lambda x: x['start_epoch'])
        element_pairs.sort(key=lambda x: (x[0], x[1]))
        programme_elements[cid] = [elem for _, _, elem in element_pairs]
        if converted_list:
            converted_programmes[cid] = converted_list

    # helper to choose human-readable name
    def pick_display_name(cid, meta):
        order_entry = canonical_by_id.get(cid) or {}
        candidates = []
        for alias in order_entry.get('aliases', []) or []:
            if alias:
                candidates.append(alias.strip())
        if meta.get('display_name'):
            candidates.insert(0, meta['display_name'].strip())
        candidates.append(cid)
        for cand in candidates:
            if not cand:
                continue
            if cand.lower() == cid.lower():
                continue
            if cand.lower().endswith('.it'):
                base = cand[:-3]
                if base:
                    return base
            return cand
        last = candidates[0] if candidates else cid
        if last.lower().endswith('.it'):
            return last[:-3]
        return last

    final_channels_meta = {}

    def parse_numeric_rank(display_entries):
        """Estrae il rank numerico dai display-name composti solo da cifre."""
        ranks = []
        for entry in display_entries:
            text = (entry.get('text') or '').strip()
            if text.isdigit():
                try:
                    ranks.append(int(text))
                except ValueError:
                    continue
        return min(ranks) if ranks else None

    for cid, meta in canonical_channels.items():
        raw_node = meta.get('raw')
        display_variants = []
        if raw_node:
            for child in raw_node.get('children', []):
                if child and child.get('tag') == 'display-name':
                    display_variants.append({
                        'text': child.get('text', ''),
                        'attributes': child.get('attributes', {})
                    })
        numeric_rank = parse_numeric_rank(display_variants)
        canonical_rank = canonical_by_id.get(cid, {}).get('rank')
        final_channels_meta[cid] = {
            'id': cid,
            'name': pick_display_name(cid, meta),
            'icon': meta.get('icon') or '',
            'aliases': meta.get('aliases') or [],
            'display_names': display_variants,
            'raw': raw_node,
            'numeric_rank': numeric_rank,
            'canonical_rank': canonical_rank,
            'rank': canonical_rank if canonical_rank is not None else numeric_rank
        }

    for cid in programmes_by_channel.keys():
        if cid not in final_channels_meta:
            final_channels_meta[cid] = {
                'id': cid,
                'name': cid,
                'icon': '',
                'aliases': [],
                'display_names': [],
                'raw': None,
                'numeric_rank': None,
                'canonical_rank': None,
                'rank': None
            }

    def channel_sort_key(cid):
        rank_val = final_channels_meta[cid].get('rank')
        if rank_val is None:
            rank_val = 1_000_000
        return (rank_val, final_channels_meta[cid]['name'].lower())

    ordered_channel_ids = sorted(final_channels_meta.keys(), key=channel_sort_key)
    final_channels = []
    for cid in ordered_channel_ids:
        meta = final_channels_meta[cid]
        final_channels.append({
            'id': meta['id'],
            'name': meta['name'],
            'icon': meta['icon'],
            'aliases': meta.get('aliases', []),
            'display_names': meta.get('display_names', []),
            'raw': meta.get('raw'),
            'rank': meta.get('rank')
        })

    generated_ts = datetime.utcnow().isoformat() + 'Z'
    feeds_used = [f[0] for f in feed_files]

    raw_json = {
        'meta': {'generated': generated_ts, 'feeds': feeds_used},
        'tv_raw': tv_raw,
        'channels': final_channels,
        'programmes': converted_programmes
    }

    output_files = []

    raw_json_path = os.path.join(out_dir, 'epg_merged_raw.json')
    with open(raw_json_path, 'w', encoding='utf-8') as fh:
        json.dump(raw_json, fh, ensure_ascii=False, indent=2)
    logger.info('Wrote %s', raw_json_path)
    output_files.append(raw_json_path)

    slim_channels = [{'id': c['id'], 'display-name': c['name'], 'icon': c.get('icon', ''), 'rank': c.get('rank')} for c in final_channels]
    slim_programmes = {}
    for cid, items in converted_programmes.items():
        slim_list = []
        for item in items:
                slim_list.append({
                    'channel': cid,
                    'start': item['start'],
                    'stop': item['stop'],
                    'start_epoch': item['start_epoch'],
                    'stop_epoch': item['stop_epoch'],
                    'title': item['title'],
                    'desc': item['desc'],
                    'category': item['category'],
                    'episode-num': item['episode-num'],
                    'system': item.get('system', ''),
                    'icon': item['icon']
                })
        slim_programmes[cid] = slim_list

    slim_json = {
        'meta': {'generated': generated_ts, 'feeds': feeds_used},
        'channels': slim_channels,
        'programmes': slim_programmes
    }

    slim_json_path = os.path.join(out_dir, 'epg_merged.json')
    with open(slim_json_path, 'w', encoding='utf-8') as fh:
        json.dump(slim_json, fh, ensure_ascii=False, indent=2)
    logger.info('Wrote %s', slim_json_path)
    output_files.append(slim_json_path)

    def build_index():
        if min_start_epoch is None:
            return {'version': 1, 'minStartMs': 0, 'granularityMin': 30, 'channels': {}}
        granularity = 30
        total_minutes = max(0, int((max_stop_epoch - min_start_epoch) / 60000))
        slots = max(1, (total_minutes // granularity) + 2)
        channels_index = {}
        for cid in ordered_channel_ids:
            arr = converted_programmes.get(cid, [])
            starts = [int((p['start_epoch'] - min_start_epoch) / 60000) for p in arr]
            ends = [int((p['stop_epoch'] - min_start_epoch) / 60000) for p in arr]
            ptr = [0] * slots
            i = 0
            n = len(starts)
            for slot in range(slots):
                slot_start = slot * granularity
                while i < n and starts[i] < slot_start:
                    i += 1
                ptr[slot] = i
            channels_index[cid] = {'startsMin': starts, 'endsMin': ends, 'ptr': ptr}
        return {'version': 1, 'minStartMs': min_start_epoch, 'granularityMin': granularity, 'channels': channels_index}

    index_path = os.path.join(out_dir, 'epg_merged_index.json')
    index = build_index()
    with open(index_path, 'w', encoding='utf-8') as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2)
    logger.info('Wrote %s', index_path)
    output_files.append(index_path)

    # rebuild tv root from tv_raw if available so we preserve generator-info-* and other header nodes
    if tv_raw:
        tv = dict_to_element(tv_raw)
        # ensure tag is 'tv'
        if tv is None or tv.tag != 'tv':
            tv = etree.Element('tv')
        # remove existing channel and programme children and append canonical ones
        # (we remove by creating a new list to avoid modifying while iterating)
        for child in list(tv):
            if child.tag in ('channel', 'programme'):
                tv.remove(child)
    else:
        tv = etree.Element('tv')

    for cid in ordered_channel_ids:
        meta = final_channels_meta[cid]
        raw_dict = meta.get('raw')
        ch_elem = dict_to_element(raw_dict) if raw_dict else None
        if ch_elem is None or ch_elem.tag != 'channel':
            ch_elem = etree.Element('channel')
        ch_elem.set('id', meta['id'])
        if ch_elem.find('display-name') is None:
            dn = etree.SubElement(ch_elem, 'display-name')
            dn.text = meta['name']
        if meta.get('icon'):
            icon_el = ch_elem.find('icon')
            if icon_el is None:
                icon_el = etree.SubElement(ch_elem, 'icon')
            icon_el.set('src', meta['icon'])
        tv.append(ch_elem)

    for cid in ordered_channel_ids:
        for elem in programme_elements.get(cid, []):
            tv.append(elem)

    xml_path = os.path.join(out_dir, 'epg_merged.xml')
    with open(xml_path, 'wb') as fh:
        fh.write(b'<?xml version="1.0" encoding="utf-8"?>')
        etree.ElementTree(tv).write(fh, encoding='utf-8', xml_declaration=False, pretty_print=False)
    logger.info('Wrote %s', xml_path)
    output_files.append(xml_path)
    with open(xml_path, 'rb') as f_in, gzip.open(xml_path + '.gz', 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out)
    gz_path = xml_path + '.gz'
    logger.info('Wrote %s', gz_path)
    output_files.append(gz_path)

    report_path = os.path.join(out_dir, 'report_merge.json')
    report_output_files = output_files + [report_path]
    report = {
        'channels_input': sum(len(v) for v in channel_groups.values()),
        'channels_output': len(final_channels),
        'programmes_input': total_programmes,
        'programmes_output': sum(len(v) for v in converted_programmes.values()),
        'deduped_programmes': deduped_total,
        'output_files': report_output_files
    }
    with open(report_path, 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    logger.info('Wrote %s', report_path)

    logger.info('Wrote outputs to %s', out_dir)


if __name__ == '__main__':
    # prepare downloads
    os.makedirs(DATA_DIR, exist_ok=True)
    files = []
    for short, url in FEEDS:
        gz_path = os.path.join(DATA_DIR, f'{short}.gz')
        xml_path = os.path.join(DATA_DIR, f'{short}.xml')
        try:
            download_feed(url, gz_path)
            decompress_gz(gz_path, xml_path)
            try:
                os.remove(gz_path)
            except OSError:
                logger.warning('Impossibile eliminare %s', gz_path)
            files.append((short, xml_path))
        except Exception as e:
            logger.warning('Feed %s failed: %s', url, e)
    if not files:
        logger.error('No feeds available, aborting')
        sys.exit(1)
    merge_feeds(files, DATA_DIR)
    logger.info('Done')

