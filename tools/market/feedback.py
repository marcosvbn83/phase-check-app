"""Weekly check of data-problem reports. Opens an issue in the private data repo when something needs a look.

Needs SUPABASE_URL, SUPABASE_SECRET and DATA_REPO_TOKEN. Without them it does nothing.
Prints only totals: this log is public, the reports are not.
"""
import collections, os, sys
from datetime import datetime, timedelta, timezone

import requests

URL = os.environ.get('SUPABASE_URL', '').rstrip('/')
KEY = os.environ.get('SUPABASE_SECRET', '')
GH = os.environ.get('DATA_REPO_TOKEN', '')
REPO = 'marcosvbn83/phase-check-data'
MANY = 3  # reports about one asset in a week that open an issue


def main():
    if not (URL and KEY):
        print('Feedback: not switched on yet')
        return
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec='seconds')
    r = requests.get(f'{URL}/rest/v1/feedback', params={'select': 'sym,item,note,app,created_at', 'created_at': f'gte.{since}',
                     'order': 'created_at.desc'}, headers={'apikey': KEY, 'Authorization': f'Bearer {KEY}'}, timeout=30)
    if r.status_code != 200:
        print('Feedback: could not read reports, HTTP', r.status_code)
        return
    rows = r.json()
    print(f'Feedback: {len(rows)} reports this week')
    by = collections.defaultdict(list)
    for x in rows:
        by[x['sym']].append(x)
    flag = {s: v for s, v in by.items() if len(v) >= MANY or any(x['item'] == 'results' for x in v)}
    if not flag:
        return
    if not GH:
        print('Feedback: something needs a look, but DATA_REPO_TOKEN is missing')
        return
    week = datetime.now(timezone.utc).strftime('%d %b %Y')
    lines = [f'Reports from the 7 days up to {week}. Assets with {MANY}+ reports, or any report about results.', '',
             '| Asset | Reports | What | Notes |', '|---|---|---|---|']
    for s, v in sorted(flag.items(), key=lambda kv: -len(kv[1])):
        what = ', '.join(f'{k} ×{n}' for k, n in collections.Counter(x['item'] for x in v).most_common())
        notes = ' · '.join((x['note'] or '').replace('|', '/').replace('\n', ' ')[:120] for x in v if x.get('note'))[:600]
        lines.append(f'| {s} | {len(v)} | {what} | {notes} |')
    lines += ['', f'All reports this week: {len(rows)}. Made by the weekly market job.']
    title = f'Data problems reported: {", ".join(sorted(flag))[:80]} ({week})'
    g = requests.post(f'https://api.github.com/repos/{REPO}/issues', json={'title': title, 'body': '\n'.join(lines), 'labels': ['feedback']},
                      headers={'Authorization': f'Bearer {GH}', 'Accept': 'application/vnd.github+json'}, timeout=30)
    print('Feedback: issue opened' if g.status_code == 201 else f'Feedback: could not open issue, HTTP {g.status_code}')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # never fails the market job
        print('Feedback check failed:', type(e).__name__, file=sys.stderr)
