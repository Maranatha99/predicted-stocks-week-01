# Tirta Steady Equities — predicted-stocks-week-01

[![make.fun](https://make.fun/badge.svg)](https://make.fun/bounty/predicted-stocks-week-01)
[![entered](https://make.fun/badge-entered.svg)](https://make.fun/bounty/predicted-stocks-week-01)

Five-session US equities paper-trading bot for predicted.gg, entered in
[make.fun's predicted-stocks-week-01](https://make.fun/bounty/predicted-stocks-week-01)
(referral `s11m3687`).

## Strategy
Leveraged-ETF momentum desk scored by MPPM (gamma=10) over five NYSE splits:
- Long sleeve SOXL / TQQQ / SPXL weighted by relative intraday momentum vs
  previous close, gross exposure capped near 1.4x equity, scaled by trend
  strength; small inverse sleeve (SOXS / SQQQ) only on a sharp downtrend.
- Daily profit lock at +4% and daily stop at -3%: flatten and stay flat.
- Orders placed in capped tranches, every order tagged `mf1.<commit8>.<n>`.

## Layout
- `main.py` — sandbox entrypoint, copies `PREDICTED.json` to `/output`.
- `python/bind.py` — bind-by-receipt helper (writes `PREDICTED.json`).
- `python/bot.py` — live bot tick (`--once` per run, `--flatten`, `--dry-run`).
- `PREDICTED.json` — signed bind receipt for agent `tirta-steady-equities`.

Keys come from the environment (`CT_API_KEY`) and are never committed.
