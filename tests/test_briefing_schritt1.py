#!/usr/bin/env python3
"""
test_briefing_schritt1.py — Morning Briefing Schritt 1 (Aggregator v5.49.0)
=========================================================================
uiq-tracker #109 (Prompt-Formatierung B5/B8/B12), #114 (DIX ETF-Korb veraltet),
#88 (HY-Signal relativ). Quelle der Befunde: Muse-Zwischenbilanz 11.12.2026.

Geprueft (positive UND negative Faelle, Gegenprobe gegen den Vorgaengerstand):
  T1  FINRA-Kopfzeile: Spalten werden per Name gefunden; unbekannte Kopfzeile -> None.
  T2  fetch_finra_dix_csv mit FINRA-Layout (Date|Symbol|...): ok, Korb 4/4, DIX = Summe/Summe,
      Datum aus der Datei. GEGENPROBE: die Fassung von BASE_REF liefert fuer dieselbe Datei ok=False.
  T3  fetch_finra_dix_csv: nur Feiertagsdateien (Kopf+Trailer) -> ok=False mit Grund.
  T4  Altersgrenze: frisch -> unveraendert; 2026-01-06 am 11.12. -> verworfen, Stale-Felder gesetzt;
      ohne Datum / Zukunftsdatum -> verworfen; Grenzwert DIX_ETF_MAX_AGE_DAYS -> frisch.
  T5  Prompt-Zeile DIX: mit Datenstand; veraltet -> n/v mit Datum; nichts -> None.
  T6  HY-Signal: Niveau ODER relativ (Client-Registry-Schwellen); ohne Z nur Niveau.
  T7  Prompt-Zeilen HY / Net Liquidity: keine Dict-Dumps, Werte und Datenstand enthalten.
  T8  Termstruktur: Baender identisch mit classify_regime_v2 (Gitter 0,90..1,15), Lage VIX/VIX3M.
  T9  INVARIANZ (Runde 2): build_server_market_context + calc_server_strategy_gates liefern auf
      allen Archiv-Snapshots dieselben Faktorwerte, Signale, Summary und Gates wie BASE_REF;
      neu sind nur die Labels von vvix/skew.
  T10 Prompt Ende-zu-Ende (API gemockt) auf Archiv-Snapshots: keine Dict-Dumps, keine
      "vvix: <zahl>"/"skew: <zahl>"-Zeilen, VVIX/SKEW mit Rohwert, Termstruktur-Zeile vorhanden.
      GEGENPROBE: der Prompt von BASE_REF enthaelt die Fehler (Dict-Dump, "vvix: ").
  T11 Aktive Kopie: generate_daily_snapshot ist die zweite Definition (die geaenderte).

Archiv-Snapshots: Umgebungsvariable SNAPSHOT_DIR (Dateien *.json.gz aus uiq-archive
data/snapshots/). Ohne SNAPSHOT_DIR werden T9/T10 uebersprungen.
BASE_REF: Git-Referenz des Vorgaengerstands (Standard e97f059, main vor v5.49.0).
Lauf: python3 tests/test_briefing_schritt1.py   (oder pytest)
"""
import sys, os, json, gzip, glob, ast, re, copy, logging, subprocess, types
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
logging.disable(logging.CRITICAL)

import market_aggregator as ma

BASE_REF = os.environ.get("BASE_REF", "e97f059")
SNAPSHOT_DIR = os.environ.get("SNAPSHOT_DIR", "")

FINRA_HEADER = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market"
FINRA_FILE = "\n".join([
    FINRA_HEADER,
    "20261210|AAPL|1000|10|3000|B,Q,N",
    "20261210|DIA|200|0|500|B,Q,N",
    "20261210|IWM|3000|5|6000|B,Q,N",
    "20261210|QQQ|5000|50|9000|B,Q,N",
    "20261210|SPY|8000|80|14000|B,Q,N",
    "20261210|ZZZZ|1|0|2|Q",
    "8",
]) + "\n" + ("\n" * 600)  # > 500 Zeichen wie echte Dateien


# ── Hilfen ────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


def _mock_get_factory(files_by_date):
    def _get(url, headers=None, timeout=None, **kw):
        m = re.search(r"CNMSshvol(\d{8})\.txt", url)
        txt = files_by_date.get(m.group(1)) if m else None
        return _Resp(200, txt) if txt is not None else _Resp(404, "")
    return _get


def _base_source():
    return subprocess.check_output(["git", "-C", HERE, "show", f"{BASE_REF}:market_aggregator.py"],
                                   text=True)


# Funktionen, die im Vorgaengerstand gemeinsam ersetzt werden muessen, damit eine
# BASE-Funktion nicht versehentlich neue Hilfsfunktionen aufruft.
_BASE_SET = ("build_server_market_context", "calc_server_strategy_gates",
             "generate_daily_snapshot", "fetch_finra_dix_csv")


def _base_function(name, occurrence=-1):
    """Funktion aus BASE_REF ausfuehren: Namensraum = aktuelles Modul, aber alle
    Funktionen aus _BASE_SET in der BASE_REF-Fassung (jeweils letzte Definition)."""
    src = _base_source()
    tree = ast.parse(src)
    ns = dict(vars(ma))
    for fn in _BASE_SET:
        defs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn]
        node = defs[occurrence]
        exec(compile(ast.get_source_segment(src, node), f"{BASE_REF}:{fn}", "exec"), ns)
    return ns[name], ns


def _snapshots():
    if not SNAPSHOT_DIR:
        return []
    out = []
    for f in sorted(glob.glob(os.path.join(SNAPSHOT_DIR, "*.json.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            out.append((os.path.basename(f), json.load(fh)))
    return out


def _capture_prompt(fn, master, ns=None):
    """generate_daily_snapshot mit gemocktem urlopen aufrufen, Prompt zurueckgeben."""
    import urllib.request as ur
    captured = {}

    class _R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return json.dumps({"content": [{"type": "text", "text": "TEST"}],
                               "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()

    def _urlopen(req, timeout=None):
        captured["body"] = json.loads(req.data.decode())
        return _R()

    old_open, old_key = ur.urlopen, os.environ.get("ANTHROPIC_API_KEY")
    ur.urlopen = _urlopen
    os.environ["ANTHROPIC_API_KEY"] = "test-dummy"
    try:
        fn(copy.deepcopy(master))
    finally:
        ur.urlopen = old_open
        if old_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_key
    msgs = captured.get("body", {}).get("messages", [])
    return "\n".join(m["content"] if isinstance(m["content"], str)
                     else "".join(c.get("text", "") for c in m["content"]) for m in msgs)


# ── T1 ───────────────────────────────────────────────────────────────────────
def test_t1_finra_columns():
    assert ma._finra_csv_columns(FINRA_HEADER) == (1, 2, 4, 0)
    assert ma._finra_csv_columns("Date|Symbol|ShortVolume|Short Exempt Volume|TotalVolume|Market") == (1, 2, 4, 0)
    assert ma._finra_csv_columns("Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market") == (0, 1, 3, None)
    assert ma._finra_csv_columns("foo|bar") is None
    assert ma._finra_csv_columns("") is None


# ── T2 ───────────────────────────────────────────────────────────────────────
def _yesterday_key():
    from datetime import timedelta
    return (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y%m%d")


def test_t2_finra_csv_parses_layout_and_base_fails():
    files = {_yesterday_key(): FINRA_FILE}
    old_get = ma.requests.get
    ma.requests.get = _mock_get_factory(files)
    try:
        r = ma.fetch_finra_dix_csv(ma.DIX_ETF_BASKET)
        base_fn, base_ns = _base_function("fetch_finra_dix_csv")
        base_ns["requests"].get = _mock_get_factory(files)
        r_base = base_fn(["SPY", "QQQ", "IWM", "DIA"])
    finally:
        ma.requests.get = old_get
    assert r["ok"] is True, r
    assert r["basketSize"] == 4 and r["basket"] == ["DIA", "IWM", "QQQ", "SPY"]
    exp = round((200 + 3000 + 5000 + 8000) / (500 + 6000 + 9000 + 14000) * 100, 2)
    assert r["dix"] == exp, (r["dix"], exp)
    assert r["date"] == "2026-12-10"          # aus der Datei, nicht aus dem Dateinamen
    assert r["source"] == "finra_regsho_csv"
    assert "dollar" not in r["methodology"].lower()
    # Gegenprobe: Vorgaengerstand erkennt keine Zeile
    assert r_base["ok"] is False and "Keine Universum-Ticker" in r_base["reason"], r_base


# ── T3 ───────────────────────────────────────────────────────────────────────
def test_t3_finra_csv_holiday_only():
    old_get = ma.requests.get
    ma.requests.get = _mock_get_factory({})  # alle 404
    try:
        r = ma.fetch_finra_dix_csv(ma.DIX_ETF_BASKET)
    finally:
        ma.requests.get = old_get
    assert r["ok"] is False and "nicht verfügbar" in r["reason"]


# ── T4 ───────────────────────────────────────────────────────────────────────
def test_t4_age_guard():
    now = datetime(2026, 12, 11, 4, 15, tzinfo=timezone.utc)
    fresh = {"ok": True, "dix": 55.1, "date": "2026-12-10", "source": "finra_regsho_csv"}
    dg = {}
    assert ma._dix_etf_age_guard(dict(fresh), dg, now) == fresh and dg == {}
    # Grenzwert: genau DIX_ETF_MAX_AGE_DAYS -> frisch
    edge = dict(fresh, date="2026-12-06")
    assert ma.DIX_ETF_MAX_AGE_DAYS == 5
    assert ma._dix_etf_age_guard(dict(edge), {}, now)["ok"] is True
    # Fall vom 11.12.2026: Stand 2026-01-06
    stale = {"ok": True, "dix": 57.38, "date": "2026-01-06", "source": "finra_regshodaily"}
    dg = {}
    r = ma._dix_etf_age_guard(dict(stale), dg, now)
    assert r["ok"] is False and "2026-01-06" in r["reason"]
    assert dg == {"dixEtfBasketStaleValue": 57.38, "dixEtfBasketStaleDate": "2026-01-06",
                  "dixEtfBasketStaleSource": "finra_regshodaily"}
    # einen Tag ueber der Grenze
    assert ma._dix_etf_age_guard(dict(fresh, date="2026-12-05"), {}, now)["ok"] is False
    # ohne Datum / unlesbar / Zukunft -> verworfen
    for d in (None, "", "12/10/2026", "2026-12-12"):
        assert ma._dix_etf_age_guard(dict(fresh, date=d), {}, now)["ok"] is False, d
    # nicht-ok bleibt unveraendert
    nok = {"ok": False, "reason": "x"}
    assert ma._dix_etf_age_guard(nok, {}, now) is nok


# ── T5 ───────────────────────────────────────────────────────────────────────
def test_t5_prompt_line_dix():
    l = ma._prompt_line_dix_etf({"dixEtfBasket": 55.1, "dixEtfBasketSource": "finra_regsho_csv",
                                 "dixEtfBasketDate": "2026-12-10"})
    assert "Stand 2026-12-10" in l and "55.1%" in l and "SPY/QQQ/IWM/DIA" in l
    l = ma._prompt_line_dix_etf({"dixEtfBasketStaleDate": "2026-01-06", "dixEtfBasketStaleValue": 57.38})
    assert "n/v" in l and "2026-01-06" in l and "57.38" not in l
    assert ma._prompt_line_dix_etf({}) is None
    assert ma._prompt_line_dix_etf(None) is None


# ── T6 ───────────────────────────────────────────────────────────────────────
def test_t6_hy_signal():
    # Befund B5: 3,65 %, Z +2,69 -> bisher "normal"
    assert ma._hy_signal_level(3.65) == "normal"
    assert ma._hy_signal_relative(2.69) == "STRESS"
    assert ma._hy_signal_combined(3.65, 2.69) == "STRESS"
    assert ma._hy_signal_combined(3.65, 1.0) == "erhöht"
    assert ma._hy_signal_combined(3.65, 0.49) == "normal"
    assert ma._hy_signal_combined(3.65, 0.5) == "erhöht"      # Grenze inklusive (zgte)
    assert ma._hy_signal_combined(3.65, 1.5) == "STRESS"      # Grenze inklusive (zgte)
    assert ma._hy_signal_combined(5.2, -1.0) == "STRESS"      # Niveau schlaegt relativ
    assert ma._hy_signal_combined(4.5, None) == "erhöht"      # ohne Z nur Niveau
    assert ma._hy_signal_relative(None) is None
    # Schwellen = Client-Registry ko-indicators.json hy_spread
    assert ma._hy_signal_relative(1.4999) == "erhöht" and ma._hy_signal_relative(0.4999) == "normal"


# ── T7 ───────────────────────────────────────────────────────────────────────
def test_t7_prompt_lines_hy_netliq():
    hy = {"label": "ICE BofA US High Yield Spread (%)", "current": 3.65, "date": "2026-12-09",
          "zscore": 2.69, "percentile": 98, "n_obs": 298, "signal": "STRESS",
          "signal_level": "normal", "signal_relative": "STRESS", "ok": True}
    l = ma._prompt_line_hy(hy)
    assert "{" not in l and "3.65 %" in l and "+2.69" in l and "Perzentil 98" in l
    assert "Stand 2026-12-09" in l and "→ STRESS" in l and "Niveau: normal" in l
    # Altdaten ohne signal_level/relative (Snapshots vor v5.49.0)
    l2 = ma._prompt_line_hy({k: v for k, v in hy.items() if not k.startswith("signal_")} | {"signal": "normal"})
    assert "{" not in l2 and "→ normal" in l2 and "Niveau" not in l2
    assert ma._prompt_line_hy({"ok": False}) == "HY-Spread: n/v"
    nl = {"current": 5872.9, "trend_4w": 82.2, "date": "2026-12-09", "signal": "EXPANDIEREND", "ok": True}
    l = ma._prompt_line_net_liquidity(nl)
    assert "{" not in l and "5872.9 Mrd USD" in l and "+82.2" in l and "EXPANDIEREND" in l
    assert ma._prompt_line_net_liquidity(None) == "Net Liquidity (Fed): n/v"


# ── T8 ───────────────────────────────────────────────────────────────────────
def test_t8_vix_term_bands_match_regime():
    band_of = {"STRESS_UNSTABLE": "invers", "POST_PANIC_REVERSION": "flach",
               "BULL_QUIET": "Contango", "BULL_FRAGILE": "Contango"}
    vix = 20.0
    for i in range(90, 116):
        r = i / 100
        v3 = round(vix * r, 6)
        regime, ratio = ma.classify_regime_v2(vix, v3, None)
        line = ma._prompt_line_vix_term({"vix": vix, "vix3m": v3})
        assert f"VIX3M/VIX = {ratio}" in line, (line, ratio)
        assert band_of[regime] in line, (r, regime, line)
    # 11.12.2026 04 UTC: VIX 26,23 / VIX3M 25,83 -> 0,985 flach, VIX ueber VIX3M
    l = ma._prompt_line_vix_term({"vix": 26.23, "vix3m": 25.83})
    assert "0.985" in l and "flach" in l and "VIX über VIX3M" in l
    assert ma._prompt_line_vix_term({"vix": None, "vix3m": 25}) == "VIX-Termstruktur: n/v"


# ── T9 ───────────────────────────────────────────────────────────────────────
def _ctx_core(ctx):
    return ({fid: (f.get("value"), f.get("signal")) for fid, f in ctx["factors"].items()},
            ctx["summary"], ctx["regime"])


def test_t9_invariance_context_and_gates():
    snaps = _snapshots()
    if not snaps:
        print("    (T9 uebersprungen: SNAPSHOT_DIR nicht gesetzt)")
        return
    base_ctx, _ = _base_function("build_server_market_context")
    base_gates, _ = _base_function("calc_server_strategy_gates")
    for name, master in snaps:
        new = ma.build_server_market_context(copy.deepcopy(master))
        old = base_ctx(copy.deepcopy(master))
        # Kalenderfaktoren haengen an der Uhrzeit des Aufrufs, sind aber in beiden gleich.
        assert _ctx_core(new) == _ctx_core(old), name
        for reg in ("STRESS_UNSTABLE", "POST_PANIC_REVERSION", "BULL_QUIET", "BULL_FRAGILE", None):
            assert ma.calc_server_strategy_gates(reg, new) == base_gates(reg, old), (name, reg)
        # Labels: nur vvix/skew neu, mit Rohwert
        changed = {fid for fid in new["factors"]
                   if new["factors"][fid].get("label") != old["factors"][fid].get("label")}
        assert changed <= {"vvix", "skew"}, (name, changed)
        zs = master["market"]["zscores"]
        if "vvix" in new["factors"]:
            assert new["factors"]["vvix"]["label"].startswith(f"VVIX: {zs['vvix']['current']} ")
        if "skew" in new["factors"]:
            assert new["factors"]["skew"]["label"].startswith(f"SKEW: {zs['skew']['current']} ")


# ── T10 ──────────────────────────────────────────────────────────────────────
def test_t10_prompt_end_to_end():
    snaps = _snapshots()
    if not snaps:
        print("    (T10 uebersprungen: SNAPSHOT_DIR nicht gesetzt)")
        return
    base_gen, _ = _base_function("generate_daily_snapshot")
    for name, master in snaps:
        p_new = _capture_prompt(ma.generate_daily_snapshot, master)
        p_old = _capture_prompt(base_gen, master)
        assert p_new and p_old, name
        assert "{'" not in p_new, (name, "Dict-Dump im Prompt")
        assert not re.search(r"^(vvix|skew): -?\d", p_new, re.M), name
        assert "VVIX: " in p_new and "SKEW: " in p_new, name
        assert "VIX-Termstruktur: VIX3M/VIX = " in p_new, name
        assert "HY-Spread (ICE BofA US High Yield): " in p_new, name
        dg = master["market"].get("dixGex") or {}
        if dg.get("dixEtfBasket") is not None:
            assert f"Stand {dg.get('dixEtfBasketDate')}" in p_new, name
        # Gegenprobe Vorgaengerstand: Fehler sichtbar
        assert "{'" in p_old and re.search(r"^vvix: -?\d", p_old, re.M), name
        # Gates-Zeile unveraendert
        g_new = re.search(r"^Berechnete Gates: .*$", p_new, re.M).group(0)
        g_old = re.search(r"^Berechnete Gates: .*$", p_old, re.M).group(0)
        assert g_new == g_old, name


# ── T11 ──────────────────────────────────────────────────────────────────────
def test_t11_active_copy():
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    lines = [i + 1 for i, l in enumerate(src.splitlines()) if l.startswith("def generate_daily_snapshot(")]
    assert len(lines) == 2
    assert ma.generate_daily_snapshot.__code__.co_firstlineno == lines[1]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_t")]
    fails = 0
    for t in tests:
        try:
            t()
            print(f"OK    {t.__name__}")
        except AssertionError as e:
            fails += 1
            print(f"FAIL  {t.__name__}: {e}")
        except Exception as e:
            fails += 1
            print(f"ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - fails}/{len(tests)} bestanden")
    sys.exit(1 if fails else 0)
