#!/usr/bin/env python3
"""
pipeline2.py
Scarica 3 feed .gz, decomprime, effettua merge/prune/dedup e scrive epg_merged2.json, epg_merged2.json.gz,
ep g_merged2.xml (XMLTV compatibile), epg_merged_index2.json e report_merge2.json nella cartella pipeline2.

Requisiti: requests, lxml, python-dateutil, rapidfuzz
"""
import os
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
ZZZ = os.path.join(os.path.dirname(ROOT), 'zzz') if os.path.isdir(os.path.join(os.path.dirname(ROOT), 'zzz')) else OUT

FEEDS = [
    ("it_fullitalia_full", "http://epg-guide.com/test/it_fullitalia_full.gz"),
    ("it_fatshotty_full", "https://epg-guide.com/test/it_fatshotty_full.gz"),
    ("it_sky_full", "http://epg-guide.com/test/it_sky_full.gz"),
]
MERGED_ORDER = os.path.join(os.path.dirname(ROOT), 'frontend', 'public', 'data', 'merged_order.json')

LOGFILE = os.path.join(OUT, 'pipeline2.log')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', handlers=[logging.FileHandler(LOGFILE), logging.StreamHandler(sys.stdout)])
logger = logging.getLogger('pipeline2')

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


# Load merged_order aliases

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
            for a in it.get('aliases', []) or []:
                k = normalize_name(a)
                if k:
                    alias_map[k] = cid
            # also map normalized display name of id (strip suffix .it)
            base = cid
            if base.endswith('.it'):
                base = base[:-3]
            k = normalize_name(base.replace('.', ' '))
            if k:
                alias_map[k] = cid
    except Exception as e:
        logger.warning('Could not load merged_order.json: %s', e)
    return alias_map, canonical_by_id, defaults, genre_list


# main merge logic

def merge_feeds(feed_files, out_dir):
    # load aliases
    alias_map, canonical_by_id, order_defaults, genre_list = load_merged_order_aliases(MERGED_ORDER)

    # maps
    channel_groups = {}  # canonical_id -> list of channel dicts
    oldid_to_canonical = {}

    programmes_by_channel = {}

    # read channels first pass
    for src_name, file_path in feed_files:
        logger.info('Scanning channels in %s', file_path)
        for typ, elem in iterparse_channels_and_programmes(file_path):
            if typ != 'channel':
                continue
            ch = etree.tostring(elem, encoding='utf-8').decode('utf-8')
            # parse minimal fields
            try:
                display = elem.findtext('display-name') or elem.findtext('display-name') or ''
            except Exception:
                display = ''
            norm = normalize_name(display)
            # determine canonical id
            cid = None
            if norm and norm in alias_map:
                cid = alias_map[norm]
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
            # if still no cid, check if any existing canonical matches normalized display exact
            if not cid:
                for existing in channel_groups.keys():
                    if normalize_name(existing) == norm and norm:
                        cid = existing
                        break
            if not cid:
                cid = canonical_fallback_id(display or (src_name + '-' + elem.get('id','')))
            # store mapping from original elem id (if present) to canonical
            orig_id = elem.get('id') or None
            if orig_id:
                oldid_to_canonical[orig_id] = cid
            # assemble minimal channel record
            rec = {
                'source': src_name,
                'orig_id': orig_id,
                'display_name': display,
                'norm': norm,
                'icon': (elem.find('icon').get('src') if elem.find('icon') is not None and elem.find('icon').get('src') else None),
                'raw_elem': ch,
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
            sc += len(m.get('raw_elem') or '') / 1000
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
        p['title'] = elem.findtext('title') or ''
        p['desc'] = elem.findtext('desc') or ''
        # categories might be multiple
        p['category'] = [c.text for c in elem.findall('category') if c is not None and c.text]
        # episode-num
        ep = elem.find('episode-num')
        p['episode_onscreen'] = ep.text if ep is not None else None
        ico = elem.find('icon')
        p['icon'] = ico.get('src') if ico is not None and ico.get('src') else None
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
            if orig_ch and orig_ch in oldid_to_canonical:
                mapped = oldid_to_canonical[orig_ch]
            else:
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

    converted_programmes = {}
    min_start_epoch = None
    max_stop_epoch = 0
    for cid, items in merged_programmes.items():
        converted_list = []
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
            cat = ''
            categories = p.get('category') or []
            if isinstance(categories, list) and categories:
                cat = categories[0]
            elif isinstance(categories, str):
                cat = categories
            entry = {
                'start': start_raw or '',
                'stop': stop_raw or '',
                'channel': cid,
                'title': p.get('title') or '',
                'desc': p.get('desc') or '',
                'icon': p.get('icon') or '',
                'category': cat or '',
                'episode-num': p.get('episode_onscreen') or '',
                'start_epoch': start_epoch,
                'stop_epoch': stop_epoch
            }
            converted_list.append(entry)
        converted_list.sort(key=lambda x: x['start_epoch'])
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

    # build final channels array (with aliases for merged_order2)
    final_channels_meta = {}
    for cid, meta in canonical_channels.items():
        final_channels_meta[cid] = {
            'id': cid,
            'name': pick_display_name(cid, meta),
            'icon': meta.get('icon') or '',
            'aliases': meta.get('aliases') or []
        }
    for cid in programmes_by_channel.keys():
        if cid not in final_channels_meta:
            final_channels_meta[cid] = {
                'id': cid,
                'name': cid,
                'icon': '',
                'aliases': []
            }

    # order channels by rank if available
    def channel_sort_key(cid):
        meta = canonical_by_id.get(cid, {})
        rank = meta.get('rank')
        try:
            rank_val = int(rank)
        except (TypeError, ValueError):
            rank_val = 1_000_000
        return (rank_val, final_channels_meta[cid]['name'].lower())

    ordered_channel_ids = sorted(final_channels_meta.keys(), key=channel_sort_key)
    final_channels = [{'id': final_channels_meta[cid]['id'],
                       'name': final_channels_meta[cid]['name'],
                       'icon': final_channels_meta[cid]['icon']} for cid in ordered_channel_ids]

    out_json = {
        'meta': {'generated': datetime.utcnow().isoformat() + 'Z', 'feeds': [f[0] for f in feed_files]},
        'channels': final_channels,
        'programmes': converted_programmes
    }

    # write outputs
    out_json_path = os.path.join(out_dir, 'epg_merged2.json')
    with open(out_json_path, 'w', encoding='utf-8') as fh:
        json.dump(out_json, fh, ensure_ascii=False, indent=2)

    # write index compatible with frontend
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

    index = build_index()
    with open(os.path.join(out_dir, 'epg_merged_index2.json'), 'w', encoding='utf-8') as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2)

    # optional merged_order2.json
    max_rank = 0
    for meta in canonical_by_id.values():
        try:
            r = int(meta.get('rank'))
            if r > max_rank:
                max_rank = r
        except (TypeError, ValueError):
            continue
    new_order_entries = []
    next_rank = max_rank
    fallback_genre = order_defaults.get('fallback_genre', 'altro')
    for cid in ordered_channel_ids:
        existing = canonical_by_id.get(cid) or {}
        aliases = list(dict.fromkeys((existing.get('aliases') or []) + (final_channels_meta[cid].get('aliases') or [])))
        try:
            rank_val = int(existing.get('rank'))
        except (TypeError, ValueError):
            next_rank += 1
            rank_val = next_rank
        else:
            next_rank = max(next_rank, rank_val)
        genre_val = existing.get('genre') or fallback_genre
        entry = {
            'id': cid,
            'genre': genre_val,
            'rank': rank_val,
            'aliases': aliases,
            'pin': bool(existing.get('pin', False)),
            'hidden': bool(existing.get('hidden', False)),
            'logo': existing.get('logo') or final_channels_meta[cid].get('icon', '')
        }
        new_order_entries.append(entry)
    new_order = {
        'order': new_order_entries,
        'genres': genre_list,
        'defaults': {'fallback_genre': fallback_genre}
    }
    with open(os.path.join(out_dir, 'merged_order2.json'), 'w', encoding='utf-8') as fh:
        json.dump(new_order, fh, ensure_ascii=False, indent=2)

    report = {
        'channels_input': sum(len(v) for v in channel_groups.values()),
        'channels_output': len(final_channels),
        'programmes_input': total_programmes,
        'programmes_output': sum(len(v) for v in converted_programmes.values()),
        'deduped_programmes': deduped_total
    }
    with open(os.path.join(out_dir, 'report_merge2.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)

    # create XMLTV output minimally
    tv = etree.Element('tv')
    for cid in ordered_channel_ids:
        meta = final_channels_meta[cid]
        ch = etree.SubElement(tv, 'channel', id=meta['id'])
        dn = etree.SubElement(ch, 'display-name')
        dn.text = meta['name']
        if meta.get('icon'):
            ic = etree.SubElement(ch, 'icon')
            ic.set('src', meta['icon'])
    for cid in ordered_channel_ids:
        progs = merged_programmes.get(cid, [])
        for p in progs:
            pr = etree.SubElement(tv, 'programme', start=p.get('start') or '', stop=p.get('stop') or '', channel=cid)
            t = etree.SubElement(pr, 'title')
            t.text = p.get('title')
            if p.get('desc'):
                d = etree.SubElement(pr, 'desc')
                d.text = p.get('desc')
            for cat in (p.get('category') or []):
                cc = etree.SubElement(pr, 'category')
                cc.text = cat
            if p.get('episode_onscreen'):
                en = etree.SubElement(pr, 'episode-num')
                en.text = p.get('episode_onscreen')
            if p.get('icon'):
                ic = etree.SubElement(pr, 'icon')
                ic.set('src', p.get('icon'))
    xml_path = os.path.join(out_dir, 'epg_merged2.xml')
    etree.ElementTree(tv).write(xml_path, encoding='utf-8', xml_declaration=True, pretty_print=True)
    with open(xml_path, 'rb') as f_in, gzip.open(xml_path + '.gz', 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out)

    logger.info('Wrote outputs to %s', out_dir)


if __name__ == '__main__':
    # prepare downloads
    files = []
    for short, url in FEEDS:
        gz_path = os.path.join(OUT, f'{short}.gz')
        xml_path = os.path.join(OUT, f'{short}.xml')
        try:
            download_feed(url, gz_path)
            decompress_gz(gz_path, xml_path)
            files.append((short, xml_path))
        except Exception as e:
            logger.warning('Feed %s failed: %s', url, e)
    if not files:
        logger.error('No feeds available, aborting')
        sys.exit(1)
    merge_feeds(files, OUT)
    logger.info('Done')

