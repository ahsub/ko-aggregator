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
import re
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
    ref = erg["referenzsymbol"]
    assert ref["kategorie"] == "fall_a" and ref["letztes_datum"] == "2026-12-22"
    assert ref["meta_preis"] is False and ref["meta_zeit"] == "unbekannt"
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
    assert '"status": "abbruch"' in buf.getvalue()


def _wf():
    with open(WF, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _secret_nur_im_letzten_schritt(job):
    """PB08-1: FINNHUB_KEY nur in der env des Schritts, der das Skript startet."""
    assert "secrets." not in yaml.safe_dump(job.get("env", {}))
    *vorher, letzter = job["steps"]
    for st in vorher:
        assert "secrets." not in yaml.safe_dump(st), st.get("name")
    assert letzter["run"].strip() == "python tools/d26_schatten.py"
    assert letzter["env"] == {"FINNHUB_KEY": "${{ secrets.FINNHUB_KEY }}"}
    assert re.findall(r"secrets\.(\w+)", yaml.safe_dump(job)) == ["FINNHUB_KEY"]


def test_secret_position_gegenprobe():
    """Gegenprobe zu PB08-1: Secret auf Job-Ebene oder in fremdem Schritt wird erkannt."""
    gut = {"env": {"D26_SCHATTEN": "true"},
           "steps": [{"name": "Checkout"}, {"env": {"FINNHUB_KEY": "${{ secrets.FINNHUB_KEY }}"},
                                             "run": "python tools/d26_schatten.py"}]}
    _secret_nur_im_letzten_schritt(gut)
    job_ebene = {"env": {"FINNHUB_KEY": "${{ secrets.FINNHUB_KEY }}"}, "steps": gut["steps"]}
    fremd = {"env": {}, "steps": [{"name": "pip", "env": {"FINNHUB_KEY": "${{ secrets.FINNHUB_KEY }}"}},
                                  gut["steps"][1]]}
    for schlecht in (job_ebene, fremd):
        with pytest.raises(AssertionError):
            _secret_nur_im_letzten_schritt(schlecht)


def test_workflow_job():
    wf = _wf()
    job = wf["jobs"]["d26-schatten"]
    assert job["needs"] == "aggregate"
    assert job["timeout-minutes"] == 5
    assert job["continue-on-error"] is True
    assert job["permissions"] == {"contents": "read"}
    assert job["env"]["D26_SCHATTEN"] == "true"
    _secret_nur_im_letzten_schritt(job)
    trig = wf.get("on") or wf.get(True)
    cron = trig["schedule"][0]["cron"]
    assert f"github.event.schedule == '{cron}'" in job["if"]
    assert "needs.aggregate.result != 'skipped'" in job["if"]
    assert job["steps"][-1]["run"].strip() == "python tools/d26_schatten.py"


def test_aggregate_ruft_schatten_nicht_auf():
    agg = yaml.safe_dump(_wf()["jobs"]["aggregate"])
    assert "d26_schatten" not in agg and "D26_SCHATTEN" not in agg


class _Seltsam:
    """Objekt mit mehrdeutigem bzw. werfendem Vergleich (PB05-2)."""
    def __ne__(self, other):
        raise ValueError("mehrdeutig")
    __eq__ = __ne__
    def __float__(self):
        return 100.0


@pytest.mark.parametrize("spalte", ["Close", "Adj Close"])
@pytest.mark.parametrize("wert", ["100", "nan", _Seltsam(), np.array([1.0, 2.0])])
def test_ungueltige_typen_nicht_auswertbar(spalte, wert):
    df = _df(100.0, 100.0).astype({spalte: object})
    df.iat[-1, df.columns.get_loc(spalte)] = wert
    assert ds.einordnen(df) == "nicht_auswertbar"


def test_numpy_zahlen_gelten():
    df = _df(100.0, 100.0).astype({"Close": "float32"})
    assert ds.einordnen(df) == "sauber"


def test_yfinance_fehlerlog_tickerfrei(monkeypatch, capfd, caplog):
    """PB05-1 (für C1b angepasst): echte yfinance-1.5.2-Strecke Ticker.history -> fehlende Zeitzone
    -> logger.error mit Symbol (scrapers/history.py Z. 128-139). Kein Netz: _get_ticker_tz -> None."""
    import logging
    import yfinance as yf
    import yfinance.base as yfb

    monkeypatch.setattr(yfb.TickerBase, "_get_ticker_tz", lambda self, timeout: None)
    sym = "ZZQXTESTSYM"
    lg = logging.getLogger("yfinance")
    alt = (lg.disabled, lg.propagate, lg.level, list(lg.handlers))
    try:
        # Kontrolle: ohne Stummschaltung erscheint das Symbol (der Pfad wird wirklich durchlaufen)
        lg.disabled, lg.propagate = False, True
        lg.setLevel(logging.NOTSET)
        with caplog.at_level(logging.ERROR):
            yf.Ticker(sym).history(start="2026-01-01", end="2026-01-10", interval="1d",
                                   auto_adjust=False, actions=True)
        kontrolle = caplog.text + "".join(capfd.readouterr())
        assert sym in kontrolle
        caplog.clear()
        # Prüfung: mit Stummschaltung und leise() erscheint es nirgends
        ds.stumm_schalten()
        with caplog.at_level(logging.DEBUG):
            erg = ds.lauf([sym], lambda x: ds.yf_laden(yf, x, "2026-01-01", "2026-01-10"))
            print("[D26-SCHATTEN] " + json.dumps(erg))
        aus = caplog.text + "".join(capfd.readouterr())
        assert sym not in aus and sym.lower() not in aus.lower()
        assert erg["kategorien"]["nicht_auswertbar"] == 1
    finally:
        lg.disabled, lg.propagate = alt[0], alt[1]
        lg.setLevel(alt[2])
        for h in alt[3]:
            if h not in lg.handlers:
                lg.addHandler(h)


# ── C1b: Volumen und Metadaten ────────────────────────────────────────────────

def _ts(ny_iso):
    from zoneinfo import ZoneInfo
    from datetime import datetime
    return int(datetime.fromisoformat(ny_iso).replace(tzinfo=ZoneInfo("America/New_York")).timestamp())


@pytest.mark.parametrize("meta,r,erwartet", [
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-23T16:00:00")}, "2026-12-23", (True, "nach_schluss")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-23T15:59:00")}, "2026-12-23", (True, "vor_schluss")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-24T13:00:00")}, "2026-12-24", (True, "nach_schluss")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-24T12:59:00")}, "2026-12-24", (True, "vor_schluss")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-22T16:00:00")}, "2026-12-23", (True, "anderer_tag")),
    ({"regularMarketPrice": "500", "regularMarketTime": _ts("2026-12-23T16:00:00")}, "2026-12-23", (False, "nach_schluss")),
    ({"regularMarketPrice": float("nan"), "regularMarketTime": None}, "2026-12-23", (False, "unbekannt")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": "x"}, "2026-12-23", (True, "unbekannt")),
    ({"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-23T16:00:00")}, None, (True, "unbekannt")),
    ({}, "2026-12-23", (False, "unbekannt")),
    (None, "2026-12-23", (False, "unbekannt")),
    ("kaputt", "2026-12-23", (False, "unbekannt")),
])
def test_meta_einordnen(meta, r, erwartet):
    assert ds.meta_einordnen(meta, r) == erwartet


def test_meta_zeit_als_datetime():
    from datetime import datetime, timezone
    t = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc)   # 16:30 ET
    assert ds.meta_einordnen({"regularMarketPrice": 1.0, "regularMarketTime": t}, "2026-12-23") == (True, "nach_schluss")
    naiv = datetime(2026, 12, 23, 21, 30)
    assert ds.meta_einordnen({"regularMarketPrice": 1.0, "regularMarketTime": naiv}, "2026-12-23")[1] == "unbekannt"


@pytest.mark.parametrize("v,erwartet", [(1000, True), (0, False), (np.nan, None), ("5", None), (True, None)])
def test_volumen_positiv(v, erwartet):
    df = _df(np.nan, np.nan).astype({"Volume": object})
    df.iat[-1, df.columns.get_loc("Volume")] = v
    assert ds.volumen_positiv(df) is erwartet


def test_volumen_strukturfehler():
    assert ds.volumen_positiv(None) is None
    assert ds.volumen_positiv(pd.DataFrame()) is None
    assert ds.volumen_positiv(_df(1.0, 1.0).drop(columns=["Volume"])) is None


def test_lauf_zaehlt_metadaten_je_kategorie_ohne_preise():
    meta = {"regularMarketPrice": 987.65, "regularMarketTime": _ts("2026-12-22T16:05:00")}

    def laden(x):
        return (_df(np.nan, np.nan), meta) if x == "SPY" else (_df(100.0, 100.0), None)

    erg = ds.lauf(["SPY", "A"], laden)
    mz = erg["metadaten_je_kategorie"]
    assert mz["fall_b"]["preis_ja"] == 1 and mz["fall_b"]["nach_schluss"] == 1
    assert mz["sauber"]["preis_nein"] == 1 and mz["sauber"]["unbekannt"] == 1
    assert erg["volumen_letzte_zeile_positiv"] == {"ja": 2, "nein": 0, "unbekannt": 0}
    ref = erg["referenzsymbol"]
    assert ref["kategorie"] == "fall_b" and ref["meta_preis"] is True and ref["meta_zeit"] == "nach_schluss"
    assert "987.65" not in json.dumps(erg) and "SPY" not in json.dumps(erg)


def test_lauf_kennzeichnung(monkeypatch):
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.setenv("D26_SCHATTEN_LAUF", "tag_06")
    import yfinance as yf
    monkeypatch.setattr(ds, "_us_tickers", lambda: ["A", "B"])
    monkeypatch.setattr(ds, "yf_laden", lambda y, t, s, e: (_df(100.0, 100.0), None))
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ds.main() == 0
    zeile = buf.getvalue().strip().split("[D26-SCHATTEN] ", 1)[1]
    erg = json.loads(zeile)
    assert erg["lauf"] == "tag_06" and erg["status"] == "ok" and erg["gemessen_utc"].endswith("Z")


WF_TAG = os.path.join(ROOT, ".github", "workflows", "d26-schatten-tag.yml")


def test_workflow_tagesmessung():
    with open(WF_TAG, encoding="utf-8") as f:
        wf = yaml.safe_load(f)
    trig = wf.get("on") or wf.get(True)
    assert list(trig.keys()) == ["schedule"]                    # kein manueller Start
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["d26-schatten-tag"]
    assert job["timeout-minutes"] == 5 and job["continue-on-error"] is True
    assert job["env"]["D26_SCHATTEN"] == "true" and job["env"]["D26_SCHATTEN_LAUF"] == "tag"
    _secret_nur_im_letzten_schritt(job)
    assert re.findall(r"secrets\.(\w+)", yaml.safe_dump(wf)) == ["FINNHUB_KEY"]
    assert job["steps"][-1]["run"].strip() == "python tools/d26_schatten.py"



# ── Finnhub-Vergleich ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("a,b,erwartet", [
    (100.0, 100.0, "bis_0_01_pct"), (100.009, 100.0, "bis_0_01_pct"), (100.05, 100.0, "bis_0_1_pct"),
    (101.0, 100.0, "ueber_0_1_pct"), (0, 100.0, "unvergleichbar"), (100.0, None, "unvergleichbar"),
    ("100", 100.0, "unvergleichbar"), (float("nan"), 100.0, "unvergleichbar"),
])
def test_abweichung_klasse(a, b, erwartet):
    assert ds.abweichung_klasse(a, b) == erwartet


def test_finnhub_einordnen():
    q = {"c": 500.0, "t": _ts("2026-12-23T16:00:00"), "pc": 499.0}
    assert ds.finnhub_einordnen(q, "2026-12-23", 500.0) == (True, "nach_schluss", "bis_0_01_pct")
    assert ds.finnhub_einordnen({"c": 0, "t": 0}, "2026-12-23", 500.0) == (False, "unbekannt", "unvergleichbar")
    assert ds.finnhub_einordnen(None, "2026-12-23", 500.0) == (False, "unbekannt", "unvergleichbar")
    assert ds.finnhub_einordnen("x", "2026-12-23", None) == (False, "unbekannt", "unvergleichbar")


def test_finnhub_schluessel_nie_in_ausgabe(monkeypatch, capfd, caplog):
    """PB08-2: Schlüssel nur im Header, nie in der URL; nichts in stdout, stderr oder Logging,
    auch bei DEBUG und bei einer Ausnahme, deren Text den Schlüssel enthält."""
    import logging
    import requests
    geheim = "GEHEIMSCHLUESSEL123"
    gesehen = []

    class _Antwort:
        status_code = 200
        def json(self):
            return {"c": 500.0, "t": _ts("2026-12-23T16:00:00")}

    def fake_get(url, params=None, headers=None, timeout=None):
        gesehen.append((url, dict(params or {}), dict(headers or {})))
        print(f"debug {url} {params} {headers}")
        logging.getLogger("urllib3.connectionpool").debug(f"GET {url} {headers}")
        logging.getLogger().error(f"root {headers}")
        if params["symbol"] == "B":
            raise RuntimeError(f"fehler mit {headers['X-Finnhub-Token']}")
        return _Antwort()

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.setenv("FINNHUB_KEY", geheim)
    monkeypatch.setattr(ds, "_us_tickers", lambda: ["A", "B"])
    meta = {"regularMarketPrice": 500.0, "regularMarketTime": _ts("2026-12-23T16:00:00")}
    monkeypatch.setattr(ds, "yf_laden", lambda y, t, s, e: (_df(np.nan, np.nan), meta))
    logging.getLogger("urllib3").setLevel(logging.DEBUG)
    vorher = logging.root.manager.disable
    logging.disable(logging.NOTSET)           # Logging sicher an, unabhängig von anderen Tests
    try:
        with caplog.at_level(logging.DEBUG):
            assert ds.main() == 0
        danach = logging.root.manager.disable
    finally:
        logging.disable(vorher)
    aus = "".join(capfd.readouterr()) + caplog.text
    assert geheim not in aus and "debug" not in aus and "root" not in aus
    assert danach == logging.NOTSET                                  # leise() stellt den Zustand wieder her
    for url, params, headers in gesehen:
        assert url == ds.FINNHUB_URL and geheim not in url
        assert "token" not in params and geheim not in str(params)
        assert headers == {"X-Finnhub-Token": geheim}
    erg = json.loads(aus.strip().split("[D26-SCHATTEN] ", 1)[1].splitlines()[0])
    assert erg["finnhub_status"] == "schluessel_gesetzt"
    assert erg["finnhub_abrufe"] == {"angefragt": 3, "nicht_gestartet_zeitgrenze": 0, "ohne_antwort": 1,
                                     "antwort_ohne_preis": 0, "antwort_mit_preis": 2}
    fb = erg["finnhub_je_kategorie"]["fall_b"]
    assert fb["preis_ja"] == 2 and fb["preis_nein"] == 1 and fb["bis_0_01_pct"] == 2 and fb["unvergleichbar"] == 1


def test_finnhub_zaehler_zeitgrenze_und_unbrauchbar():
    t = {"now": 0.0}
    def uhr():
        return t["now"]
    def laden(x):
        t["now"] += 50.0
        return _df(100.0, 100.0), None
    def fh(x):
        return {"error": "x"} if x == "SPY" else {"c": 1.0, "t": 0}
    erg = ds.lauf(["SPY", "A", "B"], laden, uhr=uhr, grenze_s=120.0, fh_laden=fh)
    # SPY: Zeit 50 -> angefragt; A: 100 -> angefragt; B: 150 -> beides nicht gestartet
    assert erg["finnhub_abrufe"] == {"angefragt": 2, "nicht_gestartet_zeitgrenze": 1, "ohne_antwort": 0,
                                     "antwort_ohne_preis": 1, "antwort_mit_preis": 1}
    # PB10-1: B (nicht gestartet) erscheint in keinem kategoriespezifischen Ergebniszähler
    fz = erg["finnhub_je_kategorie"]
    summe_preis = sum(v["preis_ja"] + v["preis_nein"] for v in fz.values())
    summe_zeit = sum(v[z] for v in fz.values() for z in ds.ZEITKLASSEN)
    summe_abw = sum(v[a] for v in fz.values() for a in ds.ABWEICHUNG)
    assert summe_preis == summe_zeit == summe_abw == 2                 # nur SPY und A
    assert fz["nicht_auswertbar"]["preis_nein"] == 0 and fz["nicht_auswertbar"]["unvergleichbar"] == 0
    assert fz["sauber"]["preis_ja"] == 1 and fz["sauber"]["preis_nein"] == 1


def test_yahoo_zeitgrenze_nicht_in_ergebniszaehlern():
    """Klassenkorrektur zu PB10-1: auch Yahoo-Metadaten und Volumen nur für gestartete Abrufe."""
    t = {"now": 0.0}
    def uhr():
        return t["now"]
    def laden(x):
        t["now"] += 70.0
        return _df(100.0, 100.0), {"regularMarketPrice": 1.0}
    erg = ds.lauf(["SPY", "A", "B"], laden, uhr=uhr, grenze_s=120.0)
    assert erg["kategorien"]["davon_zeitgrenze"] == 1
    mz = erg["metadaten_je_kategorie"]
    assert sum(v["preis_ja"] + v["preis_nein"] for v in mz.values()) == 2
    assert mz["nicht_auswertbar"]["preis_nein"] == 0 and mz["nicht_auswertbar"]["unbekannt"] == 0
    assert sum(erg["volumen_letzte_zeile_positiv"].values()) == 2


def test_finnhub_ohne_schluessel(monkeypatch, capfd):
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.delenv("FINNHUB_KEY", raising=False)
    monkeypatch.setattr(ds, "_us_tickers", lambda: ["A"])
    monkeypatch.setattr(ds, "yf_laden", lambda y, t, s, e: (_df(100.0, 100.0), None))
    assert ds.main() == 0
    erg = json.loads("".join(capfd.readouterr()).strip().split("[D26-SCHATTEN] ", 1)[1])
    assert erg["finnhub_status"] == "kein_schluessel" and erg["finnhub_je_kategorie"] is None


def test_finnhub_http_fehler(monkeypatch):
    import requests

    class _A:
        status_code = 429
        def json(self):
            return {}
    monkeypatch.setattr(requests, "get", lambda *a, **k: _A())
    assert ds.finnhub_laden("A", "k") is None


# ── PB07-1 / PB07-2 ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("tag", ["2026-11-27", "2026-12-24", "2027-11-26", "2028-07-03",
                                 "2028-11-24", "2029-07-03", "2029-11-23", "2029-12-24"])
def test_fruehschluss_alle_bekannten_tage(tag):
    m = lambda hhmm: {"regularMarketPrice": 1.0, "regularMarketTime": _ts(f"{tag}T{hhmm}:00")}
    assert ds.meta_einordnen(m("12:59"), tag) == (True, "vor_schluss")
    assert ds.meta_einordnen(m("13:00"), tag) == (True, "nach_schluss")
    assert ds.meta_einordnen(m("14:00"), tag) == (True, "nach_schluss")   # PB07-1 Gegenprobe


def test_regulaerer_tag_16_uhr():
    m = lambda hhmm: {"regularMarketPrice": 1.0, "regularMarketTime": _ts(f"2027-11-24T{hhmm}:00")}
    assert ds.meta_einordnen(m("14:00"), "2027-11-24")[1] == "vor_schluss"
    assert ds.meta_einordnen(m("16:00"), "2027-11-24")[1] == "nach_schluss"


@pytest.mark.parametrize("tag", ["2030-01-02", "2025-12-31"])
def test_ausserhalb_kalender_unbekannt(tag):
    m = {"regularMarketPrice": 1.0, "regularMarketTime": _ts(f"{tag}T16:30:00")}
    assert ds.meta_einordnen(m, tag) == (True, "unbekannt")


@pytest.mark.parametrize("r", [None, "kaputt", "NaT", "2026-02-30", "2026-12-23x", 20261223, b"2026-12-23"])
def test_ungueltiges_referenzdatum_unbekannt(r):
    m = {"regularMarketPrice": 1.0, "regularMarketTime": _ts("2026-12-23T16:30:00")}
    assert ds.meta_einordnen(m, r) == (True, "unbekannt")


def test_gueltiges_datum_anderer_tag_bleibt():
    m = {"regularMarketPrice": 1.0, "regularMarketTime": _ts("2026-12-22T16:30:00")}
    assert ds.meta_einordnen(m, "2026-12-23") == (True, "anderer_tag")


def test_letztes_datum_nat_wird_unbekannt():
    df = _df(np.nan, np.nan)
    df.index = pd.DatetimeIndex([pd.Timestamp("2026-12-22"), pd.NaT])
    d = ds._letztes_datum(df)
    m = {"regularMarketPrice": 1.0, "regularMarketTime": _ts("2026-12-23T16:30:00")}
    assert ds.meta_einordnen(m, d)[1] == "unbekannt"


# ── C1c: Kursfelder und Vergleich mit dem Schlusskurs ─────────────────────────
# Sollverhalten: Auftrag Axel 25.12.2026, 05:15 (Felder getrennt messen; Vergleich nur für denselben
# Handelstag; negatives und uneindeutiges Ergebnis müssen sichtbar werden).

NACH = _ts("2026-12-22T16:00:01")


def _zeile(**w):
    """Letzte Zeile (22.12.2026) mit einzeln gesetzten Feldern; Vorzeile vollständig."""
    df = _df(100.0, 100.0).astype(object)
    for k, v in w.items():
        df.iat[-1, df.columns.get_loc(k.replace("_", " "))] = v
    return df


def _m(preis, zeit=NACH, **k):
    return {"regularMarketPrice": preis, "regularMarketTime": zeit, **k}


@pytest.mark.parametrize("feld", ds.PREISFELDER)
@pytest.mark.parametrize("wert,soll", [(5.0, "gueltig"), (np.nan, "fehlt"), (None, "fehlt"), (pd.NA, "fehlt"),
                                       (0.0, "ungueltig"), (-1.0, "ungueltig"), (math.inf, "ungueltig"),
                                       ("5", "ungueltig"), (True, "ungueltig")])
def test_feld_wird_einzeln_bewertet(feld, wert, soll):
    z = ds.feldzustaende(_zeile(**{feld.replace(" ", "_"): wert}))
    assert z[feld] == soll
    assert all(v in ("gueltig", "positiv") for f, v in z.items() if f != feld)


@pytest.mark.parametrize("wert,soll", [(7, "positiv"), (0, "null_oder_fehlt"), (np.nan, "null_oder_fehlt"),
                                       (-1, "ungueltig"), ("7", "ungueltig")])
def test_feld_volumen(wert, soll):
    assert ds.feldzustaende(_zeile(Volume=wert))["Volume"] == soll


def test_fehlender_schluss_sagt_nichts_ueber_andere_felder():
    nur_schluss = _zeile(Close=np.nan, Adj_Close=np.nan)
    alles = _zeile(Open=np.nan, High=np.nan, Low=np.nan, Close=np.nan, Adj_Close=np.nan)
    assert ds.einordnen(nur_schluss) == ds.einordnen(alles) == "fall_b"      # bisher nicht unterscheidbar
    assert ds.feldmuster(ds.feldzustaende(nur_schluss)) == "OHL--V"
    assert ds.feldmuster(ds.feldzustaende(alles)) == "-----V"


def test_feldmuster_spalte_fehlt_und_ungueltig():
    assert ds.feldmuster(ds.feldzustaende(_zeile(Open=0.0).drop(columns=["Low"]))) == "!H?CAV"


@pytest.mark.parametrize("df", [None, pd.DataFrame()])
def test_feldzustaende_ohne_zeile(df):
    assert ds.feldzustaende(df) is None
    assert ds.schlusskurs_vergleich(df, _m(1.0), 1.0, NACH) == "keine_zeile"


def test_ohlc_stimmig():
    def f(o, h, l, c):
        df = _zeile(Open=o, High=h, Low=l, Close=c)
        return ds.ohlc_stimmig(df, ds.feldzustaende(df))
    assert f(10.0, 12.0, 9.0, 11.0) == "ja"
    assert f(10.0, 10.5, 9.0, 11.0) == "nein" and f(10.0, 12.0, 10.5, 11.0) == "nein"
    assert f(np.nan, 12.0, 9.0, 11.0) == "nicht_pruefbar"


@pytest.mark.parametrize("schluss,preis,zeit,soll", [
    # positives Ergebnis
    (690.3800048828125, 690.38, NACH, "bis_0_01_pct"),
    # negatives Ergebnis: Abweichungen dürfen nicht verschwinden
    (690.38, 690.42, NACH, "bis_0_01_pct"), (690.38, 690.80, NACH, "bis_0_1_pct"),
    (690.38, 700.00, NACH, "ueber_0_1_pct"), (690.38, 680.00, NACH, "ueber_0_1_pct"),
    # uneindeutig: kein Vergleich, mit Grund
    (np.nan, 690.38, NACH, "zeile_ohne_schluss"), (0.0, 690.38, NACH, "schluss_ungueltig"),
    (690.38, None, NACH, "kein_preis"), (690.38, 0, NACH, "kein_preis"),
    (690.38, "690.38", NACH, "kein_preis"),
    (690.38, 690.38, None, "zeit_unbekannt"),
    (690.38, 690.38, _ts("2026-12-22T15:59:59"), "vor_schluss"),
    (690.38, 690.38, _ts("2026-12-23T16:00:01"), "anderer_tag"),    # späterer Handelstag
    (690.38, 690.38, _ts("2026-12-23T00:00:01"), "anderer_tag"),    # Tageswechsel New York
    (690.38, 690.38, _ts("2026-12-21T16:00:01"), "anderer_tag"),    # früherer Handelstag
])
def test_schlusskurs_vergleich(schluss, preis, zeit, soll):
    df = _zeile(Close=schluss, Adj_Close=schluss)
    erg = ds.schlusskurs_vergleich(df, _m(preis, zeit), preis, zeit)
    assert erg == soll and erg in ds.VERGLICHEN + ds.NICHT_VERGLICHEN


def test_doppelzeile_wird_nicht_verglichen_echte_yfinance_funktion():
    """Zwei Yahoo-Zeilen für denselben Tag: yfinance behält nur die letzte und setzt 'lastTrade'."""
    from yfinance import utils
    idx = pd.DatetimeIndex(["2026-12-21 09:30", "2026-12-22 09:30", "2026-12-22 16:00:01"], tz="America/New_York")
    q = pd.DataFrame({c: [1.0, 2.0, 3.0] for c in ("Open", "High", "Low", "Close", "Adj Close")}, index=idx)
    q["Volume"] = [1, 1, 1]
    df, dropped = utils.fix_Yahoo_returning_live_separate(q, "1d", "America/New_York", False)
    assert dropped is not None and len(df) == 2 and df.iloc[-1]["Close"] == 3.0
    meta = _m(3.0, lastTrade={"Price": 2.0, "Time": dropped.name})
    assert ds.schlusskurs_vergleich(df, meta, 3.0, NACH) == "doppelzeile"
    assert ds.schlusskurs_vergleich(df, _m(3.0), 3.0, NACH) == "bis_0_01_pct"     # Kontrolle ohne Kennzeichen


def _chart(close, meta_preis):
    t = [_ts("2026-12-21T09:30:00"), _ts("2026-12-22T09:30:00")]
    return {"chart": {"error": None, "result": [{
        "meta": {"currency": "USD", "instrumentType": "EQUITY", "exchangeTimezoneName": "America/New_York",
                 "regularMarketPrice": meta_preis, "regularMarketTime": NACH, "priceHint": 2,
                 "validRanges": ["1d"]},
        "timestamp": t,
        "indicators": {"quote": [{"open": [1.0, None], "high": [1.0, None], "low": [1.0, None],
                                  "close": [1.0, close], "volume": [10, 20]}],
                       "adjclose": [{"adjclose": [1.0, close]}]}}]}}


@pytest.mark.parametrize("close,muster,soll", [(None, "-----V", "zeile_ohne_schluss"),
                                               (55.0, "---CAV", "ueber_0_1_pct")])
def test_echte_yfinance_strecke_fuellt_nicht_aus_metadaten(monkeypatch, close, muster, soll):
    """Kein Zirkelschluss in yfinance 1.5.2: Weder ein fehlender noch ein abweichender Schlusskurs wird
    durch regularMarketPrice ersetzt. Echte Strecke Ticker.history mit nachgebildeter Antwort, kein Netz.
    Zugleich Nachweis: genau eine Yahoo-Anfrage je Titel."""
    import yfinance as yf
    import yfinance.base as yfb
    from yfinance.data import YfData
    anfragen = []

    class _A:
        text = ""
        def json(self):
            return _chart(close, 77.0)

    def get(self, url=None, params=None, timeout=None, **k):
        anfragen.append(url)
        return _A()
    monkeypatch.setattr(yfb.TickerBase, "_get_ticker_tz", lambda self, timeout: "America/New_York")
    monkeypatch.setattr(YfData, "get", get)
    monkeypatch.setattr(YfData, "cache_get", get)
    df, meta = ds.yf_laden(yf, "ZZQX", "2024-12-23", "2026-12-23")
    assert len(anfragen) == 1
    assert ds._letztes_datum(df) == "2026-12-22" and meta["regularMarketPrice"] == 77.0
    assert ds.feldmuster(ds.feldzustaende(df)) == muster
    assert ds.schlusskurs_vergleich(df, meta, 77.0, NACH) == soll


def _summe(v):
    return sum(sum(x.values()) for x in v.values())


def test_lauf_c1c_jeder_titel_genau_einmal_und_datum_getrennt():
    """Gemischte Stichprobe: gleich, abweichend, ohne Schluss, ältere letzte Zeile, Ausnahme, leer."""
    alt = _zeile().iloc[:1]                                     # letzte Zeile 21.12.
    daten = {"SPY": (_zeile(), _m(100.0)), "A": (_zeile(), _m(150.0)),
             "B": (_zeile(Close=np.nan, Adj_Close=np.nan), _m(100.0)), "C": (alt, _m(1.0)),
             "E": (pd.DataFrame(), None)}

    def laden(x):
        if x == "D":
            raise RuntimeError("boom")
        return daten[x]
    erg = ds.lauf(["SPY", "A", "B", "C", "D", "E"], laden, fh_laden=lambda x: {"c": 100.0, "t": NACH})
    v = erg["vergleich_mit_schlusskurs"]
    assert v["yahoo_meta"] == {"2026-12-21": {"anderer_tag": 1},
                               "2026-12-22": {"bis_0_01_pct": 1, "ueber_0_1_pct": 1, "zeile_ohne_schluss": 1},
                               "ohne_datum": {"keine_antwort": 1, "keine_zeile": 1}}
    # PB12-3: Finnhub hat für D (Yahoo-Ausnahme) und E (leer) geantwortet; es fehlt nur die Referenz
    assert v["finnhub"] == {"2026-12-21": {"anderer_tag": 1}, "ohne_datum": {"keine_zeile": 2},
                            "2026-12-22": {"bis_0_01_pct": 2, "zeile_ohne_schluss": 1}}
    assert erg["finnhub_abrufe"]["antwort_mit_preis"] == 6 and erg["finnhub_abrufe"]["ohne_antwort"] == 0
    assert erg["ohne_kurszeile"] == {"nicht_gestartet": 0, "keine_antwort": 1, "keine_zeile": 1}
    assert erg["schlusskursreferenz"] == {"nutzbar": 3, "zeile_ohne_schluss": 1, "schluss_ungueltig": 0,
                                          "doppelzeile": 0, "keine_zeile": 2}
    assert erg["davon_cent_gleich"] == {"yahoo_meta": {"ja": 1, "nein": 1}, "finnhub": {"ja": 2, "nein": 0}}
    assert _summe(v["yahoo_meta"]) == _summe(v["finnhub"]) == erg["gesamt_n"] == 6
    assert sum(erg["feldmuster"].values()) + sum(erg["ohne_kurszeile"].values()) == 6
    for f in erg["kursfelder"].values():
        assert sum(f.values()) == 4
    assert erg["referenzsymbol"]["vergleich_yahoo_meta"] == "bis_0_01_pct"
    text = json.dumps(erg)
    for verboten in ("SPY", '"A"', '"B"', '"C"', '"D"', '"E"', "100.0", "150.0"):
        assert verboten not in text


def test_lauf_c1c_zeitgrenze_ist_nicht_gestartet():
    t = {"now": 0.0}

    def laden(x):
        t["now"] += 70.0
        return _zeile(), _m(100.0)
    erg = ds.lauf(["SPY", "A", "B"], laden, uhr=lambda: t["now"], grenze_s=120.0,
                  fh_laden=lambda x: {"c": 100.0, "t": NACH})
    v = erg["vergleich_mit_schlusskurs"]
    assert v["yahoo_meta"] == {"2026-12-22": {"bis_0_01_pct": 2}, "ohne_datum": {"nicht_gestartet": 1}}
    assert v["finnhub"] == {"2026-12-22": {"bis_0_01_pct": 1, "nicht_gestartet": 1},
                            "ohne_datum": {"nicht_gestartet": 1}}
    assert erg["ohne_kurszeile"]["nicht_gestartet"] == 1


def test_lauf_c1c_finnhub_ohne_antwort_und_ohne_schluessel():
    erg = ds.lauf(["SPY"], lambda x: (_zeile(), _m(100.0)), fh_laden=lambda x: None)
    assert erg["vergleich_mit_schlusskurs"]["finnhub"] == {"2026-12-22": {"keine_antwort": 1}}
    ohne = ds.lauf(["SPY"], lambda x: (_zeile(), _m(100.0)))
    assert set(ohne["pruefsummen"]) == set(ohne["vergleich_mit_schlusskurs"]) == {"yahoo_meta"}


def test_pruefsummen_erkennen_jede_aenderung():
    a = [("SPY", 100.0, NACH, "nach_schluss"), ("A", 5.25, NACH, "nach_schluss")]
    p = ds.pruefsummen(a)
    assert p == ds.pruefsummen(list(a)) and p["n_gueltig"] == p["n_gesamt"] == 2
    preis = ds.pruefsummen([a[0], ("A", 5.26, NACH, "nach_schluss")])
    assert preis["preise"] != p["preise"] and preis["preise_und_zeiten"] != p["preise_und_zeiten"]
    zeit = ds.pruefsummen([a[0], ("A", 5.25, NACH + 1, "anderer_tag")])
    assert zeit["preise"] == p["preise"] and zeit["preise_und_zeiten"] != p["preise_und_zeiten"]
    assert p["n_nach_schluss"] == 2 and zeit["n_nach_schluss"] == 1 and zeit["n_gueltig"] == 2
    fehlt = ds.pruefsummen([a[0], ("A", None, None, "unbekannt")])
    assert fehlt["n_gueltig"] == 1 and fehlt["preise"] != p["preise"]


def test_zeitspanne():
    from datetime import datetime, timezone
    assert ds.zeitspanne([None, "x"]) == {"n": 0, "von": None, "bis": None}
    z = ds.zeitspanne([datetime(2026, 12, 24, 18, 0, 2, tzinfo=timezone.utc), None,
                       int(datetime(2026, 12, 24, 18, 0, 0, tzinfo=timezone.utc).timestamp())])
    assert z == {"n": 2, "von": "2026-12-24T18:00:00Z", "bis": "2026-12-24T18:00:02Z"}


def test_main_c1c_abrufzeit_und_felder(monkeypatch, capfd):
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.delenv("FINNHUB_KEY", raising=False)
    monkeypatch.setattr(ds, "_us_tickers", lambda: ["A"])
    monkeypatch.setattr(ds, "yf_laden", lambda y, t, s, e: (_zeile(), _m(100.0)))
    assert ds.main() == 0
    erg = json.loads("".join(capfd.readouterr()).strip().split("[D26-SCHATTEN] ", 1)[1])
    assert erg["schema"] == "d26_schatten/3" and erg["status"] == "ok"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", erg["abruf_utc"]["beginn"])
    assert erg["abruf_utc"]["beginn"] <= erg["abruf_utc"]["ende"]


def _nacht_und_spaeter(spaeter):
    """Nachtlauf: Zeile ohne Schluss, nur Metadatenpreis. Späterer Lauf: Zeile gefüllt, Metadaten schon
    vom nächsten Handelstag. Rückgabe: (Summe Nacht, Eintrag des späteren Laufs, Vergleichszustände)."""
    preise = {"SPY": 690.38, "A": 12.34}
    nacht = ds.lauf(list(preise), lambda x: (_zeile(Close=np.nan, Adj_Close=np.nan), _m(preise[x])))
    neu = _ts("2026-12-23T10:00:00")
    danach = ds.lauf(list(preise), lambda x: (_zeile(Close=spaeter[x], Adj_Close=spaeter[x]), _m(1.0, neu)))
    return (nacht["pruefsummen"]["yahoo_meta"]["preise_cent"],
            danach["pruefsummen_schlusskurse"]["2026-12-22"],
            danach["vergleich_mit_schlusskurs"]["yahoo_meta"])


def test_nachtpreis_gegen_spaeteren_schlusskurs_gleich():
    n, s, v = _nacht_und_spaeter({"SPY": 690.3800048828125, "A": 12.34000015258789})
    assert n == s["cent"] and s["n_gueltig"] == s["n_gesamt"] == 2
    assert v == {"2026-12-22": {"anderer_tag": 2}}           # direkter Vergleich wäre hier nicht möglich


@pytest.mark.parametrize("spaeter,n_gueltig", [({"SPY": 690.38, "A": 12.35}, 2), ({"SPY": 690.38, "A": np.nan}, 1)])
def test_nachtpreis_gegen_spaeteren_schlusskurs_ungleich(spaeter, n_gueltig):
    n, s, _ = _nacht_und_spaeter(spaeter)
    assert n != s["cent"] and s["n_gueltig"] == n_gueltig


def test_schlusskurse_tage_und_strukturfehler():
    assert ds.schlusskurse_letzte_tage(None) == ds.schlusskurse_letzte_tage(pd.DataFrame()) == {}
    assert ds.schlusskurse_letzte_tage(_zeile().drop(columns=["Close"])) == {}
    erg = ds.pruefsummen_schlusskurse([("SPY", {"2026-12-21": 1.0, "2026-12-22": 2.0}), ("A", {})])
    assert list(erg) == ["2026-12-21", "2026-12-22"] and erg["2026-12-22"]["n_gueltig"] == 1


# ── Prüfbericht 12 ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("schluss,preis,soll,cent", [
    # Plan Fassung 4, Ä2: bis zu einem halben Cent neben einem Cent-Schlusskurs nicht entscheidbar
    (12.34, 12.344, "nicht_entscheidbar", True),     # Gegenbeispiel PB12-1: 0,0324 %, gleicher Cent-Wert
    (1.00, 1.004, "nicht_entscheidbar", True),       # 0,4 %, gleicher Cent-Wert
    (12.34, 12.34, "bis_0_01_pct", True), (12.34, 12.3412, "bis_0_01_pct", True),
    (12.34, 12.3413, "nicht_entscheidbar", True),    # knapp über 0,01 %
    (50.00, 50.0049, "bis_0_01_pct", True), (50.00, 50.0051, "bis_0_1_pct", False),   # um 0,005 absolut
    (700.00, 700.06, "bis_0_01_pct", False), (700.00, 700.08, "bis_0_1_pct", False),  # hoher Kurs
])
def test_pb12_1_relative_abweichung_entscheidet(schluss, preis, soll, cent):
    df = _zeile(Close=schluss, Adj_Close=schluss)
    assert ds.schlusskurs_vergleich(df, _m(preis), preis, NACH) == soll
    erg = ds.lauf(["SPY"], lambda x: (df, _m(preis)))
    assert erg["vergleich_mit_schlusskurs"]["yahoo_meta"] == {"2026-12-22": {soll: 1}}
    assert erg["davon_cent_gleich"]["yahoo_meta"] == {"ja": int(cent), "nein": int(not cent)}


def test_pb12_2_rundung_klein_grenzen():
    assert ds.rundung_klein(12.34) and ds.rundung_klein(690.3800048828125) and ds.rundung_klein(12.3404)
    for x in (12.344, 1.004, 12.3406, 0.004, None, np.nan, "12.34", 0):
        assert not ds.rundung_klein(x)


def test_pb12_2_gleiche_summe_und_kleine_rundung_heisst_unter_0_01_prozent():
    """Rechnerischer Nachweis der Schlussregel über Zufallswerte; Gegenprobe: ohne die Rundungsangabe
    gibt es gleiche Cent-Summen mit mehr als 0,01 % Abweichung."""
    import random
    r, geprueft, verletzt_ohne = random.Random(12), 0, 0
    for _ in range(40000):
        c = round(10 ** r.uniform(-0.5, 3.5), 2)
        a, b = (c + r.uniform(-0.0049, 0.0049) * r.random() ** 2 for _ in range(2))
        if ds.summe_cent([("A", a)]) != ds.summe_cent([("A", b)]):
            continue
        klasse = ds.abweichung_klasse(a, b)
        verletzt_ohne += klasse != "bis_0_01_pct"
        if ds.rundung_klein(a) and ds.rundung_klein(b):
            geprueft += 1
            assert klasse == "bis_0_01_pct", (a, b)
    assert geprueft > 10000 and verletzt_ohne > 100


def test_pb12_2_nacht_mit_bruchteilen_ist_nicht_verwertbar():
    erg = ds.lauf(["SPY", "A"], lambda x: (_zeile(Close=np.nan, Adj_Close=np.nan), _m(12.344 if x == "A" else 690.38)))
    p = erg["pruefsummen"]["yahoo_meta"]
    assert p["n_gueltig"] == p["n_nach_schluss"] == p["n_gesamt"] == 2 and p["n_rundung_klein"] == 1


@pytest.mark.parametrize("fh,soll", [(lambda x: {"c": 100.0, "t": NACH}, "keine_zeile"),
                                     (lambda x: None, "keine_antwort")])
def test_pb12_3_yahoo_ausnahme_ueberschreibt_finnhub_nicht(fh, soll):
    def laden(x):
        raise RuntimeError("boom")
    erg = ds.lauf(["SPY"], laden, fh_laden=fh)
    v = erg["vergleich_mit_schlusskurs"]
    assert v == {"yahoo_meta": {"ohne_datum": {"keine_antwort": 1}}, "finnhub": {"ohne_datum": {soll: 1}}}
    beantwortet = int(soll == "keine_zeile")
    assert erg["finnhub_abrufe"]["antwort_mit_preis"] == beantwortet
    assert erg["finnhub_abrufe"]["ohne_antwort"] == 1 - beantwortet
    assert erg["schlusskursreferenz"]["keine_zeile"] == 1


def test_pb12_4_doppelzeile_ist_keine_referenz_in_der_pruefsumme():
    """Alle Schlusskurse gültig, ein Titel mit 'lastTrade': Tag erkennbar unvollständig, Summe weicht ab."""
    preise = {"SPY": 690.38, "A": 12.34}
    nacht = ds.lauf(list(preise), lambda x: (_zeile(Close=np.nan, Adj_Close=np.nan), _m(preise[x])))
    soll = nacht["pruefsummen"]["yahoo_meta"]["preise_cent"]

    def spaeter(doppel):
        def laden(x):
            m = _m(preise[x], lastTrade={"Price": 1.0, "Time": None}) if x == doppel else _m(preise[x])
            return _zeile(Close=preise[x], Adj_Close=preise[x]), m
        return ds.lauf(list(preise), laden)
    ohne, mit = spaeter(None), spaeter("A")
    a, b = ohne["pruefsummen_schlusskurse"], mit["pruefsummen_schlusskurse"]
    assert a["2026-12-22"]["cent"] == soll and a["2026-12-22"]["n_gueltig"] == 2
    assert b["2026-12-22"]["cent"] != soll
    assert (b["2026-12-22"]["n_gueltig"], b["2026-12-22"]["n_doppelzeile"]) == (1, 1)
    assert a["2026-12-21"] == b["2026-12-21"]                    # frühere Tage bleiben Referenz
    assert mit["schlusskursreferenz"]["doppelzeile"] == 1


# ── Auswertungsplan C1c, Fassung 4: dezimale Rundung (Ä1) und "nicht entscheidbar" (Ä2) ───────────────

def test_f4_halbcent_dezimal_und_gegenprobe_binaer():
    """232,515 ist binär knapp kleiner: Die frühere Rundung ergab 232.51, der Schlusskurs lautete 232.52."""
    assert f"{232.515:.2f}" == "232.51"                                   # Gegenprobe: alter Messcode
    assert (ds.auf_cent(232.515), ds.auf_cent(232.515, ds.ROUND_HALF_DOWN)) == ("232.52", "232.51")
    halbe = [k / 1000 for k in range(1005, 10000, 10)]
    assert all(ds.ist_halbcent(x) for x in halbe)
    assert sum(f"{x:.2f}" == ds.auf_cent(x) for x in halbe) == len(halbe) // 2 == 450
    assert not any(ds.ist_halbcent(x) for x in (232.51, 0.6945, 12.3449, None, np.nan, 0, "1.005"))


def test_f4_auf_cent_sonst_wie_bisher_und_ohne_absturz():
    import random
    r = random.Random(4)
    for _ in range(20000):
        x = round(10 ** r.uniform(-2, 4), 4)
        if not ds.ist_halbcent(x):
            assert ds.auf_cent(x) == f"{x:.2f}"
    assert ds.auf_cent(1.7e308).endswith(".00") and ds.auf_cent(5e-324) == "0.00"
    assert not ds.rundung_klein(5e-324)


@pytest.mark.parametrize("schluss,preis,soll", [
    (232.52000427246094, 232.515, "bis_0_01_pct"), (0.6899999976158142, 0.6945, "nicht_entscheidbar"),
    (12.72, 12.715, "nicht_entscheidbar"), (0.70, 0.6945, "ueber_0_1_pct"),          # 0,0055 daneben
    (0.69, 0.6950, "nicht_entscheidbar"), (0.69, 0.6951, "ueber_0_1_pct"),           # Grenze 0,005
    (0.6945, 0.694, "bis_0_1_pct"),                                                 # Schlusskurs nicht auf Cent
])
def test_f4_halber_cent(schluss, preis, soll):
    df = _zeile(Close=schluss, Adj_Close=schluss)
    assert ds.schlusskurs_vergleich(df, _m(preis), preis, NACH) == soll


def test_f4_zwei_cent_summen():
    a = ds.pruefsummen([("SPY", 232.515, NACH, "nach_schluss"), ("A", 1.0, NACH, "nach_schluss")])
    b = ds.pruefsummen([("SPY", 232.51, NACH, "nach_schluss"), ("A", 1.0, NACH, "nach_schluss")])
    assert a["n_halbcent"] == 1 and a["preise_cent"] != a["preise_cent_ab"] == b["preise_cent"]
    assert b["n_halbcent"] == 0 and b["preise_cent"] == b["preise_cent_ab"]


def test_f4_abbruch_nennt_das_schema(monkeypatch, capfd):
    monkeypatch.setenv("D26_SCHATTEN", "true")
    monkeypatch.setattr(ds, "_us_tickers", lambda: 1 / 0)
    assert ds.main() == 0
    erg = json.loads("".join(capfd.readouterr()).strip().split("[D26-SCHATTEN] ", 1)[1])
    assert erg == {"schema": ds.SCHEMA, "status": "abbruch", "fehlerart": "ZeroDivisionError"}
