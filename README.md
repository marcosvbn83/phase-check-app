# Phase check

A study app for Android. It applies Brian Feroldi's five-phase business-cycle and valuation method to a list of shares, with six-month charts, moving averages and RSI.

For study purposes only. This is not financial advice or a personal recommendation.

## Install

1. Open **Releases** on your phone and download the newest `PhaseCheck-N.apk`.
2. Open the file. Android asks once to allow installs from your browser or file manager.
3. Each new build installs over the previous one and keeps your data.

## Data

The app holds no portfolio data. It starts empty.

- **Analysis pack**: a `.json` file from Claude with the phase, valuation and business scores. Import it in the app.
- **Portfolios**: import a CSV or Excel export from your broker, or a screenshot. Screenshots are read on the phone. Quantities and values are not kept.
- **Prices**: each phone fetches its own daily closes from Yahoo Finance, for personal use. The app does not redistribute price data. Multiples move with the price, while earnings stay as in the pack.

Everything stays on the phone. `.json`, `.csv` and Excel files are ignored by git.

## Build

GitHub Actions builds a signed APK on every push to `main` and attaches it to a release. The signing key is kept in GitHub Secrets (`SIGNING_KEYSTORE`, `SIGNING_PASSWORD`) and never stored in the repository. Each release notes the certificate fingerprint.
