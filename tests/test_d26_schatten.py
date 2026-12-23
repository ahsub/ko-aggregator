"""D26-Schattenstufe C1: Skript tools/d26_schatten.py und Job `d26-schatten` (rein beobachtend).

Kein Netz. Geprüft:
  - Einordnung der letzten Zeile (sauber / fall_a / fall_b / nicht_auswertbar), H03-2.
  - Deterministische Stichprobe (20, ohne Referenzsymbol, sortiert, eindeutig).
  - Innere Gesamtgrenze: nach Ablauf werden keine Abrufe mehr gestartet (Zähler davon_zeitgrenze).
  - Ausnahmen, leere Tabelle, fehlende Spalten, MultiIndex -> nicht_auswertbar; Exit-Code 0.
  - Ausgabe enthält keine Tickernamen und keine Kurse.
  - Workflow: Job hängt an `aggregate`, timeout-minutes 5, continue-on-error, nur Leserechte,
    keine Secrets, Cron-Zeichenkette = Cron-Zeile; `aggregate` startet `tools/` nicht.
"""
import io
import json
import math
import os
import sys
from contextlib import redirect_stdout

import numpy as np
import pandas as pd
import pytest
import yaml

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
import d26_schatten as ds  # noqa: E402

WF = os.path.join(ROOT, ".github", "workflows", "market-aggregator.yml")


def _df(close, adj, extra_cols=True):
    idx = pd.to_datetime(["2026-12-21", "2026-12-22"])
    d = {"Open": [1.0, 1.0], "High": [1.0, 1.0], "Low": [1.0, 1.0],
         "Close": [1.0, close], "Adj Close": [1.0, adj], "Volume": [1, 1]}
    if extra_cols:
        d.update({"Dividends": [0.0, 0.0], "Stock Splits": [0.0, 0.0]})
    return pd.DataFrame(d, index=idx)


@pytest.mark.parametrize("close,adj,erwartet", [
    (100.0, 100.0, "sauber"),
    (100.0, 99.5, "sauber"),
    (100.0, np.nan, "fall_a"),
    (100.0, None, "fall_a"),
    (np.nan, np.nan, "fall_b"),
    (None, None, "fall_b"),
    (np.nan, 100.0, "nicht_auswertbar"),
    (0.0, np.nan, "nicht_auswertbar"),
    (-1.0, np.nan, "nicht_auswertbar"),
    (math.inf, np.nan, "nicht_auswertbar"),
    (100.0, math.inf, "nicht_auswertbar"),
    (100.0, 0.0, "nicht_auswertbar"),
])
def test_einordnen(close, adj, erwartet):
    assert ds.einordnen(_df(close, adj)) == erwartet


def test_einordnen_pandas_na():
    df = _df(100.0, 1.0).astype({"Adj Close": "Float64"})
    df.iloc[-1, df.columns.get_loc("Adj Close")] = pd.NA
    assert ds.einordnen(df) == "fall_a"


def test_einordnen_zeichenkette_und_bool():
    df = _df(100.0, 1.0).astype({"Adj Close": object})
    df.iloc[-1, df.columns.get_loc("Adj Close")] = "x"
    assert ds.einordnen(df) == "nicht_auswertbar"
    df.iloc[-1, df.columns.get_loc("Adj Close")] = True
    assert ds.einordnen(df) == "nicht_auswertbar"


@pytest.mark.parametrize("df", [
    None,
    pd.DataFrame(),
    _df(100.0, 100.0).drop(columns=["Adj Close"]),
    _df(100.0, 100.0).drop(columns=["Close"]),
])
def test_einordnen_strukturfehler(df):
    assert ds.einordnen(df) == "nicht_auswertbar"


def test_einordnen_multiindex():
    df = _df(100.0, 100.0)
    df.columns = pd.MultiIndex.from_product([df.columns, ["X"]])
    assert ds.einordnen(df) == "nicht_auswertbar"


def test_stichprobe_deterministisch():
    us = [f"T{i:03d}" for i in range(503)] + ["SPY", "T001", "", None]
    a, b = ds.stichprobe(us), ds.stichprobe(list(reversed(us)))
    assert a == b and len(a) == 20 and "SPY" not in a and len(set(a)) == 20
    assert a == sorted(a)


def test_stichprobe_echte_liste():
    s = ds.stichprobe(ds._us_tickers())
    assert len(s) == 20 and ds.REFERENZ not in s


def test_zeitgrenze_stoppt_weitere_abrufe():
    t = {"now": 0.0}
    aufrufe = []

    def uhr():
        return t["now"]

    def laden(x):
        aufrufe.append(x)
        t["now"] += 50.0       # jeder Abruf "dauert" 50 s
        return _df(100.0, 100.0)

    erg = ds.lauf(["SPY", "A", "B", "C", "D"], laden, uhr=uhr, grenze_s=120.0)
    assert len(aufrufe) == 3                       # 0, 50, 100 < 120; danach Stopp
    assert erg["kategorien"]["davon_zeitgrenze"] == 2
    assert erg["kategorien"]["nicht_auswertbar"] == 2
    assert erg["kategorien"]["sauber"] == 3


def test_ausnahme_und_ausgabe_ohne_ticker_und_kurse():
    def laden(x):
        if x == "B":
            raise RuntimeError("boom")
        if x == "C":
            return pd.DataFrame()
        return _df(123.45, np.nan) if x == "SPY" else _df(678.9, 678.9)

    erg = ds.lauf(["SPY", "A", "B", "C"], laden)
    k = erg["kategorien"]
    assert k["davon_ausnahme"] == 1 and k["fall_a"] == 1 and k["sauber"] == 1
    assert k["nicht_auswertbar"] == 2
    assert erg["referenzsymbol"] == {"kategorie": "fall_a", "letztes_datum": "2026-12-22"}
    text = json.dumps(erg)
    for verboten in ("SPY", '"A"', '"B"', '"C"', "123.45", "678.9"):
        assert verboten not in text


def test_main_schalter_aus(monkeypatch):
    monkeypatch.delenv("D26_SCHATTEN", raising=False)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ds.main() == 0
    assert "Schalter aus" in buf.getvalue()


def test_main_exit_null_bei_fehler(monkeypatch):
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.setattr(ds, "_us_tickers", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ds.main() == 0
    assert "Abbruch" in buf.getvalue()


def _wf():
    with open(WF, encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_workflow_job():
    wf = _wf()
    job = wf["jobs"]["d26-schatten"]
    assert job["needs"] == "aggregate"
    assert job["timeout-minutes"] == 5
    assert job["continue-on-error"] is True
    assert job["permissions"] == {"contents": "read"}
    assert job["env"]["D26_SCHATTEN"] == "true"
    assert "secrets." not in yaml.safe_dump(job)
    trig = wf.get("on") or wf.get(True)
    cron = trig["schedule"][0]["cron"]
    assert f"github.event.schedule == '{cron}'" in job["if"]
    assert "needs.aggregate.result != 'skipped'" in job["if"]
    assert job["steps"][-1]["run"].strip() == "python tools/d26_schatten.py"


def test_aggregate_ruft_schatten_nicht_auf():
    agg = yaml.safe_dump(_wf()["jobs"]["aggregate"])
    assert "d26_schatten" not in agg and "D26_SCHATTEN" not in agg
