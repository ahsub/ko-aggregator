"""Schattenmessung „Kursverlauf“ (uiq-tracker #144, Konzept Entwurf 3, abgenommen von Axel am 01.01.2027).

Frage: Verschwinden Schlusskurse, die in derselben Nacht schon vorhanden waren, und unterscheiden sich
die beiden Aufrufpfade? 15 feste Runden je Messnacht, nur SPY, vier Abrufe je Runde auf zwei Wegen:
  Weg A  yf.download, nur der erste Versuch `2y_explicit` aus market_aggregator.fetch_one, ohne Fallbacks
  Weg B  Ticker.history über d26_schatten.yf_laden

NUR BEOBACHTUNG: kein Secret, kein KV, kein Archiv, keine Verbindung zum Aggregator. Exit-Code immer 0.
Das Protokoll ist öffentlich: keine Kurse, keine Kurs-Prüfsummen, keine Fehlertexte. SPY ist der einzige
genannte Titel (Ausnahme, von Axel am 01.01.2027 nur für diese Messung bestätigt).
"""
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import d26_schatten as ds  # noqa: E402
from kursbereitschaft import FEIERTAGE, meta_lesbar  # noqa: E402

TITEL = "SPY"
RUNDEN = 15
ERSTE_MESSZEIT = (0, 5)            # UTC an M
ABSTAND = timedelta(minutes=15)
VORLAUF = timedelta(hours=2, minutes=10)   # frühester Messbeginn: 21:55 UTC am Vortag von M
RUNDENGRENZE_S = 180.0             # danach beginnt in der Runde kein Abruf mehr
MAX_VERZUG = timedelta(seconds=60)  # eine durch die Vorrunde verspätete Runde wird nicht nachgeholt
MIN_ZEILEN = 20                    # Annahmeschwelle des Aggregators
MIN_RUNDEN_GEZAEHLT = 12
ANLASSNACHT = date(2027, 1, 1)     # Anlass der Messung, zählt laut Konzept nicht (KB08-1)
LETZTE_MESSNACHT = date(2027, 1, 22)
REIHENFOLGEN = ("ABBA", "BAAB")    # Runde 1, 3, … / Runde 2, 4, …
VERSUCH = {"A": "2y_explicit", "B": "history"}
AUSWERTBAR = {"vollstaendig": "V", "unvollstaendig": "U", "zeile_fehlt": "U"}
PFLICHTFELDER = {"A": ("Close",), "B": ("Close", "Adj Close")}


# ── Zeitregeln (hängen nur am Messbeginn t0) ─────────────────────────────────
def messzeiten(m):
    erste = datetime(m.year, m.month, m.day, *ERSTE_MESSZEIT, tzinfo=timezone.utc)
    return [erste + i * ABSTAND for i in range(RUNDEN)]


def messnacht(t0):
    """M: Datum von t0, wenn t0 vor der letzten Messzeit liegt, sonst der Folgetag."""
    heute = t0.date()
    return heute if t0 < messzeiten(heute)[-1] else heute + timedelta(days=1)


def handelstag(d):
    return d.weekday() < 5 and d.isoformat() not in FEIERTAGE


def plan(t0):
    """(status, M, R, [(Rundennummer, Messzeit)])."""
    m = messnacht(t0)
    r = m - timedelta(days=1)
    zeiten = messzeiten(m)
    if m <= ANLASSNACHT:
        return "ausgeschlossen", m, r, []
    if m > LETZTE_MESSNACHT:
        return "beendet", m, r, []
    if not handelstag(r):
        return "kein_handelstag", m, r, []
    if t0 < zeiten[0] - VORLAUF:
        return "zu_frueh", m, r, []
    return "messen", m, r, [(i + 1, z) for i, z in enumerate(zeiten) if z > t0]


def abfragefenster(m):
    return (m - timedelta(days=730)).isoformat(), m.isoformat()


# ── Abruf und Einordnung ─────────────────────────────────────────────────────
def laden_a(yf, titel, start, ende):
    """Wie fetch_one, erster Versuch. Spalten wie dort auf eine Ebene gebracht. Keine Metadaten."""
    df = ds.leise(yf.download, titel, interval="1d", auto_adjust=True, progress=False, threads=False,
                  start=start, end=ende)
    if df is not None and hasattr(df.columns, "levels"):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
    return df, None


def einordnen(weg, df, meta, r):
    """Zustandstabelle aus Prüfauftrag 07; treffen mehrere Zeilen zu, gilt die unterste."""
    if df is None or len(df) == 0:
        return "abruf_fehler"
    felder = ds.feldzustaende(df)
    tag = ds._letztes_datum(df)
    if felder is None or len(df) < MIN_ZEILEN:
        return "nicht_auswertbar"
    try:
        tag = date.fromisoformat(tag)
    except (TypeError, ValueError):
        return "nicht_auswertbar"
    if tag > r:
        return "nicht_auswertbar"
    werte = [felder[f] for f in PFLICHTFELDER[weg]]
    if any(w not in ("gueltig", "fehlt") for w in werte):
        return "nicht_auswertbar"
    if weg == "B" and (not meta_lesbar(meta) or ds.hat_doppelzeile(meta)):
        return "nicht_auswertbar"
    if tag < r:
        return "zeile_fehlt"
    return "unvollstaendig" if "fehlt" in werte else "vollstaendig"


def abruf(weg, lader, r, fenster, jetzt_fn):
    e = {"weg": weg, "versuch": VERSUCH[weg], "utc": iso(jetzt_fn())}
    try:
        df, meta = lader(TITEL, *fenster)
        e["status"] = einordnen(weg, df, meta, r)
        felder = ds.feldzustaende(df)
        e["muster"] = ds.feldmuster(felder) if felder else None
        tag = ds.gueltiges_datum(ds._letztes_datum(df))
        e["letzte_zeile"] = str(tag)[:10] if tag else None
    except Exception as x:
        e.update(status="abruf_fehler", muster=None, letzte_zeile=None, fehlerart=type(x).__name__)
    return e


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def runde_messen(nr, messzeit, lader, r, fenster, jetzt_fn, uhr):
    folge = REIHENFOLGEN[(nr - 1) % 2]
    beginn, t = jetzt_fn(), uhr()
    zu_spaet = beginn - messzeit > MAX_VERZUG
    abrufe = []
    for weg in folge:
        if zu_spaet or uhr() - t > RUNDENGRENZE_S:
            abrufe.append({"weg": weg, "versuch": VERSUCH[weg], "status": "nicht_gestartet"})
        else:
            abrufe.append(abruf(weg, lader[weg], r, fenster, jetzt_fn))
    offen = sum(a["status"] == "nicht_gestartet" for a in abrufe)
    return {"runde": nr, "messzeit": iso(messzeit), "beginn": iso(beginn), "ende": iso(jetzt_fn()),
            "r": r.isoformat(), "titel": TITEL, "quelle": "yahoo_chart", "reihenfolge": folge,
            "begonnen": len(abrufe) - offen, "nicht_begonnen": offen, "abrufe": abrufe}


# ── Auswertung (Konzept Entwurf 3, vorab festgelegt) ─────────────────────────
def _je_weg(runde, weg):
    """'V' / 'U', wenn beide Abrufe des Wegs so lauten; 'W' bei einem V und einem U; sonst None."""
    w = [AUSWERTBAR.get(a["status"]) for a in runde["abrufe"] if a["weg"] == weg]
    if len(w) != 2 or None in w:
        return None
    return w[0] if w[0] == w[1] else "W"


def auswerten(runden):
    """Merkmale V, W, C einer Nacht aus den Runden EINES Laufs; sie können zusammen auftreten."""
    runden = sorted(runden, key=lambda x: x["runde"])
    v = w = False
    for weg in "AB":
        folge = [_je_weg(x, weg) for x in runden]
        w = w or "W" in folge
        v = v or ("V" in folge and "U" in folge[folge.index("V"):])
    richtungen = {(_je_weg(x, "A") + _je_weg(x, "B"), x["reihenfolge"]) for x in runden
                  if {_je_weg(x, "A"), _je_weg(x, "B")} == {"V", "U"}}
    c = ({d for d, _ in richtungen} in ({"VU"}, {"UV"})
         and {o for _, o in richtungen} == set(REIHENFOLGEN))
    voll = sum(all(a["status"] in AUSWERTBAR for a in x["abrufe"]) for x in runden)
    return {"V": v, "W": w, "C": c, "runden_auswertbar": voll, "gezaehlt": voll >= MIN_RUNDEN_GEZAEHLT}


# ── Ablauf ───────────────────────────────────────────────────────────────────
def schreiben(daten):
    print("[KURSVERLAUF] " + json.dumps(daten, ensure_ascii=False, sort_keys=True), flush=True)


def ablauf(lader, jetzt_fn, schlafen, uhr=time.monotonic, ausgabe=schreiben):
    t0 = jetzt_fn()                       # Messbeginn: einmal gelesen, maßgeblich für alle Regeln
    status, m, r, runden = plan(t0)
    kopf = {"t0": iso(t0), "m": m.isoformat(), "r": r.isoformat()}
    ausgabe({"ereignis": "start", "status": status, "runden_erreichbar": len(runden), **kopf})
    if status != "messen":
        return status, []
    fenster, ergebnis = abfragefenster(m), []
    try:
        for nr, messzeit in runden:
            while (rest := (messzeit - jetzt_fn()).total_seconds()) > 0:
                schlafen(rest)
            e = runde_messen(nr, messzeit, lader, r, fenster, jetzt_fn, uhr)
            ergebnis.append(e)
            ausgabe({"ereignis": "runde", "m": kopf["m"], **e})
        status = "fertig"
    except Exception as x:
        status = "abbruch"
        ausgabe({"ereignis": "abbruch", "fehlerart": type(x).__name__, **kopf})
    gemessen = {e["runde"] for e in ergebnis}
    ausgabe({"ereignis": "ende", "status": status, **kopf,
             "runden_ohne_messung": [n for n in range(1, RUNDEN + 1) if n not in gemessen],
             **auswerten(ergebnis)})
    return status, ergebnis


def main():
    try:
        import yfinance as yf
        ds.stumm_schalten()
        ablauf({"A": lambda t, a, e: laden_a(yf, t, a, e), "B": lambda t, a, e: ds.yf_laden(yf, t, a, e)},
               lambda: datetime.now(timezone.utc), time.sleep)
    except Exception as x:
        schreiben({"ereignis": "abbruch", "fehlerart": type(x).__name__})
    return 0


if __name__ == "__main__":
    sys.exit(main())
