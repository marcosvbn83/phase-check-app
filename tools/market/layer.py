# Weekly market layer job.
"""Weekly market layer: S&P 500 + Nasdaq-100 fundamentals from SEC EDGAR, crypto MVRV.

Usage: python layer.py OUT_DIR
Writes OUT_DIR/v1/index.json, OUT_DIR/v1/co/<TICKER>.json, OUT_DIR/v1/crypto.json,
OUT_DIR/v1/health.json. Anything that fails keeps last week's file (the layer is never emptied).
"""
import io, json, os, sys, time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(__file__))
import edgar

OUT = os.path.join(sys.argv[1] if len(sys.argv) > 1 else 'out', 'v1')
CONTACT = os.environ.get('SEC_CONTACT', '').strip()
UA_WEB = 'PhaseCheck/1.0 (personal study app; https://github.com/marcosvbn83/phase-check-app)'
TODAY = date.today()
PARSER = 3  # raise when edgar.py changes, so every company is read again
H = {'started': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'sources': {}, 'warn': []}
S = requests.Session()


def log(*a):
    print(*a, flush=True)


def load(path, default):
    try:
        return json.load(open(os.path.join(OUT, path)))
    except Exception:
        return default


def save(path, obj):
    p = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(obj, open(p, 'w'), separators=(',', ':'), ensure_ascii=False)


def get(url, ua, tries=3, **kw):
    for i in range(tries):
        try:
            r = S.get(url, headers={'User-Agent': ua, 'Accept-Encoding': 'gzip, deflate'}, timeout=60, **kw)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 404):
                return r
        except requests.RequestException as e:
            log('  retry', url, e)
        time.sleep(2 * (i + 1))
    return None


# ---------- index members ----------
WIKI = {'sp500': ['https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'],
        'ndx': ['https://en.wikipedia.org/wiki/List_of_Nasdaq-100_companies',
                'https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies',
                'https://en.wikipedia.org/wiki/Nasdaq-100']}
UA_BROWSER = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'


def nasdaq_list():
    """Backup for the Nasdaq-100: Nasdaq's own list."""
    r = get('https://api.nasdaq.com/api/quote/list-type/nasdaq100', UA_BROWSER, tries=2)
    try:
        rows = r.json()['data']['data']['rows']
        return {x['symbol'].strip().replace('.', '-'): x['companyName'].strip() for x in rows}
    except Exception:
        return None
SYMCOL, NAMECOL = ('Symbol', 'Ticker'), ('Security', 'Company', 'Name')


def table(html):
    for t in pd.read_html(io.StringIO(html)):
        cols = {str(c[-1] if isinstance(c, tuple) else c).strip(): c for c in t.columns}
        sc = next((cols[c] for c in SYMCOL if c in cols), None)
        nc = next((cols[c] for c in NAMECOL if c in cols), None)
        if sc is not None and nc is not None and len(t) > 80:
            return {str(s).strip().replace('.', '-'): str(n).strip() for s, n in zip(t[sc], t[nc])}
        log('  table skipped:', list(cols)[:6], len(t))
    return None


def members():
    old = load('universe.json', {})
    out = {}
    for k, urls in WIKI.items():
        got, src = None, ''
        for url in urls:
            r = get(url, UA_WEB, tries=2)
            got = table(r.text) if r is not None and r.status_code == 200 else None
            if got and len(got) >= (480 if k == 'sp500' else 95):
                src = 'Wikipedia'
                break
            got = None
        if not got and k == 'ndx':
            got = nasdaq_list()
            src = 'Nasdaq'
        if got and len(got) >= (480 if k == 'sp500' else 95):
            out[k] = got
            H['sources'][k] = f'{src}: {len(got)}'
        elif k in old:
            out[k] = old[k]
            H['sources'][k] = f'last known list: {len(old[k])}'
            H['warn'].append(f'{k}: Wikipedia list unusable, kept last week\'s')
        else:
            H['warn'].append(f'{k}: no member list')
    if out:
        save('universe.json', out)
    return out


# ---------- SEC ----------
def sec(url):
    time.sleep(0.12)  # stays under the SEC limit of 10 requests a second
    return get(url, CONTACT)


def cik_map():
    r = sec('https://www.sec.gov/files/company_tickers.json')
    if r is None or r.status_code != 200:
        H['warn'].append('SEC ticker list unavailable, using last known')
        return load('cik.json', {})
    m = {v['ticker'].upper(): str(v['cik_str']).zfill(10) for v in r.json().values()}
    save('cik.json', m)
    return m


def last_report(cik):
    """Newest periodic report: (accession, form, filed, report date) or None."""
    r = sec(f'https://data.sec.gov/submissions/CIK{cik}.json')
    if r is None or r.status_code != 200:
        return None
    f = r.json().get('filings', {}).get('recent', {})
    for i, form in enumerate(f.get('form', [])):
        if form in edgar.FORMS:
            return f['accessionNumber'][i], form, f['filingDate'][i], f['reportDate'][i]
    return None


def companies(univ):
    cmap = cik_map()
    state = load('state.json', {})
    index = load('index.json', {}).get('co', {})
    tick = {}
    for k in ('sp500', 'ndx'):
        for t, n in univ.get(k, {}).items():
            tick.setdefault(t, {'n': n, 'ix': []})['ix'].append(k)
    done = fetched = kept = 0
    for t, info in sorted(tick.items()):
        cik = cmap.get(t)
        if not cik:
            H['warn'].append(f'{t}: no SEC company number')
            continue
        lr = last_report(cik)
        st = state.get(t, {})
        if lr and st.get('acc') == lr[0] and st.get('v') == PARSER and t in index:
            index[t].update(n=info['n'], ix=info['ix'])
            kept += 1
            continue
        r = sec(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json')
        if r is None or r.status_code != 200:
            H['warn'].append(f'{t}: facts unavailable, kept last week\'s')
            continue
        try:
            c = edgar.company(r.json())
        except Exception as e:  # one odd filer never stops the run
            H['warn'].append(f'{t}: could not read facts ({type(e).__name__})')
            continue
        c.update(t=t, n=info['n'], cik=cik, ix=info['ix'])
        if lr:
            c.update(form=lr[1], filed=lr[2], period=lr[3])
        save(f'co/{t}.json', c)
        index[t] = {k: c.get(k) for k in ('n', 'ix', 'ph', 'conf', 'nl', 'freq', 'form', 'filed', 'period', 'cur')}
        index[t]['e'] = c['q'][0][0] if c['q'] else None
        state[t] = {'acc': lr[0] if lr else None, 'v': PARSER}
        fetched += 1
        done += 1
        if done % 50 == 0:
            log(f'  {done} companies read')
    for t in list(index):
        if t not in tick:
            index.pop(t)  # left both indices
    save('state.json', state)
    H['sources']['sec'] = f'{fetched} read, {kept} unchanged, {len(index)} in layer'
    return index


# ---------- crypto ----------
COINS = ['btc', 'eth', 'sol', 'xrp', 'ada', 'doge', 'ltc', 'bch', 'link', 'dot', 'avax', 'trx', 'xlm', 'etc', 'bnb']


def crypto():
    old = load('crypto.json', {})
    start = (TODAY - timedelta(days=760)).isoformat()
    out = {}
    for coin in COINS:  # one request per coin: an unsupported coin must not sink the rest
        url = ('https://community-api.coinmetrics.io/v4/timeseries/asset-metrics'
               f'?assets={coin}&metrics=CapMVRVCur&frequency=1d&start_time={start}&page_size=10000')
        r = get(url, UA_WEB, tries=2)
        time.sleep(0.7)  # community limit: 10 requests per 6 seconds
        if r is None or r.status_code != 200:
            log('  MVRV', coin, r.status_code if r is not None else 'no answer', (r.text[:160] if r is not None else ''))
            continue
        for row in r.json().get('data', []):
            if row.get('CapMVRVCur') is None:
                continue
            a = out.setdefault(coin, {'d': [], 'v': []})
            a['d'].append(row['time'][:10])
            a['v'].append(round(float(row['CapMVRVCur']), 4))
    if out:
        save('crypto.json', {'mvrv': out, 'src': 'Coin Metrics Community', 'made': TODAY.isoformat()})
        H['sources']['mvrv'] = f'Coin Metrics: {", ".join(out)}'
    else:
        H['warn'].append('MVRV unavailable, kept last week\'s' if old else 'MVRV unavailable')
        H['sources']['mvrv'] = 'kept' if old else 'none'


def main():
    if '@' not in CONTACT:
        H['warn'].append('SEC_CONTACT secret missing: SEC part skipped')
        log('SEC_CONTACT is not set; skipping SEC')
    univ = members()
    crypto()
    idx = load('index.json', {}).get('co', {})
    if '@' in CONTACT and univ:
        idx = companies(univ)
    week = (TODAY - timedelta(days=7)).isoformat()
    new = sorted(t for t, v in idx.items() if (v.get('filed') or '') >= week)
    save('index.json', {'v': 1, 'made': TODAY.isoformat(), 'new': new, 'co': idx,
                        'src': 'SEC EDGAR (public domain); trailing figures, no forecasts'})
    H['finished'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    H['count'] = len(idx)
    H['new'] = len(new)
    save('health.json', H)
    log(json.dumps(H, indent=1)[:4000])


if __name__ == '__main__':
    main()
