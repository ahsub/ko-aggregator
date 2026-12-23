"""D26-Schattenstufe C1 (Entscheidungsvorlage Schritt C, Fassung 4/5; Prüfbericht 04: C1 freigabefähig mit Hinweisen).

REIN BEOBACHTEND. Fassung nach Prüfbericht 05: Logger 'yfinance' abgeschaltet und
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
import io
import json
import logging
import math
import os
import sys
import time
from datetime import datetime as _dt, timedelta as _td

STICHPROBE_N = 20
REFERENZ = "SPY"            # Ausgabe nur als "Referenzsymbol"
GESAMTGRENZE_S = 120.0
ABRUF_TIMEOUT_S = 10
KATEGORIEN = ("sauber", "fall_a", "fall_b", "nicht_auswertbar")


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


def zeitfenster(jetzt=None):
    """Wie fetch_one, Versuch 2y_explicit (market_aggregator.py Z. 7316 f.)."""
    jetzt = jetzt or _dt.now()
    return (jetzt - _td(days=730)).strftime("%Y-%m-%d"), jetzt.strftime("%Y-%m-%d")


def lauf(tickers, laden, uhr=time.monotonic, grenze_s=GESAMTGRENZE_S):
    """Führt die Abrufe aus. `laden(ticker) -> DataFrame` darf werfen.
    Rückgabe: Ergebnis ohne Tickernamen und ohne Kurse."""
    start = uhr()
    zaehl = {k: 0 for k in KATEGORIEN}
    zaehl["davon_ausnahme"] = 0
    zaehl["davon_zeitgrenze"] = 0
    ref = {"kategorie": None, "letztes_datum": None}
    daten = {}
    for t in tickers:
        df = None
        if uhr() - start >= grenze_s:
            kat = "nicht_auswertbar"
            zaehl["davon_zeitgrenze"] += 1
        else:
            try:
                df = laden(t)
                kat = einordnen(df)
            except Exception:
                kat = "nicht_auswertbar"
                zaehl["davon_ausnahme"] += 1
        zaehl[kat] += 1
        d = _letztes_datum(df)
        if d:
            daten[d] = daten.get(d, 0) + 1
        if t == REFERENZ:
            ref = {"kategorie": kat, "letztes_datum": d}
    return {
        "schema": "d26_schatten/1",
        "stichprobe_n": len([t for t in tickers if t != REFERENZ]),
        "gesamt_n": len(tickers),
        "kategorien": zaehl,
        "letztes_datum_verteilung": dict(sorted(daten.items())),
        "referenzsymbol": ref,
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
    """Ruft fn auf und verwirft alles, was dabei auf stdout/stderr geschrieben wird (PB05-1)."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*args, **kwargs)


def yf_laden(yf, t, start_s, end_s):
    return leise(yf.download, t, start=start_s, end=end_s, interval="1d",
                 auto_adjust=False, actions=True, progress=False,
                 threads=False, multi_level_index=False,
                 timeout=ABRUF_TIMEOUT_S)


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
        erg = lauf(tickers, lambda t: yf_laden(yf, t, start_s, end_s))
        erg["status"] = "ok"
        erg["yfinance"] = getattr(yf, "__version__", None)
        erg["fenster"] = {"start": start_s, "end": end_s}
        print("[D26-SCHATTEN] " + json.dumps(erg, ensure_ascii=False, sort_keys=True))
    except Exception as e:  # nie den Job scheitern lassen (PB05-H2: Status maschinenlesbar)
        print("[D26-SCHATTEN] " + json.dumps({"schema": "d26_schatten/1", "status": "abbruch",
                                              "fehlerart": type(e).__name__}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
