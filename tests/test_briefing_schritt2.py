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
  S2  Validierung: zulaessiger Lauf ohne Gruende; je Fehlerfall genau der erwartete Grund
      (Briefing fehlt/leer, generated unlesbar, last_trading_day != R, D26-SPY).
  S3  Ablauf mit simuliertem KV: erster Lauf kanonisch (+ Lese-Schluessel), zweiter -> late,
      kanonisch byte-gleich; unzulaessig -> rejected, kanonisch frei, dann zulaessig -> kanonisch;
      KV-Lesefehler -> rejected, nichts Kanonisches geschrieben; Schreibfehler kanonisch ->
      Lese-Schluessel unveraendert; Reparatur des Lese-Schluessels mit kanonischem Inhalt.
  S4  Zeitachse 10.–14.12.2026 (Do 22:00, Fr 10:13 verspaetet, Fr 22:00, Sa 04:15, So 04:15,
      Mo 22:00): Rollen, Schluessel, Lese-Schluessel. GEGENPROBE: Modell der bisherigen
      Stunden-Regel (e97f059, main()) ueberschreibt den Lese-Schluessel am Fr 10:13 mit dem
      verspaeteten Lauf.
  S5  Einbindung in main(): Aufruf publish_daily_snapshot, keine Schreibzugriffe mehr auf
      daily_market_snapshot_us, keine Stunden-Regel.
  S6  Keine Netzwerkzugriffe (requests.get/put gesperrt), KV nur simuliert.

Lauf: python3 tests/test_briefing_schritt2.py   (oder pytest)
"""
import sys, os, json, copy, logging, subprocess, tempfile, re
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
logging.disable(logging.CRITICAL)

import market_aggregator as ma

WATCHDOG = os.path.join(HERE, "workers", "ko-watchdog", "ko-watchdog.js")


def _no_network(*a, **k):
    raise AssertionError(f"ungemockter Netzwerkzugriff: {a[:1]}")


_ORIG = (ma.requests.get, ma.requests.put, ma.requests.post)


def _guard_install():
    ma.requests.get = ma.requests.put = ma.requests.post = _no_network


def _guard_restore():
    ma.requests.get, ma.requests.put, ma.requests.post = _ORIG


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


# ── S2 ───────────────────────────────────────────────────────────────────────
def _master(gen, ltd, spy_incomplete=False):
    return {"meta": {"generated": gen, "last_trading_day": ltd,
                     "data_integrity": {"lastRowIncomplete": {"spy": spy_incomplete}}}}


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
        (SNAP_OK, _master("2026-12-11T22:05:00Z", "2026-12-12"), "letzter Handelstag"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", None), "letzter Handelstag"),
        (SNAP_OK, _master("2026-12-11T22:05:00Z", R, spy_incomplete=True), "D26"),
    ]
    for snap, mm, expect in cases:
        r = ma._briefing_validation(snap, mm, R)
        assert len(r) == 1 and expect in r[0], (expect, r)
    assert ma._parse_iso_utc("2026-12-11T22:05:00.123Z") is not None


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


def test_s3_publish_rules():
    R = "2026-12-11"
    kv = FakeKV()
    r = _pub(kv, _snap("A"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "canonical" and r["key"] == f"daily_market_snapshot:{R}" and r["readerWritten"]
    canon = kv.d[f"daily_market_snapshot:{R}"]
    assert kv.d["daily_market_snapshot"] == canon
    bm = json.loads(canon)["briefingMeta"]
    assert bm == {"referenceDay": R, "role": "canonical", "canonicalKey": f"daily_market_snapshot:{R}",
                  "runGenerated": "2026-12-11T22:05:00Z", "reasons": []}
    # zweiter Lauf (bessere Daten) -> late, kanonisch und Lese-Schluessel byte-gleich
    r = _pub(kv, _snap("B besser"), _master("2026-12-12T04:15:00Z", R))
    assert r["role"] == "late" and r["key"] == f"daily_market_snapshot:late:{R}"
    assert kv.d[f"daily_market_snapshot:{R}"] == canon and kv.d["daily_market_snapshot"] == canon
    assert json.loads(kv.d[f"daily_market_snapshot:late:{R}"])["briefing"] == "B besser"
    assert "readerRepaired" not in r

    # unzulaessig zuerst -> rejected, danach zulaessig -> kanonisch
    kv = FakeKV()
    r = _pub(kv, {"ok": False, "reason": "exception: x"}, _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "rejected" and f"daily_market_snapshot:{R}" not in kv.d and "daily_market_snapshot" not in kv.d
    r = _pub(kv, _snap("C"), _master("2026-12-12T04:15:00Z", R))
    assert r["role"] == "canonical" and json.loads(kv.d["daily_market_snapshot"])["briefing"] == "C"

    # KV-Lesefehler -> rejected, nichts Kanonisches
    kv = FakeKV(); kv.read_error.add(f"daily_market_snapshot:{R}")
    r = _pub(kv, _snap("D"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "rejected" and "KV-Pruefung" in r["reasons"][0]
    assert kv.writes == [f"daily_market_snapshot:rejected:{R}"]

    # Schreibfehler kanonisch -> Lese-Schluessel unveraendert
    kv = FakeKV(); kv.d["daily_market_snapshot"] = json.dumps({"alt": 1})
    kv.write_fail.add(f"daily_market_snapshot:{R}")
    r = _pub(kv, _snap("E"), _master("2026-12-11T22:05:00Z", R))
    assert r["role"] == "write_failed" and json.loads(kv.d["daily_market_snapshot"]) == {"alt": 1}

    # Reparatur: kanonisch vorhanden, Lese-Schluessel traegt Vortag -> kanonischer Inhalt (nicht dieser Lauf)
    kv = FakeKV()
    _pub(kv, _snap("F"), _master("2026-12-10T22:05:00Z", "2026-12-10"))
    kv.write_fail.add("daily_market_snapshot")
    _pub(kv, _snap("G"), _master("2026-12-11T22:05:00Z", R))       # kanonisch R, Lese-Schluessel scheitert
    assert json.loads(kv.d["daily_market_snapshot"])["briefingMeta"]["referenceDay"] == "2026-12-10"
    kv.write_fail.clear()
    r = _pub(kv, _snap("H"), _master("2026-12-12T04:15:00Z", R))
    assert r["role"] == "late" and r.get("readerRepaired") is True
    assert json.loads(kv.d["daily_market_snapshot"])["briefing"] == "G"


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
    assert json.loads(kv.d["daily_market_snapshot:late:2026-12-10"])["briefing"] == "Fr-10:13-verspaetet"
    assert json.loads(kv.d["daily_market_snapshot:late:2026-12-11"])["briefing"] == "So-04"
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
    assert ma.AGGREGATOR_VERSION == "5.50.0"


# ── S6 ───────────────────────────────────────────────────────────────────────
def test_s6_kv_read_without_creds_is_error():
    env_old = {k: os.environ.pop(k, None) for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN", "CF_KV_NS_ID")}
    try:
        assert ma._kv_read("daily_market_snapshot:2026-12-11")[0] == "error"
    finally:
        for k, v in env_old.items():
            if v is not None:
                os.environ[k] = v


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_s")]
    fails = 0
    for t in tests:
        _guard_install()
        try:
            t()
            print(f"OK    {t.__name__}")
        except AssertionError as e:
            fails += 1
            print(f"FAIL  {t.__name__}: {e}")
        except Exception as e:
            fails += 1
            print(f"ERROR {t.__name__}: {type(e).__name__}: {e}")
        finally:
            _guard_restore()
    print(f"\n{len(tests) - fails}/{len(tests)} bestanden, {fails} Fehler")
    sys.exit(1 if fails else 0)
