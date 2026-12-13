#!/usr/bin/env python3
"""
test_briefing_schritt2.py — Morning Briefing Schritt 2 (Aggregator v5.50.0, uiq-tracker #112)
===========================================================================================
Regeln (Entscheidung Axel 11.12.2026, Variante A), s. publish_daily_snapshot():
  1. daily_market_snapshot:<R> schreibt nur der erste vollstaendige und validierte Lauf nach
     Handelsschluss von R; danach unveraenderlich.
  2. Spaetere Laeufe fuer R -> daily_market_snapshot:late:<R>.
  3. Nicht zulaessige Laeufe -> daily_market_snapshot:rejected:<R>, kanonischer Stand frei.
  4. Kein Ueberschreiben des kanonischen Stands, auch nicht mit besseren Daten.
  5. R und Handelsschluss wie workers/ko-watchdog/ko-watchdog.js.

Geprueft:
  S1  R-Paritaet: _reference_trading_day == referenceTradingDay() aus ko-watchdog.js (per node
      ausgefuehrt) fuer jede halbe Stunde 15.12.2025–15.01.2029 plus Minutengrenzen 21:29/21:30
      an allen Feiertagen; Feiertagsliste, Gueltigkeitsende und Stichzeit textgleich.
  S1b Frische-Aequivalenz (REVIEW-01 3.2): Fuer Pruefzeit t und Erzeugungszeit g <= t gilt
      "Watchdog nennt den Master frisch" (g >= R_wd(t) T21:30Z, R_wd per node) genau dann,
      wenn der kanonische Tag des Laufs R(g) >= R_wd(t) ist — beide Seiten nutzen dieselbe
      Zeitgrenze, nur aus verschiedenen Zeitpunkten.
  S2  Validierung: zulaessiger Lauf ohne Gruende; je Fehlerfall genau der erwartete Grund
      (Briefing fehlt/leer, generated unlesbar oder mit Sekundenbruchteilen, last_trading_day != R,
      Herkunft != spy, SPY-Datensatz fehlt / _lastCloseDate != R / _lastRowIncomplete nicht False,
      D26-SPY True, SPY-Diagnose None, Diagnose fehlt, Flags LAST_ROW_INCOMPLETE /
      LABEL_AHEAD_OF_TICKER_DATA).
  S3  Ablauf mit simuliertem KV: erster Lauf kanonisch (+ Lese-Schluessel), weitere -> je eigener
      late-Schluessel, kanonisch byte-gleich; unzulaessige -> je eigener rejected-Schluessel;
      KV-Lesefehler -> rejected; Schreibfehler kanonisch -> Lese-Schluessel unveraendert;
      Schreibfehler late/rejected im Status sichtbar; Reparatur nur mit kanonischem Inhalt.
  S3b Lese-Schluessel nur vorwaerts (REVIEW-01 2.1, REVIEW-02): Lauf fuer aelteren Tag nach
      veroeffentlichtem neueren Stand -> rejected, nichts geschrieben (auch bei 404-Sicht auf den
      aelteren Schluessel); Altbestand ohne briefingMeta ueber 'generated': neuer -> bleibt,
      gleicher Tag/aelter -> ersetzt; Lesefehler Lese-Schluessel -> nicht schreiben.
  S3c Veraltete Negativ-Lesesicht: kanonischer Schluessel 404, Lese-Schluessel traegt R
      kanonisch -> late, kein zweites Kanonisch.
  S4  Zeitachse 10.–14.12.2026 (Do 22:00, Fr 10:13 verspaetet, Fr 22:00, Sa 04:15, So 04:15,
      Mo 22:00): Rollen, Schluessel, Lese-Schluessel. GEGENPROBE: Modell der bisherigen
      Stunden-Regel (e97f059, main()) ueberschreibt den Lese-Schluessel am Fr 10:13 mit dem
      verspaeteten Lauf.
  S5  Einbindung in main(): Aufruf publish_daily_snapshot, keine Schreibzugriffe mehr auf
      daily_market_snapshot_us, keine Stunden-Regel.
  S7  Herkunft last_trading_day (#107): get_last_trading_day() setzt "spy" bzw. "fallback_today"
      (yfinance gemockt); Rueckgabewert unveraendert.
  S8  Echte Archiv-Snapshots (SNAPSHOT_DIR, Anzahl mit SNAPSHOT_EXPECT) bestehen die Validierung
      gegen ihren Referenztag; ohne SNAPSHOT_DIR SKIP (nicht als bestanden gezaehlt).
      last_trading_day_source wird fuer Altdaten als "spy" angenommen — S8 belegt die Herkunft nicht.
  S6  Keine Netzwerkzugriffe (requests.get/put gesperrt), KV nur simuliert.

Lauf: python3 tests/test_briefing_schritt2.py   (oder pytest)
"""
import sys, os, json, logging, subprocess, tempfile, re
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
logging.disable(logging.CRITICAL)

import market_aggregator as ma

WATCHDOG = os.path.join(HERE, "workers", "ko-watchdog", "ko-watchdog.js")


class Skip(Exception):
    pass


def _skip(msg):
    if "PYTEST_CURRENT_TEST" in os.environ:
        import pytest
        pytest.skip(msg)
    raise Skip(msg)


def _no_network(*a, **k):
    raise AssertionError(f"ungemockter Netzwerkzugriff: {a[:1]}")


_ORIG = (ma.requests.get, ma.requests.put, ma.requests.post)
# Laufkennung der Umgebung (in GitHub Actions gesetzt) je Test entfernen und danach
# wiederherstellen: die erwarteten Schluessel gelten fuer eine Umgebung ohne
# GITHUB_RUN_ID; S3 setzt sie gezielt selbst (erster CI-Lauf PR #7, 12.12.2026).
_RUN_ENV = ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")
_saved_env = {}


def _guard_install():
    ma.requests.get = ma.requests.put = ma.requests.post = _no_network
    for k in _RUN_ENV:
        _saved_env[k] = os.environ.pop(k, None)


def _guard_restore():
    ma.requests.get, ma.requests.put, ma.requests.post = _ORIG
    for k in _RUN_ENV:
        v = _saved_env.pop(k, None)
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


try:
    import pytest

    @pytest.fixture(autouse=True)
    def _network_guard():
        _guard_install()
        yield
        _guard_restore()
except ImportError:
    pass


def _utc(y, m, d, h, mi=0, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# ── S1 ───────────────────────────────────────────────────────────────────────
def _js_reference_days(iso_list):
    src = open(WATCHDOG, encoding="utf-8").read()
    with tempfile.TemporaryDirectory() as td:
        mod = os.path.join(td, "wd.mjs")
        with open(mod, "w", encoding="utf-8") as f:
            f.write(src + "\nexport { referenceTradingDay, US_HOLIDAYS, US_HOLIDAYS_VALID_THROUGH, SESSION_CUTOFF_HHMM };\n")
        inp = os.path.join(td, "in.json")
        with open(inp, "w") as f:
            json.dump(iso_list, f)
        runner = os.path.join(td, "run.mjs")
        with open(runner, "w") as f:
            f.write(
                "import { readFileSync } from 'node:fs';\n"
                f"import * as wd from {json.dumps('file://' + mod)};\n"
                f"const xs = JSON.parse(readFileSync({json.dumps(inp)}, 'utf8'));\n"
                "const out = xs.map(x => wd.referenceTradingDay(new Date(x)));\n"
                "console.log(JSON.stringify({days: out, hol: wd.US_HOLIDAYS, vt: wd.US_HOLIDAYS_VALID_THROUGH, cut: wd.SESSION_CUTOFF_HHMM}));\n")
        res = subprocess.run(["node", runner], capture_output=True, text=True, timeout=120)
        assert res.returncode == 0, res.stderr[:500]
        return json.loads(res.stdout)


def test_s1_reference_day_parity_with_watchdog():
    times = []
    t, end = _utc(2025, 12, 15, 0), _utc(2029, 1, 15, 0)
    while t < end:
        times.append(t)
        t += timedelta(minutes=30)
    for h in sorted(ma.NYSE_HOLIDAYS):
        y, m, d = map(int, h.split("-"))
        for day in (datetime(y, m, d) - timedelta(days=1), datetime(y, m, d), datetime(y, m, d) + timedelta(days=1)):
            for hh, mm in ((21, 29), (21, 30), (0, 0), (23, 59)):
                times.append(day.replace(hour=hh, minute=mm, tzinfo=timezone.utc))
    js = _js_reference_days([_iso(x) for x in times])
    py = [ma._reference_trading_day(x) for x in times]
    diffs = [(_iso(x), a, b) for x, a, b in zip(times, py, js["days"]) if a != b]
    assert not diffs, diffs[:5]
    assert sorted(js["hol"]) == sorted(ma.NYSE_HOLIDAYS)
    assert js["vt"] == ma.NYSE_HOLIDAYS_VALID_THROUGH and js["cut"] == ma.NYSE_SESSION_CUTOFF_UTC
    print(f"    ({len(times)} Zeitpunkte verglichen)")
    # Stichproben (Wochentage 2026: 10.12. Do, 11.12. Fr, 14.12. Mo)
    assert ma._reference_trading_day(_utc(2026, 12, 11, 21, 29)) == "2026-12-10"
    assert ma._reference_trading_day(_utc(2026, 12, 11, 21, 30)) == "2026-12-11"
    assert ma._reference_trading_day(_utc(2026, 12, 13, 4, 15)) == "2026-12-11"
    assert ma._reference_trading_day(_utc(2026, 11, 27, 4, 15)) == "2026-11-25"   # nach Thanksgiving


def test_s1b_freshness_equivalence():
    checks, gens = [], []
    t = _utc(2026, 11, 20, 0)
    while t < _utc(2027, 1, 10, 0):
        for back_h in (0, 1, 3, 7, 13, 26, 50, 75):
            checks.append(t)
            gens.append(t - timedelta(hours=back_h, minutes=7))
        t += timedelta(hours=1, minutes=37)
    js = _js_reference_days([_iso(x) for x in checks])["days"]
    bad = []
    for tc, g, rwd in zip(checks, gens, js):
        fresh_wd = _iso(g) >= f"{rwd}T21:30:00Z"
        fresh_py = ma._reference_trading_day(g) >= rwd
        if fresh_wd != fresh_py:
            bad.append((_iso(tc), _iso(g), rwd))
    assert not bad, bad[:5]
    print(f"    ({len(checks)} Paare Pruefzeit/Erzeugungszeit)")


# ── S2 ───────────────────────────────────────────────────────────────────────
def _master(gen, ltd, spy_incomplete=False, flags=(), schema="data_integrity/1", di=True, src="spy",
            spy_close=None, spy_row=False, spy=True):
    m = {"meta": {"generated": gen, "last_trading_day": ltd, "last_trading_day_source": src},
         "tickers": [{"sym": "QQQ", "_lastCloseDate": ltd, "_lastRowIncomplete": False}]}
    if spy:
        m["tickers"].append({"sym": "SPY", "_lastCloseDate": spy_close or ltd, "_lastRowIncomplete": spy_row})
    if di:
        m["meta"]["data_integrity"] = {"schema": schema, "flags": list(flags),
                                       "lastRowIncomplete": {"spy": spy_incomplete}}
    return m


SNAP_OK = {"ok": True, "briefing": "Text", "generated": None}


def test_s2_validation():
    R = "2026-12-11"
    m = _master("2026-12-11T22:05:00Z", R)
    assert ma._briefing_validation(SNAP_OK, m, R) == []
    cases = [
        ({"ok": False, "reason": "no_api_key"}, m, "nicht erzeugt"),
        ({"ok": True, "briefing": "  "}, m, "Text leer"),
        (SNAP_OK, _master("2026-12-11 22:05", R), "unlesbar"),
        (SNAP_OK, _master("2026-12-11T20:00:00Z", R), "vor Handelsschluss"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", "2026-12-12", spy_close=R), "letzter Handelstag"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", None, spy_close=R), "letzter Handelstag"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_incomplete=True), "SPY-Tageszeile unvollstaendig"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_incomplete=None), "SPY-Diagnose fehlt"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, di=False), "Diagnose fehlt"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, schema=None), "Diagnose fehlt"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, flags=["LAST_ROW_INCOMPLETE"]), "LAST_ROW_INCOMPLETE"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, flags=["LABEL_AHEAD_OF_TICKER_DATA"]), "LABEL_AHEAD"),
        (SNAP_OK, _master("2026-12-11T22:05:00.123Z", R), "unlesbar"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, src="fallback_today"), "Herkunft"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, src=None), "Herkunft"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy=False), "SPY-Datensatz fehlt"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_close="2026-12-10"), "SPY-Kurszeile vom 2026-12-10"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_row=None), "_lastRowIncomplete None"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_row=True), "_lastRowIncomplete True"),
    ]
    for snap, mm, expect in cases:
        r = ma._briefing_validation(snap, mm, R)
        assert len(r) == 1 and expect in r[0], (expect, r)
    assert ma._parse_iso_utc("2026-12-11T22:05:00.123Z") is None      # wie isIsoUtc() im Watchdog
    assert ma._parse_iso_utc("2026-12-11T22:05:00Z") is not None


# ── S3 ───────────────────────────────────────────────────────────────────────
class FakeKV:
    def __init__(self):
        self.d, self.writes, self.read_error, self.write_fail = {}, [], set(), set()

    def read(self, key):
        if key in self.read_error:
            return ("error", "HTTP 500")
        if key in self.d:
            return ("ok", json.loads(self.d[key]))
        return ("missing", None)

    def write(self, data, key):
        self.writes.append(key)
        if key in self.write_fail:
            return False
        self.d[key] = json.dumps(data, sort_keys=True)
        return True


def _pub(kv, snap, master):
    return ma.publish_daily_snapshot(snap, master, kv_read=kv.read, kv_write=kv.write)


def _snap(text):
    return {"ok": True, "briefing": text}


def _only(kv, prefix):
    return sorted(k for k in kv.d if k.startswith(prefix))


def test_s3_publish_rules():
    R = "2026-12-11"
    kv = FakeKV()
    r = _pub(kv, _snap("A"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "canonical" and r["key"] == f"daily_market_snapshot:{R}" and r["reader"] is True
    canon = kv.d[f"daily_market_snapshot:{R}"]
    assert kv.d["daily_market_snapshot"] == canon
    bm = json.loads(canon)["briefingMeta"]
    assert bm == {"referenceDay": R, "role": "canonical", "canonicalKey": f"daily_market_snapshot:{R}",
                  "runGenerated": "2026-12-11T22:05:00Z", "reasons": []}
    # zwei weitere Laeufe (bessere Daten) -> je eigener late-Schluessel; kanonisch byte-gleich
    r1 = _pub(kv, _snap("B"), _master("2026-12-12T04:15:00Z", R))
    r2 = _pub(kv, _snap("C"), _master("2026-12-13T04:15:00Z", R))
    assert r1["role"] == r2["role"] == "late" and r1["written"] and r2["written"]
    assert r1["key"] == f"daily_market_snapshot:late:{R}:20261212T041500Z"
    assert r2["key"] == f"daily_market_snapshot:late:{R}:20261213T041500Z"
    assert [json.loads(kv.d[k])["briefing"] for k in _only(kv, f"daily_market_snapshot:late:{R}:")] == ["B", "C"]
    assert kv.d[f"daily_market_snapshot:{R}"] == canon and kv.d["daily_market_snapshot"] == canon
    assert r1["reader"] == "unchanged"
    # GITHUB_RUN_ID und GITHUB_RUN_ATTEMPT werden angehaengt
    os.environ["GITHUB_RUN_ID"] = "4242"
    try:
        r3 = _pub(kv, _snap("D"), _master("2026-12-13T04:15:00Z", R))
        os.environ["GITHUB_RUN_ATTEMPT"] = "2"
        r4 = _pub(kv, _snap("D2"), _master("2026-12-13T04:15:00Z", R))
    finally:
        os.environ.pop("GITHUB_RUN_ID", None)
        os.environ.pop("GITHUB_RUN_ATTEMPT", None)
    assert r3["key"] == f"daily_market_snapshot:late:{R}:20261213T041500Z-4242"
    assert r4["key"] == f"daily_market_snapshot:late:{R}:20261213T041500Z-4242-2"

    # unzulaessige Laeufe -> je eigener rejected-Schluessel, danach zulaessig -> kanonisch
    kv = FakeKV()
    a = _pub(kv, {"ok": False, "reason": "exception: x"}, _master("2026-12-11T22:05:00Z", R))
    b = _pub(kv, _snap("x"), _master("2026-12-12T04:15:00Z", R, flags=["LAST_ROW_INCOMPLETE"]))
    assert a["role"] == b["role"] == "rejected" and a["key"] != b["key"]
    assert len(_only(kv, f"daily_market_snapshot:rejected:{R}:")) == 2
    assert f"daily_market_snapshot:{R}" not in kv.d and "daily_market_snapshot" not in kv.d
    r = _pub(kv, _snap("E"), _master("2026-12-12T10:13:00Z", R))
    assert r["role"] == "canonical" and json.loads(kv.d["daily_market_snapshot"])["briefing"] == "E"

    # KV-Lesefehler -> rejected, nichts Kanonisches
    kv = FakeKV(); kv.read_error.add(f"daily_market_snapshot:{R}")
    r = _pub(kv, _snap("F"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "rejected" and "KV-Pruefung" in r["reasons"][0]
    assert kv.writes == [f"daily_market_snapshot:rejected:{R}:20261211T220500Z"]

    # Schreibfehler kanonisch -> Lese-Schluessel unveraendert
    kv = FakeKV(); kv.d["daily_market_snapshot"] = json.dumps({"alt": 1})
    kv.write_fail.add(f"daily_market_snapshot:{R}")
    r = _pub(kv, _snap("G"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "write_failed" and json.loads(kv.d["daily_market_snapshot"]) == {"alt": 1}

    # Schreibfehler late/rejected im Status sichtbar
    kv = FakeKV()
    _pub(kv, _snap("H"), _master("2026-12-11T22:05:00Z", R))
    kv.write_fail.add(f"daily_market_snapshot:late:{R}:20261212T041500Z")
    kv.write_fail.add(f"daily_market_snapshot:rejected:{R}:20261212T051500Z")
    assert _pub(kv, _snap("I"), _master("2026-12-12T04:15:00Z", R))["written"] is False
    assert _pub(kv, _snap(""), _master("2026-12-12T05:15:00Z", R))["written"] is False

    # Reparatur: kanonisch vorhanden, Lese-Schluessel traegt Vortag -> kanonischer Inhalt
    kv = FakeKV()
    _pub(kv, _snap("J"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    kv.write_fail.add("daily_market_snapshot")
    _pub(kv, _snap("K"), _master("2026-12-11T22:05:00Z", R))
    assert json.loads(kv.d["daily_market_snapshot"])["briefingMeta"]["referenceDay"] == "2026-12-10"
    kv.write_fail.clear()
    r = _pub(kv, _snap("L"), _master("2026-12-12T04:15:00Z", R))
    assert r["role"] == "late" and r["reader"] is True
    assert json.loads(kv.d["daily_market_snapshot"])["briefing"] == "K"


def test_s3b_reader_only_forward():
    # verspaeteter Lauf fuer Do, nachdem Fr kanonisch veroeffentlicht ist -> rejected, nichts geaendert
    kv = FakeKV()
    _pub(kv, _snap("Fr"), _master("2026-12-11T22:05:00Z", "2026-12-11"))
    before = dict(kv.d)
    r = _pub(kv, _snap("Do-spaet"), _master("2026-12-11T21:10:00Z", "2026-12-10"))
    assert r["role"] == "rejected" and "aelter als veroeffentlichter Stand" in r["reasons"][0]
    assert "daily_market_snapshot:2026-12-10" not in kv.d
    assert {k: v for k, v in kv.d.items() if not k.startswith("daily_market_snapshot:rejected:")} == before
    # dito bei veralteter 404-Sicht auf einen frueher geschriebenen Do-Schluessel
    kv = FakeKV()
    _pub(kv, _snap("Do"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    _pub(kv, _snap("Fr"), _master("2026-12-11T22:05:00Z", "2026-12-11"))
    kv.d.pop("daily_market_snapshot:2026-12-10")
    r = _pub(kv, _snap("Do-2"), _master("2026-12-11T21:20:00Z", "2026-12-10"))
    assert r["role"] == "rejected" and "daily_market_snapshot:2026-12-10" not in kv.d
    # Altbestand ohne briefingMeta: neuer als R -> unveraendert; gleicher Tag oder aelter -> ersetzt
    kv = FakeKV(); kv.d["daily_market_snapshot"] = json.dumps({"generated": "2026-12-12T04:15:00Z", "briefing": "alt-neu"})
    r = _pub(kv, _snap("X"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    assert r["reader"] == "unchanged" and json.loads(kv.d["daily_market_snapshot"])["briefing"] == "alt-neu"
    kv = FakeKV(); kv.d["daily_market_snapshot"] = json.dumps({"generated": "2026-12-11T04:17:42Z", "briefing": "alt-gleich"})
    r = _pub(kv, _snap("Y"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    assert r["reader"] is True and json.loads(kv.d["daily_market_snapshot"])["briefing"] == "Y"
    kv = FakeKV(); kv.d["daily_market_snapshot"] = json.dumps({"generated": "2026-12-09T22:15:00Z", "briefing": "alt"})
    r = _pub(kv, _snap("Z"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    assert r["reader"] is True and json.loads(kv.d["daily_market_snapshot"])["briefing"] == "Z"
    # Lesefehler am Lese-Schluessel -> nicht schreiben
    kv = FakeKV(); kv.read_error.add("daily_market_snapshot")
    r = _pub(kv, _snap("W"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    assert r["role"] == "canonical" and r["reader"] == "read_error" and "daily_market_snapshot" not in kv.d


def test_s3c_stale_negative_read():
    R = "2026-12-11"
    kv = FakeKV()
    _pub(kv, _snap("erst"), _master("2026-12-11T22:05:00Z", R))
    canon = kv.d.pop(f"daily_market_snapshot:{R}")       # simuliert veraltete 404-Sicht
    r = _pub(kv, _snap("zweit"), _master("2026-12-12T04:15:00Z", R))
    assert r["role"] == "late" and "note" in r
    assert f"daily_market_snapshot:{R}" not in kv.d and kv.d["daily_market_snapshot"] == canon


# ── S4 ───────────────────────────────────────────────────────────────────────
TIMELINE = [  # (generated, last_trading_day der Kursdaten, Text)
    ("2026-12-10T22:04:00Z", "2026-12-10", "Do-22"),
    ("2026-12-11T10:13:00Z", "2026-12-10", "Fr-10:13-verspaetet"),
    ("2026-12-11T22:04:00Z", "2026-12-11", "Fr-22"),
    ("2026-12-12T04:15:00Z", "2026-12-11", "Sa-04"),
    ("2026-12-13T04:15:00Z", "2026-12-11", "So-04"),
    ("2026-12-14T22:04:00Z", "2026-12-14", "Mo-22"),
]


def _old_rule(kv, snap, gen):
    """Modell der Regel bis v5.49.0 (main(), e97f059): Stunde < 12 -> daily_market_snapshot,
    sonst daily_market_snapshot_us UND daily_market_snapshot."""
    hour = int(gen[11:13])
    key = "daily_market_snapshot" if hour < 12 else "daily_market_snapshot_us"
    kv.write(snap, key)
    if hour >= 12:
        kv.write(snap, "daily_market_snapshot")


def test_s4_timeline_and_counterproof():
    kv, roles, reader = FakeKV(), [], []
    for gen, ltd, text in TIMELINE:
        r = _pub(kv, _snap(text), _master(gen, ltd))
        roles.append((r["role"], r["referenceDay"]))
        reader.append(json.loads(kv.d["daily_market_snapshot"])["briefing"])
    assert roles == [("canonical", "2026-12-10"), ("late", "2026-12-10"), ("canonical", "2026-12-11"),
                     ("late", "2026-12-11"), ("late", "2026-12-11"), ("canonical", "2026-12-14")], roles
    assert reader == ["Do-22", "Do-22", "Fr-22", "Fr-22", "Fr-22", "Mo-22"], reader
    assert json.loads(kv.d["daily_market_snapshot:late:2026-12-10:20261211T101300Z"])["briefing"] == "Fr-10:13-verspaetet"
    assert [json.loads(kv.d[k])["briefing"] for k in _only(kv, "daily_market_snapshot:late:2026-12-11:")] == ["Sa-04", "So-04"]
    assert "daily_market_snapshot_us" not in kv.d
    # Gegenprobe: bisherige Regel
    old, seen = FakeKV(), []
    for gen, ltd, text in TIMELINE:
        _old_rule(old, _snap(text), gen)
        seen.append(json.loads(old.d["daily_market_snapshot"])["briefing"])
    assert seen[1] == "Fr-10:13-verspaetet" and seen[3] == "Sa-04" and seen[4] == "So-04", seen
    # und die Modellannahme stimmt mit dem Quelltext von e97f059 ueberein
    base = subprocess.check_output(["git", "-C", HERE, "show", "e97f059:market_aggregator.py"], text=True)
    assert '_snap_key = "daily_market_snapshot" if _lauf_hour < 12 else "daily_market_snapshot_us"' in base
    assert 'if _lauf_hour >= 12:\n            push_to_cloudflare_kv(_snap_result, key="daily_market_snapshot")' in base


# ── S5 ───────────────────────────────────────────────────────────────────────
def test_s5_main_wiring():
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    assert src.count("_pub = publish_daily_snapshot(_snap_result, master)") == 1
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    assert 'key="daily_market_snapshot_us"' not in code and "_lauf_hour" not in code
    assert re.findall(r'push_to_cloudflare_kv\([^)]*daily_market_snapshot', code) == []
    # mindestens v5.50.0 (spaetere Versionen behalten die Verdrahtung; v5.51.0 Schritt 3-S)
    assert tuple(int(x) for x in ma.AGGREGATOR_VERSION.split(".")) >= (5, 50, 0)
    assert '"last_trading_day_source": _LAST_TRADING_DAY_SOURCE' in src


# ── S6 ───────────────────────────────────────────────────────────────────────
def test_s6_kv_read_without_creds_is_error():
    env_old = {k: os.environ.pop(k, None) for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN", "CF_KV_NS_ID")}
    try:
        assert ma._kv_read("daily_market_snapshot:2026-12-11")[0] == "error"
    finally:
        for k, v in env_old.items():
            if v is not None:
                os.environ[k] = v


# ── S7 ───────────────────────────────────────────────────────────────────────
def test_s7_last_trading_day_source():
    import pandas as pd
    from datetime import date
    old = ma.yf.download
    try:
        ma.yf.download = lambda *a, **k: pd.DataFrame({"Close": [1.0, 2.0]},
                                                     index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
        assert ma.get_last_trading_day() == date(2026, 12, 11) and ma._LAST_TRADING_DAY_SOURCE == "spy"
        def boom(*a, **k):
            raise RuntimeError("yfinance down")
        ma.yf.download = boom
        assert ma.get_last_trading_day() == date.today() and ma._LAST_TRADING_DAY_SOURCE == "fallback_today"
        ma.yf.download = lambda *a, **k: pd.DataFrame()
        ma.get_last_trading_day()
        assert ma._LAST_TRADING_DAY_SOURCE == "fallback_today"
    finally:
        ma.yf.download = old


# ── S8 ───────────────────────────────────────────────────────────────────────
def test_s8_archive_runs_would_be_canonical():
    """Echte Archiv-Snapshots (SNAPSHOT_DIR, *.json.gz aus uiq-archive) bestehen die Validierung
    gegen ihren eigenen Referenztag; last_trading_day_source gab es vor v5.50.0 nicht und wird
    als "spy" angenommen (die uebrigen Pruefungen laufen auf den echten Feldern)."""
    import gzip, glob
    d = os.environ.get("SNAPSHOT_DIR", "")
    files = sorted(glob.glob(os.path.join(d, "*.json.gz"))) if d else []
    if not files:
        _skip("SNAPSHOT_DIR nicht gesetzt oder leer")   # REVIEW-04: SKIP, nicht bestanden
    exp = os.environ.get("SNAPSHOT_EXPECT", "")
    if exp:
        assert len(files) == int(exp), (len(files), exp)
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            m = json.load(fh)
        m["meta"].setdefault("last_trading_day_source", "spy")
        R = ma._reference_trading_day(ma._parse_iso_utc(m["meta"]["generated"]))
        assert ma._briefing_validation({"ok": True, "briefing": "x"}, m, R) == [], (f, R)
    print(f"    ({len(files)} Archiv-Snapshots zulaessig: {', '.join(os.path.basename(f) for f in files)})")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_s")]
    fails = skips = 0
    for t in tests:
        _guard_install()
        try:
            t()
            print(f"OK    {t.__name__}")
        except Skip as e:
            skips += 1
            print(f"SKIP  {t.__name__}: {e}")
        except AssertionError as e:
            fails += 1
            print(f"FAIL  {t.__name__}: {e}")
        except Exception as e:
            fails += 1
            print(f"ERROR {t.__name__}: {type(e).__name__}: {e}")
        finally:
            _guard_restore()
    print(f"\n{len(tests) - fails - skips}/{len(tests)} bestanden, {skips} uebersprungen, {fails} Fehler")
    sys.exit(1 if fails else 0)
