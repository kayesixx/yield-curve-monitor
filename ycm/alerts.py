"""Alert rules: curve inverts or un-inverts, big weekly moves, stale data.

``evaluate`` is pure (data + previous state in, alerts + new state out) so the
rules are easy to test; ``deliver`` does the side effects.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .data import PROJECT_DIR

STATE_DIR = PROJECT_DIR / "state"
STATE_FILE = STATE_DIR / "alerts.json"
LOG_FILE = STATE_DIR / "alerts.log"


@dataclass
class Alert:
    spread: str
    kind: str        # "inverted", "un-inverted", "big move", "stale data"
    message: str
    urgent: bool = False


def evaluate(spreads: pd.DataFrame, state: dict, move_bp: float = 15,
             stale_days: int = 7, today: date | None = None) -> tuple[list[Alert], dict]:
    today = today or date.today()
    alerts: list[Alert] = []
    new_state = {k: dict(v) for k, v in state.items()}

    for name in spreads.columns:
        s = spreads[name].dropna()
        if s.empty:
            continue
        last_date = s.index[-1].date()
        last = float(s.iloc[-1])
        prev = new_state.get(name, {})
        inverted = last < 0

        # 1. Regime change (compared with what we saw on the previous run)
        if "inverted" in prev and prev["inverted"] != inverted:
            if inverted:
                alerts.append(Alert(name, "inverted", f"{name} has INVERTED: now {last:+.0f} bp "
                                    f"(was {prev['bp']:+.0f} bp on {prev['date']})", urgent=True))
            else:
                alerts.append(Alert(name, "un-inverted", f"{name} has UN-INVERTED: now {last:+.0f} bp "
                                    f"(was {prev['bp']:+.0f} bp on {prev['date']}). Historically, "
                                    "recessions often begin after the curve re-steepens.", urgent=True))

        # 2. Big move over the last 5 trading days (once per observation date)
        if len(s) > 5:
            chg = last - float(s.iloc[-6])
            if abs(chg) >= move_bp and prev.get("move_alert_date") != str(last_date):
                direction = "steepened" if chg > 0 else "flattened"
                alerts.append(Alert(name, "big move", f"{name} {direction} {abs(chg):.0f} bp in a week "
                                    f"(now {last:+.0f} bp, threshold {move_bp:.0f} bp)"))
                new_state.setdefault(name, {})["move_alert_date"] = str(last_date)

        # 3. Data not updating (FRED down, series discontinued, network issue)
        age = (today - last_date).days
        if age > stale_days and prev.get("stale_alert_date") != str(last_date):
            alerts.append(Alert(name, "stale data", f"{name}: latest data is {age} days old ({last_date})"))
            new_state.setdefault(name, {})["stale_alert_date"] = str(last_date)

        new_state.setdefault(name, {}).update(
            {"inverted": inverted, "bp": round(last, 1), "date": str(last_date)})

    return alerts, new_state


def load_state(path: Path = STATE_FILE) -> dict:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state: dict, path: Path = STATE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True))
    tmp.replace(path)


def deliver(alerts: list[Alert], desktop: bool = True, log_path: Path = LOG_FILE) -> None:
    """Print, append to the alert log, and show a desktop notification."""
    if not alerts:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    with log_path.open("a") as f:
        for a in alerts:
            f.write(f"{stamp}\t{a.spread}\t{a.kind}\t{a.message}\n")
    for a in alerts:
        print(f"[ALERT] {a.message}")
    if desktop and shutil.which("notify-send"):
        for a in alerts:
            subprocess.run(
                ["notify-send", "-a", "Yield Curve Monitor",
                 "-u", "critical" if a.urgent else "normal",
                 f"Yield curve: {a.kind}", a.message],
                check=False, timeout=10,
            )
