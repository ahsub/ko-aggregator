"""Kursverlauf-Schattenmessung (#144). Sollverhalten: Konzept Entwurf 3 (uiq-tracker, Commit b340087,
abgenommen von Axel am 01.01.2027) und Zustandstabelle in Prüfauftrag 07. Ohne Netz, nachgebildete Uhr."""
import ast
import itertools
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

W = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(W, "tools"))
import d26_schatten as ds  # noqa: E402
import kursverlauf_schatten as kv  # noqa: E402

NAN = float("nan")
M, R = date(2027, 1, 5), date(2027, 1, 4)
META = {"symbol": "x"}


def utc(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def tabelle(tag=R, n=25, **felder):
    """n Zeilen, letzte am `tag`; felder überschreiben die letzte Zeile, None entfernt die Spalte."""
    df = pd.DataFrame({f: [10.0] * n for f in ds.PREISFELDER} | {"Volume": [5] * n},
                      index=pd.date_range(end=pd.Timestamp(tag), periods=n)).astype(object)
    for f, x in felder.items():
        f = f.replace("_", " ")
        if x is None:
            df = df.drop(columns=f)
        else:
            df.iloc[-1, df.columns.get_loc(f)] = x
    return df


class Uhr:
    def __init__(self, s):
        self.t = utc(s)

    def __call__(self):
        return self.t

    def schlafen(self, s):
        self.t += timedelta(seconds=s)

    def sekunden(self):
        return self.t.timestamp()


def lauf(start, lader=None, uhr=None):
    u, aus = uhr or Uhr(start), []
    lader = lader or {"A": lambda *a: (tabelle(Adj_Close=None), None), "B": lambda *a: (tabelle(), META)}
    status, runden = kv.ablauf(lader, u, u.schlafen, u.sekunden, aus.append)
    return status, runden, aus


# ── Zeitregeln (Konzept „Messnacht“, „Start“; Abnahmebedingung KB07-1) ──────
@pytest.mark.parametrize("t0,status,m,erste,anzahl", [
    ("2027-01-04T16:40:00", "zu_frueh", M, None, 0),
    ("2027-01-04T18:07:00", "zu_frueh", M, None, 0),
    ("2027-01-04T21:54:59", "zu_frueh", M, None, 0),
    ("2027-01-04T21:55:00", "messen", M, "00:05", 15),
    ("2027-01-04T22:07:00", "messen", M, "00:05", 15),
    ("2027-01-05T00:07:00", "messen", M, "00:20", 14),
    ("2027-01-05T00:49:59", "messen", M, "00:50", 12),
    ("2027-01-05T00:50:00", "messen", M, "01:05", 11),
    ("2027-01-05T02:07:00", "messen", M, "02:20", 6),
    ("2027-01-05T03:34:59", "messen", M, "03:35", 1),
    ("2027-01-05T03:35:00", "zu_frueh", date(2027, 1, 6), None, 0),
    ("2027-01-05T03:40:00", "zu_frueh", date(2027, 1, 6), None, 0)])
def test_messbeginn(t0, status, m, erste, anzahl):
    s, mm, r, runden = kv.plan(utc(t0))
    assert (s, mm, r, len(runden)) == (status, m, m - timedelta(days=1), anzahl)
    if erste:
        assert runden[0][1].strftime("%H:%M") == erste and runden[-1] == (15, utc("2027-01-05T03:35:00"))


@pytest.mark.parametrize("t0,status", [
    ("2026-12-31T21:54:00", "ausgeschlossen"),      # Nacht zum 01.01. ist Anlass, zählt nicht (KB08-1)
    ("2026-12-31T22:07:00", "ausgeschlossen"),
    ("2027-01-01T03:34:59", "ausgeschlossen"),
    ("2027-01-01T03:35:00", "kein_handelstag"),
    ("2027-01-02T23:00:00", "kein_handelstag"),     # Samstag -> R Samstag
    ("2027-01-01T22:30:00", "kein_handelstag"),     # Neujahr
    ("2027-01-18T22:30:00", "kein_handelstag"),     # Martin Luther King Day
    ("2027-01-09T01:00:00", "messen"),              # Nacht nach Freitag
    ("2027-01-21T22:00:00", "messen"),              # letzte Messnacht 22.01.
    ("2027-01-25T22:30:00", "beendet")])
def test_kalender_und_ende(t0, status):
    assert kv.plan(utc(t0))[0] == status


def test_reihenfolge_haengt_an_der_messzeit_nicht_am_start():
    frueh, spaet = lauf("2027-01-04T22:00:00")[1], lauf("2027-01-05T00:07:00")[1]
    assert [x["reihenfolge"] for x in frueh[:3]] == ["ABBA", "BAAB", "ABBA"]
    assert [(x["runde"], x["reihenfolge"]) for x in spaet] == [(x["runde"], x["reihenfolge"]) for x in frueh[1:]]


def test_abfragefenster_fest_und_vor_der_zwischenspeichergrenze():
    fenster = set()

    def b(t, a, e):
        fenster.add((t, a, e))
        return tabelle(), META
    lauf("2027-01-04T21:55:00", {"A": b, "B": b})
    assert fenster == {("SPY", "2025-01-05", "2027-01-05")}
    grenze = pd.Timestamp("2027-01-05", tz="America/New_York") + pd.Timedelta(minutes=30)
    assert pd.Timestamp(kv.messzeiten(M)[-1]) + pd.Timedelta(seconds=kv.RUNDENGRENZE_S) < grenze


# ── Zustandstabelle (Prüfauftrag 07) ─────────────────────────────────────────
ALT = R - timedelta(days=1)
NEU = R + timedelta(days=1)


@pytest.mark.parametrize("weg,df,meta,soll", [
    ("A", tabelle(Adj_Close=None), None, "vollstaendig"),
    ("B", tabelle(), META, "vollstaendig"),
    ("A", tabelle(Adj_Close=None, Close=NAN), None, "unvollstaendig"),
    ("B", tabelle(Close=NAN, Adj_Close=NAN), META, "unvollstaendig"),
    ("B", tabelle(Adj_Close=NAN), META, "unvollstaendig"),
    ("A", tabelle(ALT, Adj_Close=None), None, "zeile_fehlt"),
    ("B", tabelle(ALT), META, "zeile_fehlt"),
    ("B", tabelle(ALT, Close=NAN), META, "zeile_fehlt"),
    ("B", tabelle(NEU), META, "nicht_auswertbar"),
    ("B", tabelle(Close=0.0), META, "nicht_auswertbar"),
    ("B", tabelle(Close=float("inf")), META, "nicht_auswertbar"),
    ("B", tabelle(Close="10"), META, "nicht_auswertbar"),
    ("B", tabelle(Adj_Close=None), META, "nicht_auswertbar"),
    ("A", tabelle(Close=None), None, "nicht_auswertbar"),
    ("A", tabelle(n=19, Adj_Close=None), None, "nicht_auswertbar"),
    ("A", tabelle(n=20, Adj_Close=None), None, "vollstaendig"),
    ("B", tabelle(), None, "nicht_auswertbar"),
    ("B", tabelle(), {}, "nicht_auswertbar"),
    ("B", tabelle(), {"lastTrade": {"Price": 1}}, "nicht_auswertbar"),
    ("B", tabelle(ALT), None, "nicht_auswertbar"),
    ("A", None, None, "abruf_fehler"),
    ("B", pd.DataFrame(), META, "abruf_fehler")])
def test_zustandstabelle(weg, df, meta, soll):
    assert kv.einordnen(weg, df, meta, R) == soll


def test_ausnahme_und_rundengrenze():
    u = Uhr("2027-01-05T03:34:00")

    def langsam(*a):
        u.t += timedelta(seconds=100)
        raise TimeoutError("geheim SPY 123.45")
    _, runden, aus = lauf(None, {"A": langsam, "B": langsam}, u)
    assert [a["status"] for a in runden[0]["abrufe"]] == ["abruf_fehler"] * 2 + ["nicht_gestartet"] * 2
    assert (runden[0]["begonnen"], runden[0]["nicht_begonnen"]) == (2, 2)
    assert runden[0]["abrufe"][0]["fehlerart"] == "TimeoutError"
    assert "geheim" not in json.dumps(aus) and "123.45" not in json.dumps(aus)


@pytest.mark.parametrize("dauer,begonnen", [(179, 2), (180, 2), (181, 1)])
def test_grenze_180_sekunden(dauer, begonnen):
    """Genau 180 s seit Rundenbeginn: nächster Abruf beginnt noch; darüber nicht mehr. Nur der erste dauert."""
    u, n = Uhr("2027-01-05T03:34:00"), []

    def erster_langsam(*a):
        n.append(1)
        u.t += timedelta(seconds=dauer if len(n) == 1 else 10)
        return tabelle(), META
    runde = lauf(None, {"A": erster_langsam, "B": erster_langsam}, u)[1][0]
    assert runde["begonnen"] == begonnen


@pytest.mark.parametrize("verzug,begonnen", [(59, 4), (60, 4), (61, 0)])
def test_grenze_60_sekunden_verzug(verzug, begonnen):
    mz, u = kv.messzeiten(M)[3], Uhr("2027-01-05T00:50:00")
    u.t = mz + timedelta(seconds=verzug)
    lader = {w: lambda *a: (tabelle(), META) for w in "AB"}
    assert kv.runde_messen(4, mz, lader, R, kv.abfragefenster(M), u, u.sekunden)["begonnen"] == begonnen


def test_verspaetete_runde_wird_nicht_nachgeholt():
    u, n = Uhr("2027-01-05T03:19:00"), []

    def haengt(*a):
        n.append(1)
        u.t += timedelta(minutes=17)
        return tabelle(), META
    _, runden, aus = lauf(None, {"A": haengt, "B": haengt}, u)
    assert len(n) == 1 and [x["nicht_begonnen"] for x in runden] == [3, 4]
    assert aus[-1]["runden_auswertbar"] == 0


# ── Ablauf und Protokoll ─────────────────────────────────────────────────────
def test_misst_weiter_nach_vollstaendig_und_schreibt_jede_runde():
    status, runden, aus = lauf("2027-01-04T22:07:00")
    assert status == "fertig" and [x["ereignis"] for x in aus] == ["start"] + ["runde"] * 15 + ["ende"]
    assert all(x["begonnen"] == 4 for x in runden)
    assert {k: aus[-1][k] for k in ("V", "W", "C", "runden_auswertbar", "gezaehlt")} == {
        "V": False, "W": False, "C": False, "runden_auswertbar": 15, "gezaehlt": True}


@pytest.mark.parametrize("t0,status", [("2026-12-31T22:07:00", "ausgeschlossen"), ("2027-01-04T18:07:00", "zu_frueh"),
                                       ("2027-01-02T23:00:00", "kein_handelstag"),
                                       ("2027-01-25T22:30:00", "beendet")])
def test_ohne_messung_kein_abruf(t0, status):
    def verboten(*a):
        raise AssertionError("Abruf trotz " + status)
    s, runden, aus = lauf(t0, {"A": verboten, "B": verboten})
    assert (s, runden, len(aus)) == (status, [], 1)


def test_nacht_zaehlt_erst_ab_zwoelf_runden():
    assert lauf("2027-01-05T00:49:00")[2][-1]["gezaehlt"] is True
    ende = lauf("2027-01-05T00:50:00")[2][-1]
    assert (ende["runden_auswertbar"], ende["gezaehlt"], ende["runden_ohne_messung"]) == (11, False, [1, 2, 3, 4])


def test_abbruch_wird_protokolliert():
    u, aus = Uhr("2027-01-05T03:19:00"), []
    lader = {w: lambda *a: (tabelle(), META) for w in "AB"}

    def schlafen(s):
        if u.t >= utc("2027-01-05T03:20:00"):
            raise OSError("geheim")
        u.schlafen(s)
    status, runden = kv.ablauf(lader, u, schlafen, u.sekunden, aus.append)
    assert status == "abbruch" and len(runden) == 1
    assert aus[-2]["fehlerart"] == "OSError" and aus[-1]["status"] == "abbruch" and "geheim" not in json.dumps(aus)


# ── Auswertungsregeln ────────────────────────────────────────────────────────
S = {"F": "vollstaendig", "I": "unvollstaendig", "Z": "zeile_fehlt", "X": "abruf_fehler",
     "N": "nicht_auswertbar", "G": "nicht_gestartet"}


def nacht(*folgen, start=1):
    """Je Runde vier Buchstaben in zeitlicher Folge."""
    return [{"runde": n, "reihenfolge": o, "abrufe": [{"weg": w, "status": S[x]} for w, x in zip(o, f)]}
            for n, f in enumerate(folgen, start) for o in [kv.REIHENFOLGEN[(n - 1) % 2]]]


def merkmale(*folgen):
    e = kv.auswerten(nacht(*folgen))
    return "".join(k for k in "VWC" if e[k])


@pytest.mark.parametrize("folgen,soll", [
    (("FFFF", "FFFF"), ""), (("IIII", "FFFF"), ""),
    (("FFFF", "IIII", "FFFF"), "V"),                 # Nacht zum 01.01.2027
    (("FFFF", "ZZZZ"), "V"),
    (("FFFF", "XXXX", "NNNN", "IIII"), "V"),         # Unklares dazwischen hebt V nicht auf
    (("FFFF", "XXXX"), ""), (("FFFF", "GGGG"), ""), (("FXFX", "IIII"), ""),
    (("FXXF", "FIIF"), "V"),                         # Weg A: erst beide vollständig, dann beide nicht
    (("FIFI",), "W"), (("FFFI",), "W"),
    (("FIIF",), ""),                                 # eine Runde genügt für C nicht
    (("FIIF", "IFFI"), "C"),                         # stabil: A vollständig, B nicht, beide Reihenfolgen
    (("IFFI", "FIIF"), "C"),                         # stabil, Gegenrichtung
    (("FIIF", "FFFF", "FIIF"), "V"),                 # nur eine Reihenfolge: kein C
    (("FIIF", "IFFI", "IFFI", "FIIF"), "V"),         # Richtung wechselt: kein C
    (("FIIF", "IFFI", "IIII"), "VC")])
def test_merkmale(folgen, soll):
    assert merkmale(*folgen) == soll


def test_alle_wechsel_in_der_runde_ergeben_kein_c():
    """KB06-2: Ein von den Wegen unabhängiger Ablauf, der sich in jeder Runde gleich wiederholt, löst nie C aus."""
    for f in map("".join, itertools.product("FI", repeat=4)):
        assert "C" not in merkmale(*[f] * 15), f


def test_unklare_abrufe_zaehlen_nicht():
    e = kv.auswerten(nacht(*["FFFF"] * 11 + ["FFFX"]))
    assert (e["runden_auswertbar"], e["gezaehlt"]) == (11, False)
    assert kv.auswerten(nacht(*["FFFF"] * 11 + ["ZZZZ"]))["gezaehlt"] is True


# ── Wege: Gleichheit mit dem Aggregator, echte yfinance-Strecke ──────────────
def test_weg_a_hat_die_parameter_des_ersten_versuchs():
    """fetch_one im Aggregator: gleiche yf.download-Argumente, `2y_explicit` zuerst, Schwelle 20 Zeilen."""
    baum = ast.parse(open(os.path.join(W, "market_aggregator.py"), encoding="utf-8").read())
    fetch = next(k for k in ast.walk(baum) if isinstance(k, ast.FunctionDef) and k.name == "fetch_one")
    ruf = next(k for k in ast.walk(fetch) if isinstance(k, ast.Call) and getattr(k.func, "attr", "") == "download")
    soll = {k.arg: k.value.value for k in ruf.keywords if k.arg}
    versuche = next(k for k in ast.walk(fetch) if isinstance(k, ast.For)).iter.elts
    assert versuche[0].elts[0].value == kv.VERSUCH["A"]
    assert [k.value for k in versuche[0].elts[1].keys] == ["start", "end"]
    assert any(isinstance(k, ast.Compare) and isinstance(k.ops[0], ast.GtE) and
               getattr(k.comparators[0], "value", None) == kv.MIN_ZEILEN for k in ast.walk(fetch))

    class YF:
        @staticmethod
        def download(titel, **k):
            YF.ist = k
            return tabelle()
    kv.laden_a(YF, "SPY", "2025-01-05", "2027-01-05")
    assert YF.ist == {**soll, "start": "2025-01-05", "end": "2027-01-05"}


def _chart(close, adj, doppelt=False):
    tage = pd.bdate_range(end="2027-01-04", periods=25, tz="America/New_York") + pd.Timedelta(hours=9, minutes=30)
    ts = [int(t.timestamp()) for t in tage]
    c, a = [10.0] * 24 + [close], [10.0] * 24 + [adj]
    if doppelt:
        ts.append(ts[-1] + 23400), c.append(11.0), a.append(11.0)
    n = len(ts)
    return {"chart": {"error": None, "result": [{
        "meta": {"instrumentType": "EQUITY", "exchangeTimezoneName": "America/New_York", "currency": "USD",
                 "validRanges": ["1d"], "regularMarketPrice": 77.0, "symbol": "SPY"},
        "timestamp": ts, "indicators": {"quote": [{"open": [10.0] * n, "high": [12.0] * n, "low": [9.0] * n,
                                                   "close": c, "volume": [5] * n}],
                                        "adjclose": [{"adjclose": a}]}}]}}


def _netz(monkeypatch, antwort):
    import yfinance.base as yfb
    from yfinance.data import YfData

    class Antwort:
        text = ""

        def json(self):
            return antwort
    monkeypatch.setattr(yfb.TickerBase, "_get_ticker_tz", lambda self, timeout: "America/New_York")
    for f in ("get", "cache_get"):
        monkeypatch.setattr(YfData, f, lambda self, url=None, params=None, timeout=None, **k: Antwort())


@pytest.mark.parametrize("close,adj,doppelt,a,b", [
    (10.0, 10.0, False, "vollstaendig", "vollstaendig"),
    (None, None, False, "unvollstaendig", "unvollstaendig"),       # Fall B, wie in den D26-Nächten
    (10.0, None, False, "unvollstaendig", "unvollstaendig"),
    (10.0, 10.0, True, "vollstaendig", "nicht_auswertbar")])       # lastTrade nur auf Weg B erkennbar
def test_echte_yfinance_strecke_gleiche_antwort(monkeypatch, close, adj, doppelt, a, b):
    """Erwartung aus dem Codepfad: Gleiche Yahoo-Antwort ergibt auf beiden Wegen denselben Status."""
    import yfinance as yf
    _netz(monkeypatch, _chart(close, adj, doppelt))
    fenster = kv.abfragefenster(M)
    assert kv.einordnen("A", *kv.laden_a(yf, "SPY", *fenster), R) == a
    assert kv.einordnen("B", *ds.yf_laden(yf, "SPY", *fenster), R) == b


def test_bibliotheksausgaben_weg_a_unterdrueckt(monkeypatch, capfd, caplog):
    """§4 Nr. 4a Eintrag 5: yf.download meldet Fehler mit Symbol; im Protokoll darf nichts davon stehen."""
    import yfinance as yf
    import yfinance.base as yfb
    monkeypatch.setattr(yfb.TickerBase, "_get_ticker_tz", lambda self, timeout: None)
    sym, lg = "ZZQXTESTSYM", logging.getLogger("yfinance")
    alt = (lg.disabled, lg.propagate, lg.level, list(lg.handlers))
    try:
        lg.disabled, lg.propagate = False, True
        lg.setLevel(logging.NOTSET)
        with caplog.at_level(logging.ERROR):
            yf.download(sym, start="2025-01-05", end="2027-01-05", progress=False, threads=False)
        assert sym in caplog.text + "".join(capfd.readouterr())       # Kontrolle ohne Schutz
        caplog.clear()
        with caplog.at_level(logging.DEBUG):                          # leise() allein genügt ...
            kv.laden_a(yf, sym, "2025-01-05", "2027-01-05")
        assert sym not in caplog.text + "".join(capfd.readouterr())
        ds.stumm_schalten()                                           # ... und wie in main()
        with caplog.at_level(logging.DEBUG):
            df, _ = kv.laden_a(yf, sym, "2025-01-05", "2027-01-05")
        assert sym not in caplog.text + "".join(capfd.readouterr())
        assert kv.einordnen("A", df, None, R) == "abruf_fehler"
    finally:
        lg.disabled, lg.propagate = alt[0], alt[1]
        lg.setLevel(alt[2])
        lg.handlers[:] = alt[3]


def test_protokoll_ohne_kurse_und_mit_festen_feldern(capsys):
    u = Uhr("2027-01-05T03:34:00")
    teuer = {"A": lambda *a: (tabelle(Adj_Close=None, Close=987.65), None),
             "B": lambda *a: (tabelle(Close=987.65, Adj_Close=987.65), {"regularMarketPrice": 987.65})}
    kv.ablauf(teuer, u, u.schlafen, u.sekunden)
    aus = capsys.readouterr().out
    assert "987" not in aus and aus.count("[KURSVERLAUF] ") == 3
    runde = json.loads(aus.splitlines()[1].split("[KURSVERLAUF] ")[1])
    assert set(runde) == {"ereignis", "m", "r", "runde", "messzeit", "beginn", "ende", "titel", "quelle",
                          "reihenfolge", "begonnen", "nicht_begonnen", "abrufe"}
    assert all(set(a) == {"weg", "versuch", "utc", "status", "muster", "letzte_zeile"} for a in runde["abrufe"])


def test_main_faengt_alles(monkeypatch, capsys):
    monkeypatch.setattr(kv, "ablauf", lambda *a: 1 / 0)
    assert kv.main() == 0
    assert json.loads(capsys.readouterr().out.split("[KURSVERLAUF] ")[1]) == {
        "ereignis": "abbruch", "fehlerart": "ZeroDivisionError"}


def test_workflow_ohne_secrets_und_schreibrechte():
    import yaml
    text = open(os.path.join(W, ".github", "workflows", "kursverlauf-schatten.yml"), encoding="utf-8").read()
    w = yaml.safe_load(text)
    assert "secrets." not in text and w["permissions"] == {"contents": "read"}
    assert w[True]["schedule"] == [{"cron": "7 14-23 * * 1-5"}]
    assert w["concurrency"]["cancel-in-progress"] is False
    job = w["jobs"]["kursverlauf"]
    dauer = (kv.messzeiten(M)[-1] - (kv.messzeiten(M)[0] - kv.VORLAUF)).total_seconds() / 60
    assert dauer + kv.RUNDENGRENZE_S / 60 < job["timeout-minutes"] < 360
    agg = open(os.path.join(W, ".github", "workflows", "market-aggregator.yml"), encoding="utf-8").read()
    assert '"yfinance==1.5.2"' in text and '"yfinance==1.5.2"' in agg
