# Testing

Two layers. The automated suite runs on every push and blocks the APK if anything fails. The phone check covers what a browser cannot.

## 1. Automated regression suite (every push, about 1 minute)

`tests/test_app.py` opens the app page in a phone-sized browser with fictional data (`tests/fixtures`) and mocked prices. No real portfolio is used.

| Test | What it protects |
|---|---|
| UC-1 new user adds first stock | Consent, empty state, search, add, prices, chart, Back |
| Pack import | Analysis pack loads and fills the portfolio |
| CSV import with consent | Quantities kept, average price editable, line on chart, eye hides amounts |
| CSV import without consent | Quantities dropped |
| Filters, search and clear | Filters reduce the list, Clear filters restores it |
| Hide and show a holding | Hidden holdings leave the list and come back |
| Remove portfolio and remove all | No portfolio comes back by itself, empty state appears |
| Revoke consent | Positions are deleted |
| Refresh prices | Prices refresh on opening |
| Back stack | Menu, How the app works, holding page, sheets close in order |
| Defaults and layout | Blue theme, no sideways scrolling, neutral wording |
| Accessibility | WCAG 2.1 AA scan on list, holding page and settings |

Run locally: `pip install pytest playwright && python -m playwright install chromium && npm install --no-save axe-core@4 && python -m pytest -q tests`

**Rule:** every bug fixed gets a test first, so it cannot come back.

## 2. Phone check (each release that changes the Android side, about 5 minutes)

1. Install the new APK over the old one. Data is still there.
2. Open the app with Wi-Fi off, then on. Prices refresh by themselves.
3. Import a CSV with the file picker.
4. Import a screenshot. Holdings are read.
5. Android Back closes a holding page, the menu and a sheet, in that order.
6. The status bar colour matches the theme.
7. A source link opens in the browser.

## Use case UC-1: a new user adds a first stock

| Step | Expected |
|---|---|
| Open the app the first time | Consent sheet: keep amounts or not |
| Choose either | "Start with your first stock", with Add a stock and Import a portfolio |
| Tap Add a stock, search a name | Matching listings appear |
| Pick one | It is added to "My stocks", prices arrive, the list shows it |
| Open it | Chart, averages, RSI and the matched listing. "Not analysed" until a pack covers it |
| Back | The list, with the stock |

## Market layer (build 14)

- `tests/test_edgar.py`: SEC facts to twelve-month figures (full year, year-to-date, derived fourth quarter), phase rules, trailing metric choice. Fictional figures.
- `tests/test_market.py`: the app with a fictional weekly layer: layer figures replace the pack's, the pack still works without a layer, market mood, Mayer multiple, crypto Fear & Greed and MVRV, the data-problem report (asks first, one per asset a day, nothing sent until reporting is switched on), the sources page, accessibility.
- Phone check: open a US holding, Fundamentals tab shows "Results: SEC ... filed ...", Chart tab shows the Mayer multiple, the list shows the stock market mood.
