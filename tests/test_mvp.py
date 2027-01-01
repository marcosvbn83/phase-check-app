"""Step 2, MVP mode: a new user adds a US stock, an ETF and a crypto, with no pack. Fictional data."""
from market_fixture import layer


def add(app, q, sym):
    p = app.page
    if p.is_visible('#onb [data-first=add]'):
        p.click('#onb [data-first=add]')
    else:
        p.click('#imp')
        p.click('#dlg-b [data-first=add]')
    p.fill('#as-q', q)
    p.click('#as button')
    p.wait_for_selector(f'[data-add="{sym}"]')
    p.click(f'[data-add="{sym}"]')
    p.wait_for_timeout(600)


def fundamentals(app, name):
    p = app.page
    p.click(f'#rows .a:has-text("{name}")')
    p.wait_for_selector('#v-b .tabs')
    p.click('#tb-f')
    t = p.inner_text('#tp-f')
    p.go_back()
    p.wait_for_timeout(200)
    return t


def test_new_user_without_a_pack_gets_a_clear_screen_for_each_asset(app):
    app.market = layer()
    p = app.start(consent='no').page
    assert p.inner_text('#h') == 'Start with your first asset'
    assert 'analysis pack' not in p.inner_text('#app').lower()
    p.click('#onb [data-first=add]')
    assert 'Add a stock, ETF or crypto' in p.inner_text('#dlg-b')
    p.click('[data-x]')
    for q, s in (('alpha', 'ALPH'), ('world', 'WRLD.AS'), ('bitcoin', 'BTC-USD'), ('small', 'SMAL')):
        add(app, q, s)
    p.wait_for_timeout(3500)  # prices, then the weekly results
    assert app.rows() == 4
    rows = p.inner_text('#rows')
    assert 'ETF or fund' in rows and 'Crypto' in rows and 'Not covered' in rows
    a = fundamentals(app, 'Alpha Devices')
    assert 'Trailing price to earnings' in a and 'Results: SEC 10-Q' in a
    e = fundamentals(app, 'World Index Fund')
    assert "Fundamentals don't apply" in e and 'ETF' in e
    c = fundamentals(app, 'Bitcoin')
    assert "Fundamentals don't apply" in c and 'Crypto' in c
    s = fundamentals(app, 'Small US Widgets')
    assert 'Not covered yet' in s and 'S&P 500' in s
    p.click('#rows .a:has-text("Bitcoin")')
    p.click('#tb-c')
    assert 'Mayer multiple' in p.inner_text('#tp-c') and 'MVRV' in p.inner_text('#tp-c')
    assert app.errors == []


def test_import_menu_has_no_pack_and_names_all_assets(app):
    p = app.start(consent='no', pack=True).page
    p.click('#imp')
    t = p.inner_text('#dlg-b')
    assert 'A stock, ETF or crypto' in t and 'Analysis pack' not in t
    assert app.axe() == []
