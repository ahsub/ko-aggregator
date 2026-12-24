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
