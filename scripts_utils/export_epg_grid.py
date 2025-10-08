import json
import csv
from datetime import datetime

INPUT_PATH = 'frontend/public/data/epg_merged.json'
OUTPUT_PATH = 'scripts_utils/epg_grid_export.csv'

# Limite: programmi che iniziano prima delle 6AM del 06/10/2025
LIMIT_DT = datetime(2025, 10, 6, 6, 0, 0)
LIMIT_TS = int(LIMIT_DT.timestamp() * 1000)

def main():
    with open(INPUT_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    rows = []
    for channel, programmes in data.get('programmes', {}).items():
        for p in programmes:
            start_epoch = p.get('start_epoch')
            stop_epoch = p.get('stop_epoch')
            title = p.get('title')
            desc = p.get('desc')
            icon = p.get('icon')
            category = p.get('category')
            episode_num = p.get('episode-num')
            channel_id = p.get('channel')
            if start_epoch is not None and start_epoch < LIMIT_TS:
                start_dt = datetime.fromtimestamp(start_epoch/1000)
                stop_dt = datetime.fromtimestamp(stop_epoch/1000) if stop_epoch else ''
                rows.append([
                    start_dt.strftime('%Y-%m-%d'),
                    title,
                    start_dt.strftime('%H:%M'),
                    stop_dt.strftime('%H:%M') if stop_epoch else '',
                    channel_id,
                    desc,
                    icon,
                    category,
                    episode_num
                ])

    # Ordina per data, ora, titolo
    rows.sort(key=lambda r: (r[0], r[2], r[1]))

    with open(OUTPUT_PATH, 'w', encoding='utf-8', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['Data', 'Titolo', 'Ora Inizio', 'Ora Fine', 'Canale'])
        writer.writerows(rows)
    print(f"CSV scritto su {OUTPUT_PATH}")

if __name__ == '__main__':
    main()
