"""Unit tests for the market layer's SEC logic. Fictional figures only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools', 'market'))
import edgar


def fact(start, end, val, form='10-Q', filed=None):
    return {'start': start, 'end': end, 'val': val, 'form': form, 'filed': filed or end}


def facts(tags):
    return {'facts': {'us-gaap': {t: {'units': {u: v}} for t, (u, v) in tags.items()}}}


# Calendar-year company. Quarterly sales 100,110,120,130 in 2024 and 120,130,140,150 in 2025 (2025 Q4 not out yet).
Q23 = [90, 95, 100, 115]
Q24 = [100, 110, 120, 130]
Q25 = [120, 130, 140]
ENDS = ['03-31', '06-30', '09-30', '12-31']
STARTS = ['01-01', '04-01', '07-01', '10-01']


def rev_facts():
    f = []
    for y, qs in ((2023, Q23), (2024, Q24), (2025, Q25)):
        for i, v in enumerate(qs):
            if i < 3:
                f.append(fact(f'{y}-{STARTS[i]}', f'{y}-{ENDS[i]}', v))
        f.append(fact(f'{y}-01-01', f'{y}-12-31', sum(qs), '10-K')) if len(qs) == 4 else None
    return f


def ytd_cash():
    """Cash flow is reported year-to-date in 10-Qs: 3, 6 and 9 months."""
    f = [fact('2023-01-01', '2023-12-31', 40, '10-K'), fact('2024-01-01', '2024-12-31', 50, '10-K')]
    for y, qs in ((2024, [10, 12, 13]), (2025, [15, 15, 16])):
        tot = 0
        for i, v in enumerate(qs):
            tot += v
            f.append(fact(f'{y}-01-01', f'{y}-{ENDS[i]}', tot))
    return f


def test_ttm_from_quarters_and_years():
    s, _, _ = edgar.series(facts({'Revenues': ('USD', rev_facts())}), 'rev')
    assert edgar.ttm(s, '2024-12-31') == 460
    # 2025-09-30: 2024 full year + 2025 Q1-Q3 - 2024 Q1-Q3 needs YTD; falls back to four quarters
    assert edgar.ttm(s, '2025-09-30') == 130 + 120 + 130 + 140


def test_ttm_from_year_to_date_cash_flow():
    s, _, _ = edgar.series(facts({'NetCashProvidedByUsedInOperatingActivities': ('USD', ytd_cash())}), 'ocf')
    # last full year 50 + this year so far 46 - same nine months last year 35
    assert edgar.ttm(s, '2025-09-30') == 50 + 46 - 35


def test_latest_filing_wins():
    f = [fact('2024-01-01', '2024-12-31', 100, '10-K', '2025-02-01'),
         fact('2024-01-01', '2024-12-31', 90, '10-K/A', '2025-05-01')]
    s, _, _ = edgar.series(facts({'Revenues': ('USD', f)}), 'rev')
    assert s[('2024-01-01', '2024-12-31')] == 90


def test_tags_are_merged_when_a_company_switches():
    old = [fact('2023-01-01', '2023-12-31', 400, '10-K')]
    new = [fact('2024-01-01', '2024-12-31', 460, '10-K'), fact('2023-01-01', '2023-12-31', 401, '10-K')]
    f = facts({'RevenueFromContractWithCustomerExcludingAssessedTax': ('USD', old), 'Revenues': ('USD', new)})
    s, _, tag = edgar.series(f, 'rev')
    assert s[('2024-01-01', '2024-12-31')] == 460  # only the second tag has it
    assert s[('2023-01-01', '2023-12-31')] == 400  # both have it: the first tag wins
    assert tag == 'RevenueFromContractWithCustomerExcludingAssessedTax'


def test_first_tag_with_data_wins():
    f = facts({'SalesRevenueNet': ('USD', rev_facts()),
               'RevenueFromContractWithCustomerExcludingAssessedTax': ('USD', [])})
    _, _, tag = edgar.series(f, 'rev')
    assert tag == 'SalesRevenueNet'


def rows(rev, ni, div=0, bb=0, sh=(100, 100)):
    return [{'e': '2025-12-31', 'rev': rev[0], 'ni': ni[0], 'div': div, 'bb': bb, 'sh': sh[0]},
            {'e': '2025-09-30', 'rev': None, 'ni': None, 'div': 0, 'bb': 0, 'sh': None},
            {'e': '2024-12-31', 'rev': rev[1], 'ni': ni[1], 'div': 0, 'bb': 0, 'sh': sh[1]}]


def test_phase_rules_match_the_app():
    c = edgar.classify(rows((120, 100), (12, 10), div=3))
    assert (c['rev'], c['prof'], c['pay']) == ('up', 'good', 'yes')
    assert edgar.phase(c['rev'], c['prof'], c['pay']) == 4
    c = edgar.classify(rows((150, 100), (-20, -40)))
    assert (c['prof'], edgar.phase(c['rev'], c['prof'], c['pay'])) == ('less', 2)
    c = edgar.classify(rows((150, 100), (-50, -40)))
    assert edgar.phase(c['rev'], c['prof'], c['pay']) == 1
    c = edgar.classify(rows((150, 100), (5, 2)))
    assert edgar.phase(c['rev'], c['prof'], c['pay']) == 3
    c = edgar.classify(rows((90, 100), (5, 6), div=1))
    assert edgar.phase(c['rev'], c['prof'], c['pay']) == 5


def test_buybacks_with_more_shares_do_not_count():
    c = edgar.classify(rows((120, 100), (12, 10), bb=5, sh=(103, 100)))
    assert c['pay'] == 'dil'
    c = edgar.classify(rows((120, 100), (12, 10), bb=5, sh=(97, 100)))
    assert c['pay'] == 'yes'


def test_metric_is_trailing_and_falls_back_to_sales():
    assert edgar.metric(4, 'good', 'ok') == 'pe'
    assert edgar.metric(2, 'less', 'ok') == 'ps'
    assert edgar.metric(4, 'good', 'thin') == 'ps'


def test_company_end_to_end():
    f = facts({'Revenues': ('USD', rev_facts()),
               'NetIncomeLoss': ('USD', [fact(x['start'], x['end'], x['val'] // 10, x['form']) for x in rev_facts()])})
    c = edgar.company(f)
    assert c['q'][0][0] == '2025-09-30'
    assert c['freq'] == 'quarterly'
    assert c['ph'] in (3, 4) and c['m'] == 'pe'
    assert c['cur'] == 'USD'


def test_short_history_is_not_scored():
    f = facts({'Revenues': ('USD', [fact('2025-01-01', '2025-03-31', 10)])})
    assert 'nl' in edgar.company(f)


def test_preferred_dividends_are_not_payouts_to_shareholders():
    years = lambda v: [fact('2024-01-01', '2024-12-31', v, '10-K'), fact('2025-01-01', '2025-12-31', v, '10-K')]
    f = facts({'Revenues': ('USD', years(100)), 'NetIncomeLoss': ('USD', years(10)),
               'PaymentsOfDividends': ('USD', years(5)), 'PaymentsOfDividendsPreferredStockAndPreferenceStock': ('USD', years(5))})
    rows, _, _ = edgar.build(f)
    assert rows[0]['div'] == 0
