"""Kursbereitschaft (uiq-tracker #144): wartet, bis Yahoo die Schlusskurse des Referenz-Handelstags R
geliefert hat. Vorgeschalteter Job in market-aggregator.yml, Schalter: Repository-Variable
KURSBEREITSCHAFT.

Prüft in Abständen das Referenzsymbol und eine feste Stichprobe von 40 US-Titeln mit demselben
Zeitfenster wie der Aggregator. BEREIT, wenn die letzte Zeile des Referenzsymbols zu R gehört und
vollständig ist und höchstens zwei Titel der Stichprobe diese Bedingung verfehlen. Verlangt werden `Close` und `Adj Close`:
Der Aggregator ruft mit auto_adjust=True ab; fehlt `Adj Close`, wird die Zeile dort leer (D26).

Ergebnis (GITHUB_OUTPUT `status`): bereit | frist | fehler | aus. Der Exit-Code ist immer 0: Bei
`frist` und `fehler` läuft der Aggregator wie ohne diese Prüfung. Schreibt nichts in KV, Archiv oder
Repository, braucht kein Secret. Protokoll: nur Zählwerte, keine Titelnamen, keine Kurse.
"""
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import d26_schatten as ds  # noqa: E402

STICHPROBE_N = 40
ERLAUBT_UNVOLLSTAENDIG = 2           # Archivprobe 06.10.-06.11.2026: sauber hoechstens 2, D26 mindestens 5
ABSTAND_S = 15 * 60
MAX_WARTEN_S = 5 * 3600 + 20 * 60     # unter dem Job-Timeout (350 min) und dem GitHub-Limit (6 h)
RUNDENGRENZE_S = 180.0
# Danach wird nicht mehr gewartet. ko-watchdog prüft um 04:15 UTC, ob ein frischer Stand vorliegt;
# Auslösen bis KV-Schreiben dauerte höchstens 9,6 min (92 Läufe, 06.10.-30.12.2026).
FRIST_UTC = (3, 45)
SCHLUSSGRENZE_UTC = "21:30"           # wie market_aggregator.NYSE_SESSION_CUTOFF_UTC
# Kopie von market_aggregator.NYSE_HOLIDAYS; Gleichheit prüft tests/test_kursbereitschaft.py.
FEIERTAGE = frozenset([
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
    "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19",
    "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25",
])


def us_universum():
    """US-Titel aus dem gesamten statischen Universum des Aggregators, nicht nur Standardwerte:
    ohne Krypto, Auslandsboersen, Indizes und Futures."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import ticker_master as tm
    return [t for t in tm.static_universe_candidates()
            if not t.endswith("-USD") and not any(z in t for z in ".=^")]


def referenztag(jetzt):
    """Letzter NYSE-Handelstag, dessen Sitzung beendet ist (wie _reference_trading_day)."""
    d = jetzt.date()
    if jetzt.strftime("%H:%M") < SCHLUSSGRENZE_UTC:
        d -= timedelta(days=1)
    for _ in range(14):
        if d.weekday() < 5 and d.isoformat() not in FEIERTAGE:
            break
        d -= timedelta(days=1)
    return d.isoformat()


def frist(start, r):
    """Frühere der beiden Grenzen: FRIST_UTC am Kalendertag nach R, oder Start + MAX_WARTEN_S.
    Liegt der Start schon dahinter, wird genau einmal gemessen."""
    tag = date.fromisoformat(r) + timedelta(days=1)
    fest = datetime(tag.year, tag.month, tag.day, *FRIST_UTC, tzinfo=timezone.utc)
    return min(fest, start + timedelta(seconds=MAX_WARTEN_S))


def meta_lesbar(meta):
    """yf_laden liefert None, wenn die Metadaten fehlen, leer sind oder der Zugriff scheitert."""
    return isinstance(meta, dict) and bool(meta)


def vollstaendig(df, meta, r):
    """Doppelzeile (yfinance-Kennzeichen `lastTrade`): Die letzte Zeile kann vom laufenden Preis stammen
    und zählt nicht als Schlusskurs, wie in d26_schatten.schlusskurs_status (KB03-1). Ohne lesbare
    Metadaten ist das nicht prüfbar; der Titel gilt dann als unvollständig (KB04-1)."""
    return (ds.einordnen(df) == "sauber" and ds._letztes_datum(df) == r
            and meta_lesbar(meta) and not ds.hat_doppelzeile(meta))


def messen(titel, laden, r, jetzt, uhr=time.monotonic):
    """Eine Runde. Ausnahmen und nicht mehr gestartete Abrufe zählen als unvollständig."""
    start_s, end_s = ds.zeitfenster(jetzt)
    t0, ref_ok, fehlt, ausnahmen, doppel, unlesbar = uhr(), False, 0, 0, 0, 0
    for t in titel:
        ok = False
        if uhr() - t0 <= RUNDENGRENZE_S:
            try:
                df, meta = laden(t, start_s, end_s)
                doppel += ds.hat_doppelzeile(meta)
                unlesbar += not meta_lesbar(meta)
                ok = vollstaendig(df, meta, r)
            except Exception:
                ausnahmen += 1
        if t == ds.REFERENZ:
            ref_ok = ok
        elif not ok:
            fehlt += 1
    return {"referenz_ok": ref_ok, "stichprobe": len(titel) - 1, "unvollstaendig": fehlt,
            "ausnahmen": ausnahmen, "doppelzeilen": doppel, "meta_unlesbar": unlesbar,
            "bereit": bool(ref_ok and len(titel) - 1 >= STICHPROBE_N and fehlt <= ERLAUBT_UNVOLLSTAENDIG)}


def warten(titel, laden, jetzt_fn, schlafen, ausgabe=print):
    start = jetzt_fn()
    r = referenztag(start)           # R steht mit dem Start fest
    ende = frist(start, r)
    runde = 0
    while True:
        runde += 1
        jetzt = jetzt_fn()
        m = messen(titel, laden, r, jetzt)
        ausgabe("[KURSBEREITSCHAFT] " + json.dumps(
            {"runde": runde, "utc": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
             "utc_ende": jetzt_fn().strftime("%Y-%m-%dT%H:%M:%SZ"), "r": r, **m}, sort_keys=True))
        if m["bereit"]:
            return "bereit", runde
        if jetzt_fn() + timedelta(seconds=ABSTAND_S) > ende:
            return "frist", runde
        schlafen(ABSTAND_S)


def main():
    status = "fehler"
    try:
        if os.environ.get("KURSBEREITSCHAFT", "").strip().lower() != "true":
            status = "aus"
        else:
            import yfinance as yf
            ds.stumm_schalten()
            titel = [ds.REFERENZ] + ds.stichprobe(us_universum(), STICHPROBE_N)
            status, _ = warten(titel, lambda t, a, e: ds.yf_laden(yf, t, a, e),
                               lambda: datetime.now(timezone.utc), time.sleep)
    except Exception as e:
        print("[KURSBEREITSCHAFT] " + json.dumps({"fehlerart": type(e).__name__}))
    print(f"[KURSBEREITSCHAFT] status={status}")
    pfad = os.environ.get("GITHUB_OUTPUT")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"status={status}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
