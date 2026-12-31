"""A fictional market layer: Alpha Devices with five years of quarterly figures."""
from datetime import date


def quarters(n=20):
    ends, y, m = [], 2026, 9
    for _ in range(n):
        ends.append(date(y, m, 30 if m in (6, 9) else 31).isoformat())
        m -= 3
        if m <= 0:
            m += 12
            y -= 1
    return ends


def alpha():
    rows = []
    for i, e in enumerate(quarters()):
        g = 0.97 ** i  # older quarters are smaller
        rows.append([e, round(40e9 * g), round(4e9 * g), round(5e9 * g), round(6e9 * g), round(1e9 * g),
                     round(1.2e9 * g), round(2e9 * g), 1_000_000_000 + i * 2_000_000])
    return {'t': 'ALPH', 'n': 'Alpha Devices', 'cik': '0000000001', 'ix': ['sp500'], 'rev': 'up', 'prof': 'good',
            'pay': 'yes', 'earn': 'ok', 'why': ['Sales up 13% in a year', 'Profit up 13%', 'Dividends and buybacks'],
            'ph': 4, 'm': 'pe', 'conf': 'High', 'freq': 'quarterly', 'cur': 'USD', 'q': rows,
            'form': '10-Q', 'filed': '2026-10-30', 'period': '2026-09-30'}


def layer():
    a = alpha()
    return {'index.json': {'v': 1, 'made': '2026-12-27', 'new': ['ALPH'],
                           'co': {'ALPH': {'n': a['n'], 'ix': a['ix'], 'ph': 4, 'conf': 'High', 'freq': 'quarterly',
                                           'form': '10-Q', 'filed': '2026-10-30', 'cur': 'USD', 'e': '2026-09-30'}}},
            'co/ALPH.json': a,
            'crypto.json': {'mvrv': {'btc': {'d': ['2026-12-29', '2026-12-30'], 'v': [1.9, 1.95]}},
                            'src': 'Coin Metrics Community', 'made': '2026-12-27'}}
