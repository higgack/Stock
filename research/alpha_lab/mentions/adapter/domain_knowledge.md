# Mention-surge Domain Knowledge

## Question
Does a surge in how often the user's own information feed (analyst reports, news,
telegram) mentions a company lead that company's subsequent stock returns?
Answer it honestly: "no edge after costs" is a valid, publishable result.

## Data (prepared by `research/alpha_lab/mentions/prepare.py`; do not rebuild from raw)
- `data/panel.csv` — one row per (date, ticker) on every covered day.
  - `date`: KST date on which the user LEARNED of the documents (not publication date).
  - `signal` = max over mapped entities of (docs - late_docs) (see `n_entities`). Already excludes documents
    read 2+ days after collection. NaN on days with coverage flag `gap`/`low`
    (missing, NOT zero). Rows for days flagged `before` are already removed.
    0 means "covered day, no mention".
  - `docs`, `late_docs`, `edges`, `new_links`: same NaN rule.
  - `first_seen`: earliest date any mapped entity first appeared.
  - `n_entities`: how many source entities mapped to this ticker. Several names can map
    to one ticker and there is no document id, so `signal`/`docs`/... take the MAX over
    those names (a lower bound, independent of how many aliases the extractor emits);
    `docs_sum` is the sum (upper bound, double counts documents naming both).
  - `coverage_flag`: the source's coverage flag for that day.
  - `entry_date`: first trading session of that ticker's market STRICTLY AFTER `date`.
    Empty when that session has not happened yet.
  - `market`: KR / US / JP / TW / HK / CN_A / other (from the ticker suffix).
- `data/prices.csv` — date, ticker, open, close (split/dividend adjusted, yfinance).
  Bars dated today or later in the market's local time are dropped (not final yet).
- `mapping/entity_match.csv` — which entity names were mapped to which ticker.
- `data/checks.json` — the source's own data-validation results (read it in phase 1).

## Hard rules (the Critic blocks on any violation)
1. Information from signal date t may be used only from the OPEN of `entry_date`
   (t+1 trading session), for every market. Return for horizon h =
   open[entry_date + h sessions] / open[entry_date] - 1. Never predict the return
   on day t, never use close[t] as the entry.
2. `gap`/`low` days are NaN, never 0. Rolling features must carry NaN through
   (use min_periods and require enough observed days); do not fillna(0).
3. Any normalization / scaling / ranking statistics / model fitting is fit on the
   training window only, then applied to the test window.
4. Walk-forward only, chronological, with an embargo of at least the holding horizon.
5. Results must hold across sub-periods (split the test span into >=2 halves and
   report each); report `subperiod_net_sharpe_min`.

## Signal ideas
- Surge ratio: mean(signal, last 7 days) / mean(signal, last 28 days) (NaN-aware).
- new_links, days since first_seen (novelty), z-score vs the ticker's own history
  (train-fit), cross-sectional rank within market on each date.
- Baselines: equal-weight universe; random signal; signal lagged by an extra day.

## Costs (assumptions, configurable — report 0x / 1x / 2x sensitivity)
- KR: 0.30% round trip (commission + sell tax + slippage, conservative assumption).
- US: 0.10% round trip.
- JP / TW / HK / CN_A / other: 0.30% round trip (assumption).
- Charge costs on every change of position (turnover), not once per trade idea.

## Metrics (`results/metrics.json` keys)
net_sharpe (primary, annualized, OOS, after costs), gross_sharpe, oos_rank_ic
(mean daily Spearman IC of signal vs forward return, test folds only), ic_tstat,
turnover, max_drawdown, n_test_days, subperiod_net_sharpe_min.
Small samples: if n_test_days < 60 or fewer than 5 names per side on average,
mark the result FLAGGED in the report and do not draw conclusions from it.

## Markets
Markets trade on different calendars. Build cross-sections per market per date,
then combine daily P&L by date. Never mix one market's open with another's close.
A market with too few names per date (< 10) is reported separately or FLAGGED.
