import json
from datetime import datetime, timedelta

INPUT_PATH = 'frontend/public/data/epg_merged.json'
OUTPUT_PATH = 'scripts_utils/old_programmes_report.txt'

def main():
    with open(INPUT_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    now = datetime.now()
    yesterday = now - timedelta(days=1)
    midnight_yesterday = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
    midnight_ts = int(midnight_yesterday.timestamp() * 1000)

    count = 0
    results = []
    for channel, programmes in data.get('programmes', {}).items():
        for p in programmes:
            start = p.get('s')
            end = p.get('e')
            if start is not None and end is not None:
                if start < midnight_ts and end < midnight_ts:
                    count += 1
                    results.append({
                        'channel': channel,
                        'title': p.get('t'),
                        'start': start,
                        'end': end
                    })
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as out:
        out.write(f"Programmi che iniziano e finiscono prima delle 24 di ieri: {count}\n")
        for r in results:
            start_dt = datetime.fromtimestamp(r['start']/1000)
            end_dt = datetime.fromtimestamp(r['end']/1000)
            start_str = start_dt.strftime('%Y-%m-%d %H:%M')
            end_str = end_dt.strftime('%Y-%m-%d %H:%M')
            out.write(f"{start_str} - {end_str} | {r['channel']} | {r['title']}\n")
    print(f"Report scritto su {OUTPUT_PATH}")

if __name__ == '__main__':
    main()
