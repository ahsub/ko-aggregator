#!/usr/bin/env python3
"""
test_briefing_schritt3s.py — Morning Briefing Schritt 3-S (Aggregator v5.51.0, uiq-tracker #110)
==============================================================================================
Konzept 04 (Abnahme Axel 12.12.2026), §2: daily_market_snapshot enthaelt zusaetzlich den Block
"tearsheet" — eine Projektion vorhandener Master-Felder desselben Laufs. Additiv; Gates,
marketContext und Prompt unveraendert; ein Fehler im Block-Bau gefaehrdet den Snapshot nicht.

  U1 Projektion: jeder Teilblock enthaelt genau die vereinbarten Felder mit den Master-Werten;
     sectorRS kommt von der obersten Master-Ebene, je Eintrag rs5/rs20/rs60/trend.
  U2 Fehlende/ungueltige Quellen: fehlender Teilblock -> None, fehlendes Feld -> None,
     sectorRS-Eintrag, der kein dict ist, wird ausgelassen; master bleibt unveraendert.
  U3 Fehlerisolierung: wirft der Block-Bau, liefert generate_daily_snapshot weiter ok=True,
     Briefing, Gates und marketContext; tearsheet = {"version": 1, "_error": "..."}.
  U4 INVARIANZ gegen BASE_REF (Vorgaenger v5.50.0): Prompt, strategyGates, marketContext und
     alle uebrigen Rueckgabefelder sind identisch; neu ist nur der Schluessel "tearsheet".
     GEGENPROBE: der Rueckgabewert von BASE_REF hat keinen Schluessel "tearsheet".
  U5 ok=False (kein API-Schluessel): kein tearsheet-Block, Verhalten wie bisher.
  U6 Transport: nicht endliche Zahlen im Block werden von _json_safe zu None; das Ergebnis ist
     gueltiges JSON (allow_nan=False).
  U8 Ende-zu-Ende bis zur KV-Schreibstelle (REVIEW-04 Befund 1): Snapshot erzeugen, mit
     publish_daily_snapshot veroeffentlichen; geschrieben wird ueber das echte
     push_to_cloudflare_kv (nur requests.put gemockt, Zugangsdaten Dummy). In allen drei Rollen
     (canonical, late, rejected) traegt der geschriebene KV-Wert den Block unveraendert;
     ein NaN im Master kommt als null an; der Lese-Schluessel folgt dem kanonischen Stand.
  U9 Transportgrenze (REVIEW-04 Befund 2): ein nicht serialisierbarer Wert im Master fuehrt zu
     tearsheet._error; der Snapshot wird trotzdem vollstaendig geschrieben.
  U7 Aktive Kopie: der Block haengt an der zweiten (wirksamen) Definition von
     generate_daily_snapshot, die erste (tote) Kopie bleibt unberuehrt (#89).

Netzwerk: requests.get/post und der Makro-Kalender sind je Test gesperrt bzw. fest leer;
die Anthropic-API (urllib) ist gemockt. Keine Archiv-Snapshots noetig.
BASE_REF: Git-Referenz des Vorgaengerstands (Standard fb8a521, main mit v5.50.0).
Lauf: python3 tests/test_briefing_schritt3s.py   (oder pytest)
"""
import sys, os, json, copy, logging, subprocess, tempfile, importlib.util, ast, math

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
logging.disable(logging.CRITICAL)

import market_aggregator as ma

BASE_REF = os.environ.get("BASE_REF", "fb8a521")


def _no_network(*a, **k):
    raise AssertionError(f"ungemockter Netzwerkzugriff: {a[:1]}")


def _guard(mod):
    saved = (mod.requests.get, mod.requests.post, mod._mcm_load_macro_calendar)
    mod.requests.get = _no_network
    mod.requests.post = _no_network
    mod._mcm_load_macro_calendar = lambda *a, **k: []
    return saved


def _unguard(mod, saved):
    mod.requests.get, mod.requests.post, mod._mcm_load_macro_calendar = saved


_SAVED = {}


def _guard_install():
    _SAVED["ma"] = _guard(ma)


def _guard_restore():
    _unguard(ma, _SAVED.pop("ma"))


try:  # unter pytest: Sperre je Test dieses Moduls, danach Originalzustand
    import pytest

    @pytest.fixture(autouse=True)
    def _network_guard():
        _guard_install()
        yield
        _guard_restore()
except ImportError:
    pass


# Synthetischer Master (keine Tickernamen; Sektorschluessel sind Platzhalter)
def _master():
    return {
        "meta": {"generated": "2026-12-11T22:10:00Z", "last_trading_day": "2026-12-11",
                 "last_trading_day_source": "spy"},
        "masterShortlist_meta": {"regimeUsed": "BEAR_VOLATILE"},
        "market": {
            "vixTerm": {"vix": 23.25, "vix3m": 24.22, "spread": 0.97, "ratio": 0.96,
                        "ratio_3m_spot": 1.042, "structure": "CONTANGO", "signal": "ERHÖHT"},
            "pcr": {"pcr": 1.11, "date": "proxy", "signal": "ÜBERVERKAUFT", "source": "vix_proxy",
                    "proxy": True, "components": {"x": 1}},
            "dixGex": {"dix": 43.67, "gex": 1.066, "date": "2026-12-11", "source": "squeezemetrics",
                       "proxy": False, "history": {"x": [1, 2]}, "dixEtfBasket": 54.81,
                       "dixEtfBasketSource": "finra_regsho_csv", "dixEtfBasketSize": 4,
                       "dixEtfBasketDate": "2026-12-11", "dixEtfBasketPerTicker": {"A": {}}},
            "iosMarket": {"iosMarketScore": 49, "iosMarketRating": "NO",
                          "iosMarketDecision": "DEFENSIV", "iosMarketMode": "DEFENSIV",
                          "iosMarketTrend": 15, "iosMarketBreadth": 20, "iosMarketRisk": 4,
                          "iosMarketMom": 7, "iosMarketRotation": 3, "iosMarketDiags": {},
                          "details": {"y": True}},
            "distributionDays": {"dd_spy": 8, "dd_qqq": 8, "dd_max": 8, "dd_score": 33,
                                 "dd_alert": True, "dd_severity": "Danger", "dd_lookback": 25},
            "fearGreed": {"score": 30, "rating": "fear"},
            "zscores": {"vvix": {"zscore": 0.4, "current": 106.25},
                        "skew": {"percentile": 70, "current": 140.92}},
        },
        "sectorRS": {
            "SEC_A": {"sym": "SEC_A", "price": 10.0, "rs5": 0.18, "rs20": -3.34, "rs60": -9.63,
                      "ret5": -2.95, "trend": "steigend", "inflow": True},
            "SEC_B": {"sym": "SEC_B", "rs5": -1.0, "trend": "fallend"},
            "SEC_BAD": "kein dict",
        },
    }


def _call(mod, master, key="test-dummy"):
    """generate_daily_snapshot mit gemockter Anthropic-API; (Rueckgabe, Prompt)."""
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
    if key is None:
        os.environ.pop("ANTHROPIC_API_KEY", None)
    else:
        os.environ["ANTHROPIC_API_KEY"] = key
    try:
        res = mod.generate_daily_snapshot(copy.deepcopy(master))
    finally:
        ur.urlopen = old_open
        if old_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_key
    msgs = captured.get("body", {}).get("messages", [])
    prompt = "\n".join(m["content"] if isinstance(m["content"], str)
                       else "".join(c.get("text", "") for c in m["content"]) for m in msgs)
    return res, prompt


_BASE = {}


def _base_module():
    if "mod" in _BASE:
        return _BASE["mod"]
    src = subprocess.run(["git", "-C", HERE, "show", f"{BASE_REF}:market_aggregator.py"],
                         capture_output=True, text=True, check=True).stdout
    d = tempfile.mkdtemp(prefix="base3s_")
    p = os.path.join(d, "market_aggregator_base3s.py")
    open(p, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location("market_aggregator_base3s", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _BASE["mod"] = mod
    return mod


# ── U1 ───────────────────────────────────────────────────────────────────────
def test_u1_projection():
    m = _master()
    b = ma.build_tearsheet_block(m)
    assert b["version"] == ma.TEARSHEET_BLOCK_VERSION == 1
    for name, (key, fields) in ma._TEARSHEET_FIELDS.items():
        assert set(b[name].keys()) == set(fields), name
        for f in fields:
            assert b[name][f] == m["market"][key].get(f), (name, f)
    # nur vereinbarte Felder, keine Verlaeufe/Detailobjekte
    assert "history" not in b["dixGex"] and "dixEtfBasketPerTicker" not in b["dixGex"]
    assert "components" not in b["pcr"] and "details" not in b["iosMarket"]
    assert b["dixGex"]["dixSource"] is None          # Feld vorhanden, Quelle hat es nicht
    assert b["sectorRS"]["SEC_A"] == {"rs5": 0.18, "rs20": -3.34, "rs60": -9.63, "trend": "steigend"}
    assert set(b) == {"version", "sectorRS"} | set(ma._TEARSHEET_FIELDS)


# ── U2 ───────────────────────────────────────────────────────────────────────
def test_u2_missing_sources():
    m = _master()
    before = copy.deepcopy(m)
    del m["market"]["iosMarket"]
    m["market"]["vixTerm"] = "kaputt"
    m["market"]["pcr"] = {"pcr": 1.0}
    b = ma.build_tearsheet_block(m)
    assert b["iosMarket"] is None and b["vixTerm"] is None
    assert b["pcr"] == {"pcr": 1.0, "source": None, "proxy": None, "signal": None, "date": None}
    assert "SEC_BAD" not in b["sectorRS"]
    assert b["sectorRS"]["SEC_B"] == {"rs5": -1.0, "rs20": None, "rs60": None, "trend": "fallend"}
    # der Block-Bau veraendert den Master nicht
    m2 = _master()
    snap = copy.deepcopy(m2)
    ma.build_tearsheet_block(m2)
    assert m2 == snap == before
    # gar kein market / sectorRS
    b0 = ma.build_tearsheet_block({})
    assert b0["sectorRS"] is None and all(b0[n] is None for n in ma._TEARSHEET_FIELDS)


# ── U3 ───────────────────────────────────────────────────────────────────────
def test_u3_error_isolation():
    orig = ma.build_tearsheet_block

    def _boom(master):
        raise RuntimeError("absichtlicher Testfehler")

    ma.build_tearsheet_block = _boom
    try:
        res, prompt = _call(ma, _master())
    finally:
        ma.build_tearsheet_block = orig
    assert res["ok"] is True and res["briefing"] == "TEST"
    assert isinstance(res["strategyGates"], dict) and isinstance(res["marketContext"], dict)
    assert res["tearsheet"]["version"] == 1
    assert "absichtlicher Testfehler" in res["tearsheet"]["_error"]
    assert prompt  # Prompt wurde trotzdem gebaut und gesendet


# ── U4 ───────────────────────────────────────────────────────────────────────
def test_u4_invariance_vs_base():
    base = _base_module()
    saved = _guard(base)
    try:
        r_base, p_base = _call(base, _master())
    finally:
        _unguard(base, saved)
    r_new, p_new = _call(ma, _master())
    assert r_base["ok"] is True and r_new["ok"] is True
    # GEGENPROBE: der Vorgaenger kennt den Block nicht
    assert "tearsheet" not in r_base
    assert "tearsheet" in r_new and "_error" not in r_new["tearsheet"]
    assert len(p_base) > 500 and "Berechnete Gates" in p_base   # echter Prompt, kein Leerlauf
    assert p_new == p_base, "Prompt hat sich geaendert"
    rest_new = {k: v for k, v in r_new.items() if k != "tearsheet"}
    assert json.dumps(rest_new, sort_keys=True, default=str) == json.dumps(r_base, sort_keys=True, default=str)


# ── U5 ───────────────────────────────────────────────────────────────────────
def test_u5_no_key_no_block():
    res, prompt = _call(ma, _master(), key=None)
    assert res["ok"] is False and "tearsheet" not in res
    assert prompt == ""


# ── U6 ───────────────────────────────────────────────────────────────────────
def test_u6_transport_non_finite():
    m = _master()
    m["market"]["iosMarket"]["iosMarketScore"] = float("nan")
    m["market"]["vixTerm"]["vix"] = float("inf")
    safe = ma._json_safe(ma.build_tearsheet_block(m))
    assert safe["iosMarket"]["iosMarketScore"] is None and safe["vixTerm"]["vix"] is None
    json.dumps(safe, allow_nan=False)  # wirft bei NaN/Infinity


# ── U8/U9: Veroeffentlichung ueber das echte push_to_cloudflare_kv ─────────────
def _pub_master(gen, ltd="2026-12-11", flags=()):
    m = _master()
    m["meta"].update({"generated": gen, "last_trading_day": ltd, "last_trading_day_source": "spy",
                      "data_integrity": {"schema": "data_integrity/1", "flags": list(flags),
                                         "lastRowIncomplete": {"spy": False}}})
    m["tickers"] = [{"sym": "SPY", "_lastCloseDate": ltd, "_lastRowIncomplete": False}]
    return m


class _PutKV:
    """Faengt requests.put von push_to_cloudflare_kv ab; liest aus demselben Speicher."""
    def __init__(self):
        self.d = {}

    def put(self, url, headers=None, data=None, timeout=None):
        key = url.rsplit("/values/", 1)[1]
        self.d[key] = data.decode("utf-8")

        class _R:
            status_code = 200
            text = "{}"
        return _R()

    def read(self, key):
        return ("ok", json.loads(self.d[key])) if key in self.d else ("missing", None)


def _publish_e2e(kv, master):
    res, _ = _call(ma, master)
    old_put = ma.requests.put
    env = {k: os.environ.get(k) for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN", "CF_KV_NS_ID")}
    ma.requests.put = kv.put
    os.environ.update({"CF_ACCOUNT_ID": "x", "CF_API_TOKEN": "dummy", "CF_KV_NS_ID": "y"})
    try:
        pub = ma.publish_daily_snapshot(res, master, kv_read=kv.read)  # Schreiben: Standardweg
    finally:
        ma.requests.put = old_put
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return res, pub


def test_u8_end_to_end_publish():
    kv = _PutKV()
    m1 = _pub_master("2026-12-11T22:05:00Z")
    m1["market"]["iosMarket"]["iosMarketScore"] = float("nan")
    res, pub = _publish_e2e(kv, m1)
    assert pub["role"] == "canonical" and pub["written"]
    expect = json.loads(json.dumps(ma._json_safe(ma.build_tearsheet_block(m1))))
    canon = json.loads(kv.d["daily_market_snapshot:2026-12-11"])
    assert canon["tearsheet"] == expect and canon["tearsheet"]["iosMarket"]["iosMarketScore"] is None
    assert canon["briefingMeta"]["role"] == "canonical"
    assert json.loads(kv.d["daily_market_snapshot"])["tearsheet"] == expect   # Lese-Schluessel
    # spaeterer Lauf -> late, mit eigenem Block
    m2 = _pub_master("2026-12-12T11:46:00Z")
    m2["market"]["vixTerm"]["vix"] = 30.0
    _, pub2 = _publish_e2e(kv, m2)
    assert pub2["role"] == "late"
    late = json.loads(kv.d[pub2["key"]])
    assert late["tearsheet"]["vixTerm"]["vix"] == 30.0
    assert json.loads(kv.d["daily_market_snapshot:2026-12-11"]) == canon      # kanonisch unveraendert
    # unzulaessiger Lauf (Integritaets-Flag) -> rejected, Block ebenfalls mitgefuehrt
    m3 = _pub_master("2026-12-12T12:00:00Z", flags=("spy_stale",))
    _, pub3 = _publish_e2e(kv, m3)
    assert pub3["role"] == "rejected"
    rej = json.loads(kv.d[pub3["key"]])
    assert rej["tearsheet"]["version"] == 1 and "_error" not in rej["tearsheet"]


def test_u9_transport_boundary():
    kv = _PutKV()
    m = _pub_master("2026-12-11T22:05:00Z")
    m["market"]["pcr"]["signal"] = object()          # nicht als JSON darstellbar
    res, pub = _publish_e2e(kv, m)
    assert res["ok"] is True and "_error" in res["tearsheet"]
    assert pub["role"] == "canonical" and pub["written"]
    canon = json.loads(kv.d["daily_market_snapshot:2026-12-11"])
    assert canon["briefing"] == "TEST" and "_error" in canon["tearsheet"]
    assert isinstance(canon["strategyGates"], dict)


# ── U7 ───────────────────────────────────────────────────────────────────────
def test_u7_active_copy():
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    defs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "generate_daily_snapshot"]
    assert len(defs) == 2
    seg = [ast.get_source_segment(src, d) for d in defs]
    assert "_tearsheet_block_safe(master)" not in seg[0]
    assert "_tearsheet_block_safe(master)" in seg[1]
    assert ma.generate_daily_snapshot.__code__.co_firstlineno == defs[1].lineno


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        _guard_install()
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}: {e!r}")
        finally:
            _guard_restore()
    print(f"{len(tests) - failed}/{len(tests)} bestanden")
    sys.exit(1 if failed else 0)
