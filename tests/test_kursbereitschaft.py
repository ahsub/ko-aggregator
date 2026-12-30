"""Kursbereitschaft (#144, Entwurf): ohne Netz, mit nachgebildeter Uhr."""
import ast
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

W = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(W, "tools"))
import kursbereitschaft as kb  # noqa: E402

NAN = float("nan")
META = {"symbol": "x"}          # lesbare Metadaten ohne `lastTrade`
TITEL = ["SPY"] + [f"T{i:02d}" for i in range(40)]


def utc(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def df(tag, close=10.0, adj=10.0):
    return pd.DataFrame({"Close": [9.0, close], "Adj Close": [9.0, adj], "Volume": [1, 1]},
                        index=pd.to_datetime(["2026-01-02", tag]))


class Uhr:
    def __init__(self, s):
        self.t, self.pausen = utc(s), 0

    def __call__(self):
        return self.t

    def schlafen(self, s):
        self.pausen += 1
        self.t += timedelta(seconds=s)


def lade_ab(uhr, voll_ab, r, dauerhaft=(), ):
    def laden(t, a, e):
        if t in dauerhaft or uhr.t < utc(voll_ab):
            return df(r, NAN, NAN), META
        return df(r), META
    return laden


def _aus_aggregator(name):
    quelle = open(os.path.join(W, "market_aggregator.py"), encoding="utf-8").read()
    for k in ast.parse(quelle).body:
        if isinstance(k, ast.Assign) and getattr(k.targets[0], "id", None) == name:
            return ast.literal_eval(k.value.args[0] if isinstance(k.value, ast.Call) else k.value)
    raise AssertionError(name)


def test_kalender_gleich_aggregator_und_waechter():
    assert kb.FEIERTAGE == frozenset(_aus_aggregator("NYSE_HOLIDAYS"))
    assert kb.SCHLUSSGRENZE_UTC == _aus_aggregator("NYSE_SESSION_CUTOFF_UTC")
    js = open(os.path.join(W, "workers", "ko-watchdog", "ko-watchdog.js"), encoding="utf-8").read()
    block = js.split("const US_HOLIDAYS = [")[1].split("]")[0]
    assert kb.FEIERTAGE == frozenset(re.findall(r"\d{4}-\d{2}-\d{2}", block))


@pytest.mark.parametrize("jetzt,r", [
    ("2026-12-30T02:30", "2026-12-29"), ("2026-12-29T22:00", "2026-12-29"),
    ("2026-12-29T21:29", "2026-12-28"), ("2027-01-02T02:00", "2026-12-31"),
    ("2027-01-04T03:00", "2026-12-31"), ("2027-01-05T03:00", "2027-01-04"),
    ("2026-12-26T02:15", "2026-12-24")])
def test_referenztag(jetzt, r):
    assert kb.referenztag(utc(jetzt)) == r


def test_wartet_bis_kurse_da_sind():
    u = Uhr("2026-12-30T02:31")
    s, n = kb.warten(TITEL, lade_ab(u, "2026-12-30T02:43", "2026-12-29"), u, u.schlafen, lambda x: None)
    assert (s, n, u.t) == ("bereit", 2, utc("2026-12-30T02:46"))


def test_sofort_bereit_ohne_pause():
    u = Uhr("2026-12-29T04:09")
    assert kb.warten(TITEL, lade_ab(u, "2026-01-01T00:00", "2026-12-28"), u, u.schlafen, lambda x: None) == ("bereit", 1)
    assert u.pausen == 0


@pytest.mark.parametrize("start", ["2026-12-17T00:10", "2026-12-17T01:17", "2026-12-17T02:06", "2026-12-17T03:30"])
def test_frist_laesst_dem_waechter_keinen_anlass(start):
    """Kurse kommen nicht: Warten endet so früh, dass der Stand vor 04:15 UTC in KV steht (Konzept Entwurf 4, 4)."""
    u = Uhr(start)
    s, _ = kb.warten(TITEL, lade_ab(u, "2026-12-17T18:00", "2026-12-16"), u, u.schlafen, lambda x: None)
    spaetestens = u.t + timedelta(seconds=kb.RUNDENGRENZE_S) + timedelta(minutes=9.6)
    assert s == "frist" and u.t <= utc("2026-12-17T03:45") and spaetestens < utc("2026-12-17T04:00")


def test_hoechstdauer_bei_fruehem_start():
    u = Uhr("2026-12-15T22:05")
    s, _ = kb.warten(TITEL, lade_ab(u, "2026-12-16T18:00", "2026-12-15"), u, u.schlafen, lambda x: None)
    assert s == "frist" and u.t <= utc("2026-12-16T03:25")


@pytest.mark.parametrize("start", ["2026-12-16T03:31", "2026-12-16T04:09", "2026-12-16T09:43", "2026-12-16T12:59", "2026-12-19T14:00"])
def test_spaeter_start_misst_einmal(start):
    """Kein Warten, also Verhalten wie ohne den Job."""
    u = Uhr(start)
    s, n = kb.warten(TITEL, lambda *a: (None, None), u, u.schlafen, lambda x: None)
    assert (s, n, u.pausen) == ("frist", 1, 0)


def test_alte_zeile_ist_nicht_bereit():
    """Vollständige Zeile vom Vortag darf nicht als bereit gelten."""
    assert not kb.messen(TITEL, lambda *a: (df("2026-12-28"), META), "2026-12-29", utc("2026-12-30T02:31"))["bereit"]


@pytest.mark.parametrize("fehlend,bereit", [((), True), (("T00",), True), (("T00", "T01"), True), (("T00", "T01", "T02"), False), (("SPY",), False)])
def test_schwelle(fehlend, bereit):
    m = kb.messen(TITEL, lambda t, a, e: (df("2026-12-29", *((NAN, NAN) if t in fehlend else ())), META), "2026-12-29", utc("2026-12-30T03:00"))
    assert m["bereit"] is bereit


def test_ausnahmen_und_zu_kleine_stichprobe():
    def wirft(*a):
        raise RuntimeError("SPY geheim")
    m = kb.messen(TITEL, wirft, "2026-12-29", utc("2026-12-30T03:00"))
    assert not m["bereit"] and m["ausnahmen"] == 41
    assert not kb.messen(TITEL[:10], lambda *a: (df("2026-12-29"), META), "2026-12-29", utc("2026-12-30T03:00"))["bereit"]


def test_rundengrenze():
    z = iter(range(0, 100000, 100))
    m = kb.messen(TITEL, lambda *a: (df("2026-12-29"), META), "2026-12-29", utc("2026-12-30T03:00"), uhr=lambda: next(z))
    assert not m["bereit"]


def test_protokoll_ohne_titel_und_kurse():
    aus, u = [], Uhr("2026-12-30T03:00")
    kb.warten(TITEL, lambda *a: (df("2026-12-29", 123.45, 123.45), META), u, u.schlafen, aus.append)
    text = "".join(aus)
    assert "SPY" not in text and "T00" not in text and "123.45" not in text


@pytest.mark.parametrize("schalter,erwartet", [("", "aus"), ("true", "fehler")])
def test_main_immer_exit_0(monkeypatch, tmp_path, schalter, erwartet):
    out = tmp_path / "o"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("KURSBEREITSCHAFT", schalter)
    monkeypatch.setattr(kb, "us_universum", lambda: 1 / 0)
    assert kb.main() == 0
    assert out.read_text() == f"status={erwartet}\n"


def test_stichprobe_aus_gesamtem_us_universum():
    u = kb.us_universum()
    s = kb.ds.stichprobe(u, kb.STICHPROBE_N)
    assert len(set(u)) > 500 and len(set(s)) == 40 and "SPY" not in s
    assert not any(t.endswith("-USD") or "." in t for t in s)


def test_adj_close_fehlt_ist_d26():
    """KB01-2: Close vorhanden, Adj Close fehlt. Der Aggregator (auto_adjust=True) sieht dann keinen Schlusskurs."""
    from yfinance import utils
    roh = pd.DataFrame({"Open": [9.0, 10.0], "High": [9.0, 10.0], "Low": [9.0, 10.0], "Close": [9.0, 10.0],
                        "Adj Close": [9.0, NAN], "Volume": [1, 1]}, index=pd.to_datetime(["2026-12-28", "2026-12-29"]))
    assert not kb.vollstaendig(roh, META, "2026-12-29")
    assert pd.isna(utils.auto_adjust(roh.copy())["Close"].iloc[-1])
    roh["Adj Close"] = [9.0, 10.0]
    assert kb.vollstaendig(roh, META, "2026-12-29")
    assert utils.auto_adjust(roh.copy())["Close"].iloc[-1] == 10.0


def test_verdrahtung_im_workflow():
    import yaml
    with open(os.path.join(W, ".github", "workflows", "market-aggregator.yml"), encoding="utf-8") as f:
        j = yaml.safe_load(f)["jobs"]
    k, a = j["kursbereitschaft"], j["aggregate"]
    assert k["needs"] == "session-gate" and k["continue-on-error"] is True and "secrets." not in str(k)
    assert a["needs"] == ["session-gate", "kursbereitschaft"]
    assert a["if"] == "${{ !cancelled() && needs.session-gate.outputs.ok == 'true' }}"
    assert k["timeout-minutes"] * 60 > kb.MAX_WARTEN_S + kb.RUNDENGRENZE_S


LT = {"lastTrade": {"Price": 10.0, "Time": None}}


@pytest.mark.parametrize("doppelt,unvollst,referenz_ok,bereit", [
    ((), 0, True, True), (("SPY",), 0, False, False), (("T00",), 1, True, True),
    (("T00", "T01", "T02"), 3, True, False)])
def test_doppelzeile_zaehlt_nicht_als_schlusskurs(doppelt, unvollst, referenz_ok, bereit):
    """KB03-1: Datum, Close und Adj Close gültig, aber `lastTrade` gesetzt."""
    m = kb.messen(TITEL, lambda t, a, e: (df("2026-12-29"), LT if t in doppelt else {"symbol": "x", "lastTrade": None}),
                  "2026-12-29", utc("2026-12-30T03:00"))
    assert (m["unvollstaendig"], m["referenz_ok"], m["bereit"]) == (unvollst, referenz_ok, bereit)
    assert m["doppelzeilen"] == len(doppelt)


def test_lasttrade_entsteht_bei_zwei_zeilen_am_selben_tag():
    """Gegenprobe an yfinance selbst: Der Abruf behält die Zusatzzeile und meldet die verworfene."""
    from yfinance import utils
    i = pd.to_datetime(["2026-12-28 09:30", "2026-12-29 09:30", "2026-12-29 16:00"]).tz_localize("America/New_York")
    q = pd.DataFrame({"Close": [9.0, NAN, 10.0], "Adj Close": [9.0, NAN, 10.0], "Volume": [1, 1, 1]}, index=i)
    d, verworfen = utils.fix_Yahoo_returning_live_separate(q, "1d", "America/New_York", False)
    assert verworfen is not None and kb.vollstaendig(d, META, "2026-12-29")
    assert not kb.vollstaendig(d, {"lastTrade": {"Price": verworfen["Close"], "Time": verworfen.name}}, "2026-12-29")


def test_protokoll_nennt_beginn_und_ende_der_runde():
    """KB03-3: maßgeblich für die Auswertung ist `utc_ende`."""
    import json
    u, aus = Uhr("2026-12-30T03:00"), []

    def laden(t, a, e):
        u.t += timedelta(seconds=1)
        return df("2026-12-29"), META
    kb.warten(TITEL, laden, u, u.schlafen, aus.append)
    z = json.loads(aus[0].split("] ", 1)[1])
    assert (z["utc"], z["utc_ende"]) == ("2026-12-30T03:00:00Z", "2026-12-30T03:00:41Z")


@pytest.mark.parametrize("meta", [None, {}, [], "x"])
@pytest.mark.parametrize("betroffen,unvollst,referenz_ok,bereit", [
    (("SPY",), 0, False, False), (("T00",), 1, True, True), (("T00", "T01", "T02"), 3, True, False)])
def test_unlesbare_metadaten_zaehlen_nicht_als_schlusskurs(meta, betroffen, unvollst, referenz_ok, bereit):
    """KB04-1: Kurszeile gültig, `lastTrade` aber nicht prüfbar."""
    m = kb.messen(TITEL, lambda t, a, e: (df("2026-12-29"), meta if t in betroffen else META),
                  "2026-12-29", utc("2026-12-30T03:00"))
    assert (m["unvollstaendig"], m["referenz_ok"], m["bereit"]) == (unvollst, referenz_ok, bereit)
    assert m["meta_unlesbar"] == len(betroffen)


class _Kaputt:
    @property
    def _history_metadata(self):
        raise RuntimeError("Feld entfernt")


class _Meta:
    def __init__(self, m):
        self._history_metadata = m


@pytest.mark.parametrize("ph,bereit", [
    (_Meta({"symbol": "x"}), True), (_Meta({"symbol": "x", "lastTrade": {"Price": 1.0}}), False),
    (_Meta(None), False), (_Meta({}), False), (_Kaputt(), False), (None, False)])
@pytest.mark.parametrize("betroffen", ["SPY", "alle_ausser_SPY"])
def test_abrufweg_von_history_bis_bereit(ph, bereit, betroffen):
    """KB04-1: Ticker.history() -> yf_laden() -> Bereitschaft, mit nachgebildetem yfinance."""
    class Yf:
        class Ticker:
            def __init__(self, t):
                self._price_history = ph if (t == "SPY") == (betroffen == "SPY") else _Meta({"symbol": "x"})

            def history(self, **kw):
                return df("2026-12-29")
    m = kb.messen(TITEL, lambda t, a, e: kb.ds.yf_laden(Yf, t, a, e), "2026-12-29", utc("2026-12-30T03:00"))
    assert m["bereit"] is bereit and m["ausnahmen"] == 0
