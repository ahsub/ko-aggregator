"""D26-Schattenstufe C1 (Entscheidungsvorlage Schritt C, Fassung 4/5; Prüfbericht 04: C1 freigabefähig mit Hinweisen).

REIN BEOBACHTEND. Erweiterung C1b (Entscheidung Axel 24.12.2026, 07:03): je Titel zusätzlich
  - Volumen der letzten Zeile > 0 (ja/nein),
  - letzter Marktpreis aus den Metadaten derselben Yahoo-Antwort (`regularMarketPrice`) vorhanden,
  - Zeitpunkt dieses Preises (`regularMarketTime`) relativ zum Handelsschluss des Tages R der
    letzten Zeile: nach_schluss / vor_schluss / anderer_tag / unbekannt.
  Abruf über yf.Ticker(...).history (dieselbe Funktion, die yf.download intern aufruft; Metadaten
  aus derselben Antwort, keine zusätzliche Anfrage). Ausgabe weiterhin nur Zählwerte.
  Feld "lauf" kennzeichnet den Messzeitpunkt (Umgebungsvariable D26_SCHATTEN_LAUF).
Erweiterung Finnhub (Entscheidung Axel 24.12.2026, 07:12): Ist FINNHUB_KEY gesetzt, wird je Titel
  einmal https://finnhub.io/api/v1/quote abgefragt (kostenloser Zugang: c, h, l, o, pc, t). Gezählt
  wird je Yahoo-Kategorie: Preis c vorhanden, Zeitklasse von t wie oben, und die Abweichung zwischen
  Finnhub c und dem Yahoo-Metadatenpreis (<=0,01 % / <=0,1 % / >0,1 % / unvergleichbar).
  Der Schlüssel wird nur im Header X-Finnhub-Token übertragen, nie in der URL (PB08-2); während
  jeder Anfrage ist das gesamte Python-Logging abgeschaltet und stdout/stderr werden verworfen.
  Er steht im Workflow nur dem Schritt zur Verfügung, der dieses Skript startet (PB08-1).
Erweiterung C1c (Auftrag Axel 25.12.2026, 05:15; reiner Mess- und Validierungsschritt, keine Freigabe
  von C2): ohne zusätzliche Yahoo- oder Finnhub-Anfrage, nur aus den bereits geladenen Antworten
  - "kursfelder"/"feldmuster": Open, High, Low, Close, Adj Close, Volume der letzten Zeile je Feld,
    unabhängig voneinander bewertet;
  - "vergleich_mit_schlusskurs": Yahoo-Metadatenpreis und Finnhub-Preis je gegen den Schlusskurs der
    Kurszeile, getrennt nach Handelsdatum der Zeile. Verglichen wird nur, wenn der Preis nach
    Handelsschluss DESSELBEN Handelstags liegt; sonst steht der Grund da, warum nicht verglichen wurde;
  - "pruefsummen": SHA-256 über alle Preise (und Zeiten) der Stichprobe, damit ein späterer Lauf
    zeigen kann, ob die Werte unverändert sind, ohne Kurse zu veröffentlichen;
  - "pruefsummen_schlusskurse": dieselbe Prüfsumme (auf Cent) über die Schlusskurse der letzten drei
    Handelstage. Gleicht sie der nachts ausgegebenen Summe "preise_cent" einer Quelle, stimmen alle
    Nachtpreise auf Cent gerundet mit den später gelieferten Schlusskursen überein, auch wenn der
    spätere Lauf erst nach dem nächsten Handelsbeginn startet. Eine Aussage zur Toleranz 0,01 % folgt
    daraus nur, wenn "n_rundung_klein" auf beiden Seiten alle Titel umfasst (PB12-2). Ungleichheit
    sagt nicht, wie viele Titel abweichen. Ein Tag mit Doppelzeile zählt nicht als gültig (PB12-4);
  - "zeiten": Abrufbeginn und -ende, früheste und späteste Preiszeit je Quelle.
Erweiterung Fassung 4 des Auswertungsplans (Auftrag Axel 02.01.2027; reiner Messschritt, keine Freigabe
  von C2), Schema d26_schatten/3; ausgewertet wird mit tools/d26_auswertung.py:
  - Cent-Rundung dezimal statt binär; je Quelle zwei Summen "preise_cent" (halbe Cent aufgerundet) und
    "preise_cent_ab" (abgerundet), dazu "n_halbcent";
  - Vergleichszustand "nicht_entscheidbar": mehr als 0,01 %, aber höchstens ein halber Cent neben einem
    auf Cent lautenden Schlusskurs. Ob Rundung oder anderer Preis, ist daran nicht erkennbar.
  Grenzen aus yfinance 1.5.2: fehlendes Volumen wird zu 0 (scrapers/history.py, fillna(0)), daher
  "null_oder_fehlt"; liefert Yahoo zwei Zeilen für denselben Tag, behält yfinance nur die letzte
  (utils.fix_Yahoo_returning_live_separate, Kennzeichen "lastTrade" in den Metadaten). Diese kann vom
  laufenden Preis stammen und wird deshalb nicht verglichen ("doppelzeile").
Fassung nach Prüfbericht 05: Logger 'yfinance' abgeschaltet und
Bibliotheksausgaben verworfen (PB05-1); nur echte Zahlen gelten als Kurs, nur None/NaN/pandas.NA
als fehlend (PB05-2); Feld 'status' ok/abbruch (PB05-H2).
 Läuft als eigener Job `d26-schatten` NACH dem Job `aggregate`
(needs: aggregate) und ändert nichts: kein Snapshot, kein KV, kein Archiv, keine Secrets.

Ruft für das Referenzsymbol und eine feste Stichprobe von 20 US-Tickern je EINMAL
unbereinigte Tagesdaten ab (auto_adjust=False, actions=True), mit denselben Zeitparametern
wie der erste Produktionsversuch in fetch_one (2y_explicit, market_aggregator.py Z. 7316 f.),
und ordnet die LETZTE Zeile je Ticker ein:

  sauber            Adj Close und Close vorhanden, endlich, > 0
  fall_a            Adj Close fehlt, Close vorhanden, endlich, > 0
  fall_b            Adj Close und Close fehlen
  nicht_auswertbar  alles andere (Ausnahme, leere Tabelle, fehlende Spalten, Zeitgrenze)

Ausgabe NUR als Zählwerte im Jobprotokoll: keine Tickernamen, keine Kurse; für das
Referenzsymbol nur die Kategorie und das Datum der letzten Zeile.

Grenzen: Je Abruf timeout=10 s; innere Gesamtgrenze 120 s (danach werden keine weiteren
Abrufe gestartet, Zählung als "davon_zeitgrenze"). Die HARTE Obergrenze ist der Job-Timeout
(timeout-minutes: 5) im Workflow. Exit-Code ist immer 0.

Die Diagnose des Produktionslaufs (meta.data_integrity, v5.48.0) liest dieses Skript NICHT;
der Abgleich erfolgt in der Auswertung. Fehlt sie, gilt der Produktionsbefund als "unbekannt",
nicht als null (Prüfbericht 04, PB04-H1).
"""
import contextlib
import hashlib
import io
import json
import logging
import math
import os
import sys
import time
from datetime import datetime as _dt, timedelta as _td, timezone as _tz
from decimal import Context as _Ctx, Decimal as _D, ROUND_HALF_DOWN, ROUND_HALF_UP

try:
    from zoneinfo import ZoneInfo as _ZI
    _NY = _ZI("America/New_York")
except Exception:  # pragma: no cover
    _NY = None

SCHEMA = "d26_schatten/3"
STICHPROBE_N = 20
REFERENZ = "SPY"            # Ausgabe nur als "Referenzsymbol"
GESAMTGRENZE_S = 120.0
ABRUF_TIMEOUT_S = 10
KATEGORIEN = ("sauber", "fall_a", "fall_b", "nicht_auswertbar")
ZEITKLASSEN = ("nach_schluss", "vor_schluss", "anderer_tag", "unbekannt")
# NYSE-Handelsschluss 13:00 ET an verkürzten Tagen, sonst 16:00 ET (PB07-1).
# Quellen: nyse.com, Holidays & Trading Hours (2026: 27.11., 24.12.); ICE/NYSE-Mitteilung
# „NYSE Group Announces 2027, 2028 and 2029 Holiday and Early Closings Calendar“ vom 22.12.2026
# (2027: 26.11.; 2028: 03.07., 24.11.; 2029: 03.07., 23.11., 24.12.).
# Pflege: bei jeder neuen NYSE-Kalendermitteilung (üblich im Dezember) ergänzen und
# KALENDER_GUELTIG_BIS anheben (H07-2). Ausserhalb des Gueltigkeitsbereichs: Zeitklasse "unbekannt".
NYSE_FRUEHSCHLUSS = frozenset([
    "2026-11-27", "2026-12-24",
    "2027-11-26",
    "2028-07-03", "2028-11-24",
    "2029-07-03", "2029-11-23", "2029-12-24",
])
KALENDER_GUELTIG_AB = "2026-01-01"
KALENDER_GUELTIG_BIS = "2029-12-31"


def stichprobe(us_tickers, n=STICHPROBE_N):
    """Deterministisch: jeder k-te Ticker der sortierten, eindeutigen Liste (ohne Referenzsymbol)."""
    liste = sorted({t for t in us_tickers if isinstance(t, str) and t and t != REFERENZ})
    if len(liste) <= n:
        return liste
    k = len(liste) // n
    return liste[::k][:n]


def _ist_zahl(x):
    """Echter numerischer Typ (int/float, auch numpy), kein bool, keine Zeichenkette (PB05-2)."""
    try:
        import numpy as np
        zahl = (int, float, np.integer, np.floating)
        bools = (bool, np.bool_)
    except Exception:  # pragma: no cover
        zahl, bools = (int, float), (bool,)
    return isinstance(x, zahl) and not isinstance(x, bools)


def _gueltig(x):
    """Echte Zahl, endlich, > 0."""
    return _ist_zahl(x) and math.isfinite(float(x)) and float(x) > 0


def _fehlt(x):
    """Ausschliesslich None, NaN (float/numpy) oder pandas.NA (PB05-2)."""
    if x is None:
        return True
    try:
        import pandas as pd
        if x is pd.NA:
            return True
    except Exception:  # pragma: no cover
        pass
    return _ist_zahl(x) and isinstance(float(x), float) and math.isnan(float(x))


def einordnen(df):
    """Ordnet die letzte Zeile einer Einzelticker-Tabelle (flache Spalten) ein."""
    try:
        if df is None or len(df) == 0:
            return "nicht_auswertbar"
        cols = list(df.columns)
        if any(isinstance(c, tuple) for c in cols):
            return "nicht_auswertbar"
        if "Close" not in cols or "Adj Close" not in cols:
            return "nicht_auswertbar"
        letzte = df.iloc[-1]
        c, a = letzte["Close"], letzte["Adj Close"]
        if _gueltig(c) and _gueltig(a):
            return "sauber"
        if _gueltig(c) and _fehlt(a):
            return "fall_a"
        if _fehlt(c) and _fehlt(a):
            return "fall_b"
        return "nicht_auswertbar"
    except Exception:
        return "nicht_auswertbar"


def _letztes_datum(df):
    try:
        if df is None or len(df) == 0:
            return None
        return str(df.index[-1])[:10]
    except Exception:
        return None


def volumen_positiv(df):
    """True/False für Volumen der letzten Zeile > 0; None, wenn nicht auswertbar."""
    try:
        if df is None or len(df) == 0 or "Volume" not in df.columns:
            return None
        v = df.iloc[-1]["Volume"]
        if not _ist_zahl(v) or not math.isfinite(float(v)):
            return None
        return float(v) > 0
    except Exception:
        return None


def _als_utc(t):
    """regularMarketTime: Epoch-Sekunden (int/float) oder datetime -> aware datetime UTC; sonst None."""
    try:
        if isinstance(t, _dt):
            return t if t.tzinfo else None
        if _ist_zahl(t) and math.isfinite(float(t)) and float(t) > 0:
            return _dt.fromtimestamp(float(t), tz=_tz.utc)
    except Exception:
        pass
    return None


def gueltiges_datum(r):
    """'JJJJ-MM-TT' als echtes Kalenderdatum -> derselbe String; sonst None (PB07-2)."""
    import re
    from datetime import date
    if not isinstance(r, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r):
        return None
    try:
        date.fromisoformat(r)
    except ValueError:
        return None
    return r


def meta_einordnen(meta, r_datum):
    """Metadaten der Antwort -> (preis_vorhanden: bool, zeitklasse: str).
    Zeitklasse "unbekannt", wenn Zeit oder Datum R nicht auswertbar sind oder R ausserhalb des
    gepflegten NYSE-Kalenders liegt (PB07-1, PB07-2)."""
    if not isinstance(meta, dict):
        return False, "unbekannt"
    preis = _gueltig(meta.get("regularMarketPrice"))
    t = _als_utc(meta.get("regularMarketTime"))
    r_datum = gueltiges_datum(r_datum)
    if t is None or r_datum is None or _NY is None:
        return preis, "unbekannt"
    if not (KALENDER_GUELTIG_AB <= r_datum <= KALENDER_GUELTIG_BIS):
        return preis, "unbekannt"
    try:
        ny = t.astimezone(_NY)
        if ny.strftime("%Y-%m-%d") != r_datum:
            return preis, "anderer_tag"
        schluss = 13 if r_datum in NYSE_FRUEHSCHLUSS else 16
        return preis, ("nach_schluss" if (ny.hour, ny.minute) >= (schluss, 0) else "vor_schluss")
    except Exception:
        return preis, "unbekannt"


FINNHUB_URL = "https://finnhub.io/api/v1/quote"
ABWEICHUNG = ("bis_0_01_pct", "bis_0_1_pct", "ueber_0_1_pct", "unvergleichbar")


def abweichung_klasse(a, b):
    if not (_gueltig(a) and _gueltig(b)):
        return "unvergleichbar"
    d = abs(float(a) - float(b)) / float(b) * 100.0
    if d <= 0.01:
        return "bis_0_01_pct"
    if d <= 0.1:
        return "bis_0_1_pct"
    return "ueber_0_1_pct"


def finnhub_einordnen(q, r_datum, yahoo_meta_preis):
    """Finnhub-Quote -> (preis_vorhanden, zeitklasse, abweichungsklasse)."""
    if not isinstance(q, dict):
        return False, "unbekannt", "unvergleichbar"
    c = q.get("c")
    preis, zk = meta_einordnen({"regularMarketPrice": c, "regularMarketTime": q.get("t")}, r_datum)
    return preis, zk, abweichung_klasse(c, yahoo_meta_preis)


PREISFELDER = ("Open", "High", "Low", "Close", "Adj Close")
FELDZUSTAND = ("gueltig", "fehlt", "ungueltig", "spalte_fehlt")
VOLUMENZUSTAND = ("positiv", "null_oder_fehlt", "ungueltig", "spalte_fehlt")
# Vergleich mit dem Schlusskurs: genau ein Ergebnis je Titel und Quelle.
VERGLICHEN = ("bis_0_01_pct", "nicht_entscheidbar", "bis_0_1_pct", "ueber_0_1_pct")
NICHT_VERGLICHEN = ("nicht_gestartet", "keine_antwort", "keine_zeile", "zeile_ohne_schluss",
                    "schluss_ungueltig", "doppelzeile", "kein_preis", "zeit_unbekannt",
                    "anderer_tag", "vor_schluss")


def _zeile_nutzbar(df):
    """Tabelle mit mindestens einer Zeile und flachen Spalten."""
    try:
        return df is not None and len(df) > 0 and not any(isinstance(c, tuple) for c in df.columns)
    except Exception:
        return False


def feldzustaende(df):
    """Je Feld der letzten Zeile ein Zustand, unabhängig von den anderen Feldern.
    None, wenn keine auswertbare Zeile vorliegt."""
    if not _zeile_nutzbar(df):
        return None
    try:
        letzte = df.iloc[-1]
        erg = {}
        for f in PREISFELDER:
            if f not in df.columns:
                erg[f] = "spalte_fehlt"
            else:
                x = letzte[f]
                erg[f] = "gueltig" if _gueltig(x) else ("fehlt" if _fehlt(x) else "ungueltig")
        if "Volume" not in df.columns:
            erg["Volume"] = "spalte_fehlt"
        else:
            v = letzte["Volume"]
            if _gueltig(v):
                erg["Volume"] = "positiv"
            elif _fehlt(v) or (_ist_zahl(v) and float(v) == 0):
                erg["Volume"] = "null_oder_fehlt"
            else:
                erg["Volume"] = "ungueltig"
        return erg
    except Exception:
        return None


def feldmuster(z):
    """Kompakte Kombination, Reihenfolge O H L C A V: Buchstabe = gültig bzw. positiv,
    '-' = fehlt (Volumen: 0 oder fehlt), '!' = ungültig, '?' = Spalte fehlt."""
    zeichen = {"fehlt": "-", "null_oder_fehlt": "-", "ungueltig": "!", "spalte_fehlt": "?"}
    return "".join(zeichen.get(z[f], b) for f, b in zip(PREISFELDER + ("Volume",), "OHLCAV"))


def ohlc_stimmig(df, z):
    """'ja'/'nein', ob Low <= Open, Close <= High gilt; 'nicht_pruefbar', wenn ein Feld nicht gültig ist."""
    if z is None or any(z[f] != "gueltig" for f in ("Open", "High", "Low", "Close")):
        return "nicht_pruefbar"
    o, h, l, c = (float(df.iloc[-1][f]) for f in ("Open", "High", "Low", "Close"))
    tol = 1e-6 * h                          # Yahoo liefert float32-gerundete Kurse
    return "ja" if (l - tol <= min(o, c) and max(o, c) <= h + tol) else "nein"


def referenz_zustand(df, meta_yahoo):
    """Ob die letzte Kurszeile als Schlusskursreferenz taugt, unabhängig von jeder Vergleichsquelle."""
    z = feldzustaende(df)
    d = gueltiges_datum(_letztes_datum(df))
    if z is None or d is None:
        return "keine_zeile"
    if z["Close"] == "fehlt":
        return "zeile_ohne_schluss"
    if z["Close"] != "gueltig":
        return "schluss_ungueltig"
    return "doppelzeile" if hat_doppelzeile(meta_yahoo) else "nutzbar"


def schlusskurs_vergleich(df, meta_yahoo, preis, zeit):
    """Vergleicht einen Preis mit dem Schlusskurs der letzten Zeile. Genau ein Zustand aus
    VERGLICHEN + NICHT_VERGLICHEN. Reihenfolge: erst die Referenz, dann Preis und Zeitbezug."""
    rz = referenz_zustand(df, meta_yahoo)
    if rz != "nutzbar":
        return rz
    d = gueltiges_datum(_letztes_datum(df))
    da, zk = meta_einordnen({"regularMarketPrice": preis, "regularMarketTime": zeit}, d)
    if not da:
        return "kein_preis"
    if zk != "nach_schluss":
        return "zeit_unbekannt" if zk == "unbekannt" else zk
    # PB12-1: allein die relative Abweichung belegt Genauigkeit; Centgleichheit wird nur zusätzlich gezählt.
    schluss = df.iloc[-1]["Close"]
    klasse = abweichung_klasse(preis, schluss)
    if klasse != "bis_0_01_pct" and halber_cent(preis, schluss):
        return "nicht_entscheidbar"
    return klasse


# Genügt für jede endliche Gleitkommazahl (höchstens 309 Stellen vor dem Komma), sonst bräche quantize ab.
_DEZ = _Ctx(prec=400)
_CENT, _HALB = _D("0.01"), _D("0.005")


def _dez(x):
    """Kürzeste Dezimaldarstellung, z. B. 232.515 statt des binären Werts 232.51499…"""
    return _D(repr(float(x)))


def _cent(x, regel=ROUND_HALF_UP):
    return _dez(x).quantize(_CENT, rounding=regel, context=_DEZ)


def auf_cent(x, regel=ROUND_HALF_UP):
    return str(_cent(x, regel)) if _gueltig(x) else None


def ist_halbcent(x):
    return _gueltig(x) and auf_cent(x, ROUND_HALF_UP) != auf_cent(x, ROUND_HALF_DOWN)


def halber_cent(preis, schluss):
    """Schlusskurs lautet auf Cent und der Preis liegt höchstens 0,005 daneben."""
    return rundung_klein(schluss) and _gueltig(preis) and abs(_dez(preis) - _cent(schluss)) <= _HALB


def cent_gleich(preis, schluss):
    """Gleich, wenn eine der beiden Rundungsrichtungen für halbe Cent passt."""
    c = auf_cent(schluss)
    return c is not None and c in (auf_cent(preis, ROUND_HALF_UP), auf_cent(preis, ROUND_HALF_DOWN))


def _summe(liste):
    return hashlib.sha256(json.dumps(liste, separators=(",", ":")).encode("utf-8")).hexdigest()


def summe_cent(paare, regel=ROUND_HALF_UP):
    """SHA-256 über [(Titel, Preis auf Cent oder None)] der gesamten Stichprobe. Eine Funktion für
    Preise und Schlusskurse, damit beide Summen vergleichbar sind."""
    return _summe([[s, auf_cent(p, regel)] for s, p in paare])


# PB12-2: Eine gleiche Cent-Prüfsumme sagt für sich nur "auf Cent gleich". Liegt jeder der beiden Werte
# höchstens 0,004 % neben seinem gerundeten Cent-Wert, folgt aus gleichem Cent-Wert eine Abweichung
# unter 0,01 % (0,004 % + 0,004 %, zuzüglich vernachlässigbarer Bezugsgröße).
RUNDUNG_KLEIN = 0.00004


def rundung_klein(x):
    if not _gueltig(x):
        return False
    c = _cent(x)
    return c > 0 and abs(_dez(x) - c) <= _D(repr(RUNDUNG_KLEIN)) * c


DOPPELZEILE = "doppelzeile"          # Platzhalter statt Kurs; _gueltig() ist dafür False


def hat_doppelzeile(meta):
    return isinstance(meta, dict) and meta.get("lastTrade") is not None


def schlusskurse_letzte_tage(df, meta=None, n=3):
    """{Datum: Close} der letzten n Zeilen; {} ohne auswertbare Tabelle. PB12-4: Bei einer Doppelzeile
    ist die letzte Zeile keine belastbare Referenz; ihr Tag steht dann mit DOPPELZEILE statt Kurs da."""
    if not _zeile_nutzbar(df) or "Close" not in df.columns:
        return {}
    try:
        k = {str(i)[:10]: c for i, c in df["Close"].iloc[-n:].items() if gueltiges_datum(str(i)[:10])}
        letzter = gueltiges_datum(_letztes_datum(df))
        if hat_doppelzeile(meta) and letzter in k:
            k[letzter] = DOPPELZEILE
        return k
    except Exception:
        return {}


def pruefsummen_schlusskurse(je_titel, n=3):
    """je_titel: Liste (Titel, {Datum: Close}) in derselben Reihenfolge wie bei pruefsummen()."""
    tage = sorted({d for _, k in je_titel for d in k})[-n:]
    return {d: {"n_gesamt": len(je_titel),
                "n_gueltig": sum(1 for _, k in je_titel if _gueltig(k.get(d))),
                "n_doppelzeile": sum(1 for _, k in je_titel if k.get(d) is DOPPELZEILE),
                "n_rundung_klein": sum(1 for _, k in je_titel if rundung_klein(k.get(d))),
                "cent": summe_cent([(s, k.get(d)) for s, k in je_titel])} for d in tage}


def pruefsummen(werte):
    """werte: Liste (Titel, Preis, Zeit, Zeitklasse zum Datum der Kurszeile) in fester Reihenfolge. SHA-256 über die GESAMTE Stichprobe,
    bewusst nicht je Titel: Eine Summe über einen einzelnen Kurs ließe sich durch Ausprobieren
    auflösen. Verwertbar nur, wenn n_gueltig, n_nach_schluss und n_rundung_klein gleich n_gesamt sind."""
    def zahl(x):
        return repr(float(x)) if _gueltig(x) else None

    def sek(t):
        u = _als_utc(t)
        return int(u.timestamp()) if u else None
    return {"n_gesamt": len(werte),
            "n_gueltig": sum(1 for _, p, t, _z in werte if _gueltig(p) and _als_utc(t) is not None),
            "n_nach_schluss": sum(1 for _, p, _t, zk in werte if _gueltig(p) and zk == "nach_schluss"),
            "n_rundung_klein": sum(1 for _, p, _t, _z in werte if rundung_klein(p)),
            "preise": _summe([[s, zahl(p)] for s, p, _t, _z in werte]),
            "n_halbcent": sum(1 for _, p, _t, _z in werte if ist_halbcent(p)),
            "preise_cent": summe_cent([(s, p) for s, p, _t, _z in werte]),
            "preise_cent_ab": summe_cent([(s, p) for s, p, _t, _z in werte], ROUND_HALF_DOWN),
            "preise_und_zeiten": _summe([[s, zahl(p), sek(t)] for s, p, t, _z in werte])}


def zeitspanne(zeiten):
    """Früheste und späteste gültige Preiszeit (UTC) über die Stichprobe, ohne Titelbezug."""
    u = sorted(x for x in (_als_utc(t) for t in zeiten) if x is not None)
    f = lambda x: x.astimezone(_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"n": len(u), "von": f(u[0]) if u else None, "bis": f(u[-1]) if u else None}


def finnhub_laden(sym, key, timeout=ABRUF_TIMEOUT_S):
    """Eine Anfrage /quote. Rückgabe dict oder None. Keine Ausgabe, keine Fehlertexte; Schlüssel nur im Header X-Finnhub-Token, nie in der URL."""
    def _eins():
        import requests
        r = requests.get(FINNHUB_URL, params={"symbol": sym},
                         headers={"X-Finnhub-Token": key}, timeout=timeout)
        if r.status_code != 200:
            return None
        j = r.json()
        return j if isinstance(j, dict) else None
    try:
        return leise(_eins)
    except Exception:
        return None


def zeitfenster(jetzt=None):
    """Wie fetch_one, Versuch 2y_explicit (market_aggregator.py Z. 7316 f.)."""
    jetzt = jetzt or _dt.now()
    return (jetzt - _td(days=730)).strftime("%Y-%m-%d"), jetzt.strftime("%Y-%m-%d")


def lauf(tickers, laden, uhr=time.monotonic, grenze_s=GESAMTGRENZE_S, fh_laden=None):
    """Führt die Abrufe aus. `laden(ticker) -> DataFrame` darf werfen.
    Rückgabe: Ergebnis ohne Tickernamen und ohne Kurse."""
    start = uhr()
    zaehl = {k: 0 for k in KATEGORIEN}
    zaehl["davon_ausnahme"] = 0
    zaehl["davon_zeitgrenze"] = 0
    ref = {"kategorie": None, "letztes_datum": None}
    daten = {}
    vol = {"ja": 0, "nein": 0, "unbekannt": 0}
    meta_z = {k: {"preis_ja": 0, "preis_nein": 0, **{z: 0 for z in ZEITKLASSEN}} for k in KATEGORIEN}
    fh_z = {k: {"preis_ja": 0, "preis_nein": 0, **{z: 0 for z in ZEITKLASSEN},
                **{a: 0 for a in ABWEICHUNG}} for k in KATEGORIEN}
    fh_zaehl = {"angefragt": 0, "nicht_gestartet_zeitgrenze": 0, "ohne_antwort": 0,
                "antwort_ohne_preis": 0, "antwort_mit_preis": 0}
    felder = {f: {z: 0 for z in FELDZUSTAND} for f in PREISFELDER}
    felder["Volume"] = {z: 0 for z in VOLUMENZUSTAND}
    muster, ohlc = {}, {"ja": 0, "nein": 0, "nicht_pruefbar": 0}
    ohne_zeile = {"nicht_gestartet": 0, "keine_antwort": 0, "keine_zeile": 0}
    vergleich = {"yahoo_meta": {}, "finnhub": {}}
    cent = {q: {"ja": 0, "nein": 0} for q in vergleich}      # nur verglichene Titel, Zusatzangabe
    referenz = {"nutzbar": 0, "zeile_ohne_schluss": 0, "schluss_ungueltig": 0, "doppelzeile": 0,
                "keine_zeile": 0}
    werte = {"yahoo_meta": [], "finnhub": []}
    schlusskurse = []

    def zaehle_vergleich(quelle, datum, zustand, preis, df):
        je_tag = vergleich[quelle].setdefault(datum or "ohne_datum", {})
        je_tag[zustand] = je_tag.get(zustand, 0) + 1
        if zustand in VERGLICHEN:
            gleich = cent_gleich(preis, df.iloc[-1]["Close"])
            cent[quelle]["ja" if gleich else "nein"] += 1

    for t in tickers:
        df, meta = None, None
        beobachtet, ausnahme = True, False
        if uhr() - start >= grenze_s:
            kat = "nicht_auswertbar"
            zaehl["davon_zeitgrenze"] += 1
            beobachtet = False
        else:
            try:
                r = laden(t)
                df, meta = r if isinstance(r, tuple) else (r, None)
                kat = einordnen(df)
            except Exception:
                kat = "nicht_auswertbar"
                zaehl["davon_ausnahme"] += 1
                ausnahme = True
        zaehl[kat] += 1
        d = _letztes_datum(df)
        if d:
            daten[d] = daten.get(d, 0) + 1
        vp = volumen_positiv(df)
        preis, zk = meta_einordnen(meta, d)
        # PB10-1 (Klassenkorrektur): Nicht gestartete Abrufe gehen in keine Ergebniszähler ein;
        # sie stehen nur in kategorien.davon_zeitgrenze bzw. finnhub_abrufe.nicht_gestartet_zeitgrenze.
        if beobachtet:
            vol["unbekannt" if vp is None else ("ja" if vp else "nein")] += 1
            meta_z[kat]["preis_ja" if preis else "preis_nein"] += 1
            meta_z[kat][zk] += 1
        # C1c: Kursfelder und Vergleich; je Titel genau ein Zustand
        z = feldzustaende(df)
        dg = gueltiges_datum(d)
        ohne = "nicht_gestartet" if not beobachtet else ("keine_antwort" if ausnahme else None)
        if z is None:
            ohne_zeile[ohne or "keine_zeile"] += 1
        else:
            for f, zustand in z.items():
                felder[f][zustand] += 1
            m = feldmuster(z)
            muster[m] = muster.get(m, 0) + 1
            ohlc[ohlc_stimmig(df, z)] += 1
        mp = meta.get("regularMarketPrice") if isinstance(meta, dict) else None
        mt = meta.get("regularMarketTime") if isinstance(meta, dict) else None
        # PB12-3: drei getrennte Angaben - Yahoo-Abruf (ohne), Finnhub-Abruf (fh_zaehl) und ob es eine
        # nutzbare Schlusskursreferenz gibt. Fehlt nur die Referenz, heißt das "keine_zeile".
        rz = referenz_zustand(df, meta)
        referenz[rz] += 1
        vy = ohne or schlusskurs_vergleich(df, meta, mp, mt)
        zaehle_vergleich("yahoo_meta", dg, vy, mp, df)
        werte["yahoo_meta"].append((t, mp, mt, zk))
        schlusskurse.append((t, schlusskurse_letzte_tage(df, meta)))
        vf = None
        fh_ref = None
        if fh_laden is not None:
            q = None
            fh_gestartet = uhr() - start < grenze_s
            if fh_gestartet:
                fh_zaehl["angefragt"] += 1
                try:
                    q = fh_laden(t)
                except Exception:
                    q = None
                if q is None:
                    fh_zaehl["ohne_antwort"] += 1
            else:
                fh_zaehl["nicht_gestartet_zeitgrenze"] += 1
            fp, fz, fa = finnhub_einordnen(q, d, mp)
            fc = q.get("c") if isinstance(q, dict) else None
            ft = q.get("t") if isinstance(q, dict) else None
            vf = ("nicht_gestartet" if not fh_gestartet else
                  "keine_antwort" if q is None else schlusskurs_vergleich(df, meta, fc, ft))
            zaehle_vergleich("finnhub", dg, vf, fc, df)
            werte["finnhub"].append((t, fc, ft, fz))
            if q is not None:
                fh_zaehl["antwort_mit_preis" if fp else "antwort_ohne_preis"] += 1
            if fh_gestartet:                       # PB10-1: nur tatsächlich gestellte Anfragen
                fh_z[kat]["preis_ja" if fp else "preis_nein"] += 1
                fh_z[kat][fz] += 1
                fh_z[kat][fa] += 1
                fh_ref = {"preis": fp, "zeit": fz, "abweichung_zu_yahoo_meta": fa}
            else:
                fh_ref = {"nicht_gestartet_zeitgrenze": True}
        if t == REFERENZ:
            ref = {"kategorie": kat, "letztes_datum": d, "volumen_positiv": vp,
                   "meta_preis": preis, "meta_zeit": zk, "finnhub": fh_ref,
                   "feldmuster": feldmuster(z) if z else None,
                   "vergleich_yahoo_meta": vy, "vergleich_finnhub": vf}
    quellen = ("yahoo_meta", "finnhub") if fh_laden is not None else ("yahoo_meta",)
    return {
        "schema": SCHEMA,
        "stichprobe_n": len([t for t in tickers if t != REFERENZ]),
        "gesamt_n": len(tickers),
        "kategorien": zaehl,
        "letztes_datum_verteilung": dict(sorted(daten.items())),
        "referenzsymbol": ref,
        "volumen_letzte_zeile_positiv": vol,
        "metadaten_je_kategorie": meta_z,
        "finnhub_je_kategorie": fh_z if fh_laden is not None else None,
        "finnhub_abrufe": fh_zaehl if fh_laden is not None else None,
        "kursfelder": felder,
        "feldmuster": dict(sorted(muster.items())),
        "ohlc_stimmig": ohlc,
        "ohne_kurszeile": ohne_zeile,
        "vergleich_mit_schlusskurs": {q: {k: dict(sorted(v.items()))
                                          for k, v in sorted(vergleich[q].items())} for q in quellen},
        "schlusskursreferenz": referenz,
        "davon_cent_gleich": {q: cent[q] for q in quellen},
        "pruefsummen": {q: pruefsummen(werte[q]) for q in quellen},
        "pruefsummen_schlusskurse": pruefsummen_schlusskurse(schlusskurse),
        "preiszeiten_utc": {q: zeitspanne([w[2] for w in werte[q]]) for q in quellen},
        "dauer_s": round(uhr() - start, 1),
        "hinweis": "Aussage gilt fuer die Stichprobe, nicht fuer das Gesamtuniversum; "
                   "Produktionsbefund (meta.data_integrity) wird hier nicht gelesen.",
    }


def stumm_schalten():
    """PB05-1: Der Logger 'yfinance' schreibt bei Abruffehlern Symbole. Im oeffentlichen
    Jobprotokoll darf nichts davon erscheinen: Logger abschalten, nicht weiterreichen."""
    lg = logging.getLogger("yfinance")
    lg.disabled = True
    lg.propagate = False
    lg.setLevel(logging.CRITICAL + 10)
    for h in list(lg.handlers):
        lg.removeHandler(h)


def leise(fn, *args, **kwargs):
    """Ruft fn auf, verwirft alles auf stdout/stderr (PB05-1) und schaltet währenddessen das
    gesamte Python-Logging ab, auch bereits konfigurierte Handler und DEBUG (PB08-2)."""
    vorher = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return fn(*args, **kwargs)
    finally:
        logging.disable(vorher)


def yf_laden(yf, t, start_s, end_s):
    """Ein Abruf: yf.Ticker(t).history (die Funktion, die yf.download je Titel aufruft) mit den
    Parametern von C1; Metadaten aus derselben Antwort (privates Feld, yfinance 1.5.2:
    scrapers/history.py Z. 247). Rückgabe (df, meta)."""
    def _eins():
        tkr = yf.Ticker(t)
        df = tkr.history(start=start_s, end=end_s, interval="1d", auto_adjust=False,
                         actions=True, timeout=ABRUF_TIMEOUT_S)
        meta = None
        try:
            ph = getattr(tkr, "_price_history", None)
            meta = dict(getattr(ph, "_history_metadata", None) or {}) or None
        except Exception:
            meta = None
        return df, meta
    return leise(_eins)


def _us_tickers():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import ticker_master as tm
    return list(tm.derive_list("SP500_TICKERS")) + list(tm.derive_list("NASDAQ100_EXTRA"))


def main():
    if os.environ.get("D26_SCHATTEN", "").strip().lower() != "true":
        print("[D26-SCHATTEN] Schalter aus - nichts zu tun.")
        return 0
    try:
        import yfinance as yf
        stumm_schalten()
        start_s, end_s = zeitfenster()
        tickers = [REFERENZ] + stichprobe(_us_tickers())
        key = os.environ.get("FINNHUB_KEY", "").strip()
        fh = (lambda t: finnhub_laden(t, key)) if key else None
        beginn = _dt.now(_tz.utc)
        erg = lauf(tickers, lambda t: yf_laden(yf, t, start_s, end_s), fh_laden=fh)
        # H08-2: der Status sagt nur, ob ein Schlüssel gesetzt ist; Erfolg zeigt "finnhub_abrufe".
        erg["finnhub_status"] = "schluessel_gesetzt" if key else "kein_schluessel"
        erg["status"] = "ok"
        erg["lauf"] = os.environ.get("D26_SCHATTEN_LAUF", "nacht")
        erg["gemessen_utc"] = _dt.now(_tz.utc).strftime("%Y-%m-%dT%H:%MZ")
        erg["abruf_utc"] = {"beginn": beginn.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "ende": _dt.now(_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        erg["yfinance"] = getattr(yf, "__version__", None)
        erg["fenster"] = {"start": start_s, "end": end_s}
        print("[D26-SCHATTEN] " + json.dumps(erg, ensure_ascii=False, sort_keys=True))
    except Exception as e:  # nie den Job scheitern lassen (PB05-H2: Status maschinenlesbar)
        print("[D26-SCHATTEN] " + json.dumps({"schema": SCHEMA, "status": "abbruch",
                                              "fehlerart": type(e).__name__}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
