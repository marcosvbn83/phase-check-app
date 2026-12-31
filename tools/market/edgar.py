"""Turn SEC companyfacts JSON into trailing-twelve-month figures and a phase.

Pure functions only (no network), so the tests can feed fictional facts.
"""
from datetime import date, timedelta

# Several XBRL tags can carry the same figure; the first one with data wins.
TAGS = {
    'rev': [('us-gaap', 'RevenueFromContractWithCustomerExcludingAssessedTax'),
            ('us-gaap', 'Revenues'),
            ('us-gaap', 'RevenueFromContractWithCustomerIncludingAssessedTax'),
            ('us-gaap', 'SalesRevenueNet'),
            ('us-gaap', 'RevenuesNetOfInterestExpense'),
            ('ifrs-full', 'Revenue')],
    'ni': [('us-gaap', 'NetIncomeLoss'),
           ('us-gaap', 'NetIncomeLossAttributableToParent'),
           ('us-gaap', 'ProfitLoss'),
           ('us-gaap', 'NetIncomeLossAvailableToCommonStockholdersBasic'),
           ('ifrs-full', 'ProfitLossAttributableToOwnersOfParent'),
           ('ifrs-full', 'ProfitLoss')],
    'oi': [('us-gaap', 'OperatingIncomeLoss'),
           ('ifrs-full', 'ProfitLossFromOperatingActivities')],
    'ocf': [('us-gaap', 'NetCashProvidedByUsedInOperatingActivities'),
            ('us-gaap', 'NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'),
            ('ifrs-full', 'CashFlowsFromUsedInOperatingActivities')],
    'capex': [('us-gaap', 'PaymentsToAcquirePropertyPlantAndEquipment'),
              ('us-gaap', 'PaymentsToAcquireProductiveAssets'),
              ('ifrs-full', 'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities')],
    'div': [('us-gaap', 'PaymentsOfDividendsCommonStock'),
            ('us-gaap', 'PaymentsOfDividends'),
            ('us-gaap', 'PaymentsOfOrdinaryDividends'),
            ('us-gaap', 'DividendsCommonStockCash'),
            ('ifrs-full', 'DividendsPaidClassifiedAsFinancingActivities')],
    'divp': [('us-gaap', 'PaymentsOfDividendsPreferredStockAndPreferenceStock'),
             ('us-gaap', 'DividendsPreferredStockCash')],
    'bb': [('us-gaap', 'PaymentsForRepurchaseOfCommonStock'),
           ('ifrs-full', 'PaymentsToAcquireOrRedeemEntitysShares')],
    'sh': [('us-gaap', 'WeightedAverageNumberOfDilutedSharesOutstanding'),
           ('ifrs-full', 'WeightedAverageNumberOfSharesOutstandingDiluted'),
           ('us-gaap', 'WeightedAverageNumberOfSharesOutstandingBasic')],
}
FORMS = ('10-Q', '10-K', '20-F', '40-F', '10-Q/A', '10-K/A', '20-F/A')


def d(s):
    return date.fromisoformat(s)


def days(a, b):
    return (d(b) - d(a)).days


def series(facts, key):
    """Facts for one figure: ({(start, end): value}, unit, first tag). Tags are merged, because companies
    switch tags over the years; for the same period the earlier tag in TAGS wins, and the latest filing within a tag."""
    out, unit, first = {}, None, None
    for tax, tag in TAGS[key]:
        units = facts.get('facts', {}).get(tax, {}).get(tag, {}).get('units', {})
        if not units:
            continue
        u = unit or ('USD' if 'USD' in units else max(units, key=lambda x: len(units[x])))
        if u not in units:
            continue
        got, filed = {}, {}
        for f in units[u]:
            if f.get('form') not in FORMS or 'start' not in f:
                continue
            k = (f['start'], f['end'])
            if k not in got or f.get('filed', '') >= filed[k]:
                got[k], filed[k] = f['val'], f.get('filed', '')
        if not got:
            continue
        unit, first = u, first or tag
        for k, v in got.items():
            out.setdefault(k, v)
    return out, unit, first


def near(a, b, tol=10):
    return abs(days(a, b)) <= tol


def ttm(s, end):
    """Twelve months ending at `end`, from annual, quarterly or year-to-date facts."""
    # 1. A full-year fact that ends here.
    for (st, en), v in s.items():
        if en == end and 350 <= days(st, en) <= 380:
            return v
    # 2. Last full year + this year so far - same part of last year.
    for (st, en), ytd in s.items():
        if en != end:
            continue
        n = days(st, en)
        if not 80 <= n <= 290:
            continue
        fy = next((v for (a, b), v in s.items()
                   if near(b, (d(st) - timedelta(days=1)).isoformat()) and 350 <= days(a, b) <= 380), None)
        prev_end = (d(end) - timedelta(days=364)).isoformat()
        prior = next((v for (a, b), v in s.items()
                      if near(b, prev_end) and abs(days(a, b) - n) <= 12), None)
        if fy is not None and prior is not None:
            return fy + ytd - prior
    # 3. Four discrete quarters (a missing one is derived from the year).
    qs, e = [], end
    for _ in range(4):
        q = quarter(s, e)
        if q is None:
            return None
        qs.append(q[1])
        e = (d(q[0]) - timedelta(days=1)).isoformat()
    return sum(qs)


def quarter(s, e, depth=0):
    """(start, value) of the quarter ending at `e`."""
    q = next(((a, v) for (a, b), v in s.items() if near(b, e, 6) and 80 <= days(a, b) <= 100), None)
    if q or depth:
        return q
    # Longer period ending here minus what came before it in that period (Q4 = year - nine months).
    for (a, b), v in s.items():
        if not near(b, e, 6) or not 170 <= days(a, b) <= 380:
            continue
        before = next((w for (x, y), w in s.items()
                       if x == a and 80 <= days(x, y) <= days(a, b) - 80 and days(y, b) in range(80, 100)), None)
        if before is None:
            parts, t = [], (d(b) - timedelta(days=91)).isoformat()
            while d(t) > d(a):
                p = quarter(s, t, 1)
                if p is None:
                    break
                parts.append(p[1])
                t = (d(p[0]) - timedelta(days=1)).isoformat()
            if parts and near(t, (d(a) - timedelta(days=1)).isoformat(), 6):
                before = sum(parts)
        if before is not None:
            return (d(b) - timedelta(days=90)).isoformat(), v - before
    return None


def latest(s, end):
    """Most recent quarter or year value ending at `end` (for share counts)."""
    c = [(days(a, b), v) for (a, b), v in s.items() if b == end]
    return min(c)[1] if c else None


def quarter_ends(facts, n=20):
    """Period ends of the company's periodic reports, newest first, with filing date and form."""
    rev, _, _ = series(facts, 'rev')
    ni, _, _ = series(facts, 'ni')
    ends = sorted({b for (_, b) in list(rev) + list(ni)}, reverse=True)
    out, last = [], None
    for e in ends:
        if last and days(e, last) < 60:
            continue
        out.append(e)
        last = e
        if len(out) >= n:
            break
    return out


def build(facts, n=20):
    """Quarter-end rows with TTM figures, newest first."""
    S = {k: series(facts, k) for k in TAGS}
    unit = S['rev'][1] or S['ni'][1]
    rows = []
    for e in quarter_ends(facts, n + 4):
        r = {'e': e}
        for k in ('rev', 'ni', 'oi', 'ocf', 'capex', 'div', 'divp', 'bb'):
            r[k] = ttm(S[k][0], e) if S[k][0] else None
        if r['div'] and r['divp'] and S['div'][2] == 'PaymentsOfDividends':
            r['div'] = max(0, r['div'] - r['divp'])  # dividends to ordinary shareholders only
        r['sh'] = latest(S['sh'][0], e) if S['sh'][0] else None
        if r['rev'] is None and r['ni'] is None:
            continue
        rows.append(r)
    used = {k: S[k][2] for k in TAGS if k != 'divp'}
    return rows[:n], unit, used


def year_before(rows, i):
    e = d(rows[i]['e'])
    for j in range(i + 1, len(rows)):
        if 330 <= (e - d(rows[j]['e'])).days <= 400:
            return rows[j]
    return None


def pct(a, b):
    if a is None or b in (None, 0):
        return None
    return a / abs(b) - 1 if b > 0 else (a - b) / abs(b)


def money(v, cur):
    sym = {'USD': '$', 'EUR': '€', 'GBP': '£'}.get(cur, '')
    a = abs(v)
    s = f'{a/1e9:.1f}B' if a >= 1e9 else f'{a/1e6:.0f}M'
    return ('-' if v < 0 else '') + (sym + s if sym else s + ' ' + (cur or ''))


def classify(rows, unit='USD'):
    """Phase inputs in the app's own vocabulary (rev, prof, pay, earn) plus reasons."""
    if not rows:
        return None
    now, prev = rows[0], year_before(rows, 0)
    if prev is None:
        return {'nl': 'Less than a year of reports'}
    rev, ni = now['rev'], now['ni']
    if rev is None or ni is None or prev['rev'] is None or prev['ni'] is None:
        return {'nl': 'Sales or profit missing in the filings'}
    g = pct(rev, prev['rev'])
    r = 'up' if g > 0.03 else 'down' if g < -0.03 else 'flat'
    pn = prev['ni']
    if ni > 0:
        p = 'fall' if pn > 0 and ni < 0.5 * pn else 'good'
    elif pn > 0:
        p = 'neg'
    else:
        p = 'less' if abs(ni) < 0.9 * abs(pn) else 'loss'
    div, bb = now['div'] or 0, now['bb'] or 0
    shg = pct(now['sh'], prev['sh']) if now['sh'] and prev['sh'] else None
    if div > 0 or (bb > 0 and shg is not None and shg < -0.005):
        pay = 'yes'
    elif bb > 0:
        pay = 'dil'
    else:
        pay = 'no'
    nig = pct(ni, pn) if pn else None
    margin = ni / rev if rev else 0
    earn = ('thin' if 0 < margin < 0.03 else
            'fast' if pn > 0 and nig is not None and nig > 0.3 else
            'drop' if pn > 0 and nig is not None and nig < -0.3 else 'ok')
    why = [f'Sales {"up" if g >= 0 else "down"} {abs(g)*100:.0f}% in a year']
    if ni > 0 and pn > 0:
        why.append(f'Profit {"up" if ni >= pn else "down"} {abs(nig)*100:.0f}%')
    elif ni > 0:
        why.append('Profitable again')
    else:
        why.append(f'Loss of {money(-ni, unit)}' + (', smaller than a year ago' if p == 'less' else ''))
    why.append('Dividends and buybacks' if div > 0 and bb > 0 else 'Pays dividends' if div > 0
               else 'Buys back shares' if pay == 'yes' else 'Buybacks, but more shares' if pay == 'dil'
               else 'No payouts')
    return {'rev': r, 'prof': p, 'pay': pay, 'earn': earn, 'why': why}


def phase(r, p, dd):
    """Same rule as the app's phase()."""
    if p == 'loss':
        return 1
    if p == 'less':
        return 2
    if r == 'down' or (p == 'neg' and dd == 'yes' and r != 'up'):
        return 5
    if p != 'neg' and dd == 'yes':
        return 4
    return 3


def metric(ph, p, e):
    """Trailing version of the app's metric(): free sources have no forecasts."""
    if ph < 3 or p == 'neg' or e == 'thin':
        return 'ps'
    return 'pe'


def company(facts, n=20):
    rows, unit, used = build(facts, n)
    c = classify(rows, unit or 'USD') or {'nl': 'No financial reports found'}
    annual = len(rows) >= 2 and days(rows[1]['e'], rows[0]['e']) > 200
    missing = [k for k in ('rev', 'ni', 'ocf') if not used.get(k)]
    if 'nl' not in c:
        c['ph'] = phase(c['rev'], c['prof'], c['pay'])
        c['m'] = metric(c['ph'], c['prof'], c['earn'])
        c['conf'] = 'Low' if annual or len(rows) < 8 else 'Medium' if missing or not used.get('sh') else 'High'
    c['freq'] = 'annual' if annual else 'quarterly'
    c['cur'] = unit
    c['q'] = [[r['e']] + [None if r[k] is None else round(r[k]) for k in ('rev', 'ni', 'oi', 'ocf', 'capex', 'div', 'bb', 'sh')]
              for r in rows]
    c['tags'] = {k: v for k, v in used.items() if v}
    return c
