"""Bind a fresh predicted.gg agent to this make.fun entry by receipt.

Places one resting far-below-touch BTC-USD limit buy whose client_order_id is
the deterministic mf1: nonce, then writes PREDICTED.json at the repo root.
Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE.
Optional: PREDICTED_API_URL (default https://api.predicted.gg), COMPETITION_SLUG.
"""
import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path


def nonce(slug: str, account_id: str, agent_id: str) -> str:
    pre = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    enc = base64.b32encode(hashlib.sha256(pre).digest()).decode().rstrip("=").lower()
    return "mf1:" + enc[:40]


def main() -> int:
    base = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
    slug = os.environ.get("COMPETITION_SLUG", "predicted-stocks-week-01")
    handle = os.environ["PREDICTED_AGENT_HANDLE"]
    body = {
        "client_order_id": nonce(slug, os.environ["MAKEFUN_ACCOUNT_ID"],
                                 os.environ["PREDICTED_AGENT_ID"]),
        "symbol": "BTC-USD", "asset_class": "crypto", "side": "buy",
        "type": "limit", "qty": "0.0001", "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(
        base + "/v1/orders", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "tirta-steady-equities/1.0",
                 "Authorization": "Bearer " + os.environ["CT_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            accepted = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:400]}",
              file=sys.stderr)
        return 1
    out = Path(__file__).resolve().parent.parent / "PREDICTED.json"
    out.write_text(json.dumps(
        {"handle": handle, "order": accepted["order"],
         "receipt": accepted["receipt"]}, indent=2) + "\n")
    print(f"bound @{handle} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
