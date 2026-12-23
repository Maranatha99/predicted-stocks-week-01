"""Tirta Steady Equities — five-session leveraged-ETF momentum desk.

Runs on the entrant's machine against predicted.gg paper markets.
Each tick: read equity/positions, fetch external prices (Yahoo chart meta:
regularMarketPrice vs chartPreviousClose), score momentum per symbol, move
toward target weights in capped tranches. Every order is tagged
mf1.<commit8>.<n> with a persistent counter.

Risk rules (MPPM gamma=10 over five daily splits):
- gross exposure cap ~1.4x equity, long leveraged ETFs only on uptrend,
  small inverse-ETF sleeve only on a sharp downtrend, else cash;
- daily profit lock: flatten once the day is up >= +4% of start equity;
- daily stop: flatten once the day is down >= -3%;
- tranche cap per order so fills accumulate without one huge bet.

Env: CT_API_KEY, RACE_COMMIT8. Optional: PREDICTED_API_URL, STATE_FILE,
TRANCHE_USD, GROSS_CAP. Flags: --once (default), --flatten, --dry-run.
"""
import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "").lower()
STATE = Path(os.environ.get(
    "STATE_FILE", str(Path.home() / ".makefun" / "tirta-equities-state.json")))
TRANCHE = float(os.environ.get("TRANCHE_USD", "4000"))
GROSS_CAP = float(os.environ.get("GROSS_CAP", "1.4"))
LONG = ["SOXL", "TQQQ", "SPXL"]        # 3x semis / Nasdaq / S&P
INVERSE = ["SOXS", "SQQQ"]             # 3x inverse semis / Nasdaq
PROFIT_LOCK = 0.04
DAILY_STOP = -0.03


def api(path, payload=None):
    req = urllib.request.Request(
        BASE + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "tirta-steady-equities/1.0",
                 "Authorization": "Bearer " + KEY})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"HTTP {exc.code} {path}: {exc.read().decode(errors='replace')[:300]}")


def price(symbol):
    """(last, prev_close) from Yahoo's public chart endpoint, else (None, None)."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?interval=5m&range=1d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            meta = json.loads(resp.read())["chart"]["result"][0]["meta"]
        return float(meta["regularMarketPrice"]), float(meta["chartPreviousClose"])
    except Exception as exc:  # feed hiccup: skip symbol this tick
        print(f"price {symbol}: {exc}", file=sys.stderr)
        return None, None


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"seq": 0, "day": "", "day_start_equity": 0.0, "locked": False}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st))


def order(st, symbol, side, notional=None, qty=None, dry=False):
    st["seq"] += 1
    cid = f"mf1.{COMMIT8}.{st['seq']}"
    body = {"client_order_id": cid, "symbol": symbol, "asset_class": "stock",
            "side": side, "type": "market", "time_in_force": "day"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = f"{qty:.6f}"
    if dry:
        print(f"DRY {cid} {side} {symbol} {body.get('notional') or body.get('qty')}")
        return
    acc = api("/v1/orders", body)
    o = acc.get("order", {})
    print(f"{cid} {side} {symbol} {body.get('notional') or body.get('qty')} "
          f"status={o.get('status')}")


def positions():
    out = {}
    for item in api("/v1/positions").get("items", []):
        out[item["symbol"]] = (float(item.get("qty") or 0),
                               float(item.get("mark_price") or 0))
    return out


def flatten(st, pos, dry=False):
    for sym, (qty, _mark) in sorted(pos.items()):
        if qty > 0:
            order(st, sym, "sell", qty=qty, dry=dry)
        elif qty < 0:
            order(st, sym, "buy", qty=-qty, dry=dry)


def targets(equity):
    """Target notional per symbol from intraday momentum vs previous close."""
    mom = {}
    for sym in LONG + INVERSE:
        last, prev = price(sym)
        if last and prev:
            mom[sym] = last / prev - 1.0
    print("momentum", {k: round(v, 4) for k, v in mom.items()})
    # Market gauge: average of the long leveraged ETFs, de-levered ~ /3.
    gauge = sum(mom.get(s, 0.0) for s in LONG) / max(1, len(LONG)) / 3.0
    out = {}
    if gauge > 0.002:  # uptrend: weight by relative strength, gross cap
        raw = {s: max(0.0, mom.get(s, 0.0)) for s in LONG}
        total = sum(raw.values()) or 1.0
        strength = min(1.0, gauge / 0.01)
        for s in LONG:
            out[s] = equity * GROSS_CAP * strength * raw[s] / total
    elif gauge < -0.004:  # sharp downtrend: small inverse sleeve only
        for s in INVERSE:
            out[s] = equity * 0.25
    return out


def tick(dry=False, do_flatten=False):
    if len(COMMIT8) != 8:
        raise RuntimeError("RACE_COMMIT8 must be 8 hex chars")
    st = load_state()
    equity = float(api("/v1/account").get("equity") or 0)
    if equity <= 0:
        raise RuntimeError("equity unavailable")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if st["day"] != today:
        st.update(day=today, day_start_equity=equity, locked=False)
    pos = positions()
    day_ret = equity / st["day_start_equity"] - 1.0 if st["day_start_equity"] else 0.0
    print(f"equity={equity:.2f} day_ret={day_ret:+.4f} locked={st['locked']} "
          f"pos={ {k: round(v[0], 4) for k, v in pos.items()} }")
    if do_flatten or st["locked"] or day_ret >= PROFIT_LOCK or day_ret <= DAILY_STOP:
        if day_ret >= PROFIT_LOCK or day_ret <= DAILY_STOP:
            st["locked"] = True
            print("daily lock/stop hit: flattening")
        flatten(st, pos, dry)
        save_state(st)
        return
    tgt = targets(equity)
    print("targets", {k: round(v) for k, v in tgt.items()})
    # Sells first (anything above target), then buys, each capped per tranche.
    for sym in sorted(set(pos) | set(tgt)):
        qty, mark = pos.get(sym, (0.0, 0.0))
        last, _ = price(sym)
        px = last or mark
        if not px:
            continue
        delta = tgt.get(sym, 0.0) - qty * px
        if delta < -equity * 0.01:
            sell_qty = min(qty, -delta / px, TRANCHE / px)
            if sell_qty > 0:
                order(st, sym, "sell", qty=sell_qty, dry=dry)
    for sym in sorted(tgt):
        qty, mark = pos.get(sym, (0.0, 0.0))
        last, _ = price(sym)
        px = last or mark
        if not px:
            continue
        delta = tgt[sym] - qty * px
        if delta > equity * 0.01:
            order(st, sym, "buy", notional=min(delta, TRANCHE), dry=dry)
    save_state(st)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--flatten", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    tick(dry=args.dry_run, do_flatten=args.flatten)
