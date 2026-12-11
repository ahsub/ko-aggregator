#!/usr/bin/env python3
"""
test_briefing_schritt1.py — Morning Briefing Schritt 1 (Aggregator v5.49.0)
=========================================================================
uiq-tracker #109 (Prompt-Formatierung B5/B8/B12), #114 (DIX ETF-Korb veraltet),
#88 (HY-Signal relativ). Quelle der Befunde: Muse-Zwischenbilanz 11.12.2026.

Geprueft (positive UND negative Faelle, Gegenprobe gegen den Vorgaengerstand):
  T1  FINRA-Kopfzeile: Spalten per Name (auch mit BOM, Tab, Leerzeichen); unbekannt -> None.
      Datei mit CRLF und BOM wird gelesen.
  T2  fetch_finra_dix_csv mit FINRA-Layout (Date|Symbol|..., Trailer = Anzahl): ok, Korb 4/4,
      DIX = Summe/Summe, Datum aus der Datei. GEGENPROBE: Fassung BASE_REF liefert ok=False.
  T2b Datei-Integritaet (REVIEW-01/02): Korb 1/4 und 3/4, Trailer fehlt/abweichend, uneinheitliches
      Datum, Datum != Dateiname, Zahlenformat, nan/inf/negativ/Short > Total -> jeweils Fehler.
  T3  Trailer 0 (Tag ohne Daten) -> Vortag wird genommen; alle 404 -> ok=False mit Liste;
      fehlerhafte neueste Datei -> ok=False ohne Rueckgriff auf aeltere Datei.
  T4  Aktualitaet in NYSE-Handelstagen (Feiertage, Wochenende, Jahreswechsel 2026/27,
      Liste abgelaufen), Altersgrenze im Aggregat, Stale-Felder; ohne/unlesbares/kuenftiges Datum.
  T5  Prompt-Zeile DIX: mit Datenstand und Korbgroesse; sonst immer n/v-Zeile (mit Grund/Datum).
  T6  HY: "signal" bleibt Niveau-Regel; "signal_relative" = Z-Regel des Client-MCM.
  T7  Prompt-Zeilen HY / Net Liquidity: keine Dict-Dumps, None -> n/v, beide HY-Signale benannt.
  T7b VVIX/SKEW-Label: immer gesetzt (auch ohne Rohwert), mit Einheit, Z-Score/Perzentil benannt.
  T8  Termstruktur: Baender identisch mit classify_regime_v2 (Gitter 0,90..1,15), Lage VIX/VIX3M.
  T9  INVARIANZ (Runde 2): build_server_market_context + calc_server_strategy_gates liefern auf
      allen Archiv-Snapshots dieselben Faktorwerte, Signale, Summary und Gates wie BASE_REF;
      neu sind nur die Labels von vvix/skew.
  T10 Prompt Ende-zu-Ende (API gemockt) auf Archiv-Snapshots: keine Dict-Dumps, keine
      "vvix: <zahl>"/"skew: <zahl>"-Zeilen, Termstruktur-Zeile, Gates-Zeile wie BASE_REF.
      GEGENPROBE: der Prompt von BASE_REF enthaelt die Fehler (Dict-Dump, "vvix: ").
  T11 Aktive Kopie: generate_daily_snapshot ist die zweite Definition (die geaenderte).
  T12 fetch_finra_dix (OAuth, nicht mehr im Ablauf; gemockt): Korb 3/4 -> ok=False; 4/4 -> ok;
      nan/inf/negativ/Short > Total -> ok=False; Pagination mit aelterem Datum auf Seite 0 und
      neuestem Datum verteilt auf Seite 0/1 bricht nicht zu frueh ab (REVIEW-03).
  T13 Gesamtablauf _assemble_finra_dix (REVIEW-02/03): CSV ok; CSV fehlerhaft -> n/v mit Grund,
      KEIN OAuth-Aufruf (Netzwerksperre); CSV veraltet -> n/v; CSV-Ausnahme -> n/v;
      dix-Ersatz nur bei leerem "dix", gekennzeichnet "_fallback".
  T14 Prompt: ein FINRA-Ersatzwert in "dix" erscheint nicht als "DIX (SqueezeMetrics ...)", auch
      nicht bei source="squeezemetrics" mit _fallback; ein echter SqueezeMetrics-Wert schon.
      Keine Bezeichnung "Echter DIX"/"(echt)" im FINRA-Code.

Netzwerk: requests.get ist fuer alle Tests durch eine Sperre ersetzt (jeder ungemockte Abruf
-> Fehler); der Makro-Kalender ist in T9/T10 durch eine feste leere Liste ersetzt.
Archiv-Snapshots: Umgebungsvariable SNAPSHOT_DIR (Dateien *.json.gz aus uiq-archive
data/snapshots/); SNAPSHOT_EXPECT = erwartete Anzahl (Abweichung -> Fehler). Ohne SNAPSHOT_DIR
werden T9/T10 als SKIP gemeldet und NICHT als bestanden gezaehlt.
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

SNAPSHOT_EXPECT = os.environ.get("SNAPSHOT_EXPECT", "")


class Skip(Exception):
    pass


def _skip(msg):
    if "PYTEST_CURRENT_TEST" in os.environ:   # unter pytest: echter Skip
        import pytest
        pytest.skip(msg)
    raise Skip(msg)


def _no_network(*a, **k):
    raise AssertionError(f"ungemockter Netzwerkzugriff: {a[:1]}")


_ORIG = (ma.requests.get, ma.requests.post, ma._mcm_load_macro_calendar)


def _guard_install():
    ma.requests.get = _no_network
    ma.requests.post = _no_network
    ma._mcm_load_macro_calendar = lambda *a, **k: []


def _guard_restore():
    ma.requests.get, ma.requests.post, ma._mcm_load_macro_calendar = _ORIG


try:  # unter pytest: Sperre je Test dieses Moduls, danach Originalzustand
    import pytest

    @pytest.fixture(autouse=True)
    def _network_guard():
        _guard_install()
        yield
        _guard_restore()
except ImportError:
    pass

FINRA_HEADER = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market"
def _finra_file(date, rows, trailer=None):
    """FINRA-Tagesdatei: Kopfzeile, Datensaetze, Trailer (Standard = Anzahl)."""
    body = [FINRA_HEADER] + [f"{d or date}|{sym}|{sh}|0|{tot}|B,Q,N" for (sym, sh, tot, d) in rows]
    t = str(len(rows)) if trailer is None else trailer
    if t != "":
        body.append(t)
    return "\n".join(body) + "\n"


ROWS_OK = [("AAPL", 1000, 3000, None), ("DIA", 200, 500, None), ("IWM", 3000, 6000, None),
           ("QQQ", 5000, 9000, None), ("SPY", 8000, 14000, None), ("ZZZZ", 1, 2, None)]


# ── Hilfen ────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


def _with_get(mock, fn):
    ma.requests.get = mock
    try:
        return fn()
    finally:
        ma.requests.get = _no_network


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
        _skip("SNAPSHOT_DIR nicht gesetzt")
    out = []
    for f in sorted(glob.glob(os.path.join(SNAPSHOT_DIR, "*.json.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            out.append((os.path.basename(f), json.load(fh)))
    assert out, f"keine Snapshots in {SNAPSHOT_DIR}"
    if SNAPSHOT_EXPECT:
        assert len(out) == int(SNAPSHOT_EXPECT), (len(out), SNAPSHOT_EXPECT)
    print(f"    ({len(out)} Snapshots: {', '.join(n for n, _ in out)})")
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
    assert ma._finra_csv_columns("\ufeffDate|Symbol|Short Volume|ShortExemptVolume|Total\tVolume|Market") == (1, 2, 4, 0)
    assert ma._finra_csv_columns("foo|bar") is None
    crlf = "\ufeff" + _finra_file("20261210", ROWS_OK).replace("\n", "\r\n")
    assert ma._parse_finra_cnms(crlf, ma.DIX_ETF_BASKET, "20261210")["status"] == "ok"
    assert ma._finra_csv_columns("") is None


# ── T2 ───────────────────────────────────────────────────────────────────────
def _yesterday_key(days=1):
    from datetime import timedelta
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y%m%d")


def test_t2_finra_csv_parses_layout_and_base_fails():
    y = _yesterday_key()
    # > 500 Zeichen wie echte Dateien (die BASE_REF-Fassung verlangt das fuer den Download)
    filler = [(f"F{chr(65 + i // 26)}{chr(65 + i % 26)}", 1, 3, None) for i in range(40)]
    files = {y: _finra_file(y, ROWS_OK + filler)}
    assert len(files[y]) > 500
    r = _with_get(_mock_get_factory(files), lambda: ma.fetch_finra_dix_csv(ma.DIX_ETF_BASKET))
    base_fn, base_ns = _base_function("fetch_finra_dix_csv")
    r_base = _with_get(_mock_get_factory(files), lambda: base_fn(["SPY", "QQQ", "IWM", "DIA"]))
    assert r["ok"] is True, r
    assert r["basketSize"] == 4 and r["basket"] == ["DIA", "IWM", "QQQ", "SPY"]
    exp = round((200 + 3000 + 5000 + 8000) / (500 + 6000 + 9000 + 14000) * 100, 2)
    assert r["dix"] == exp, (r["dix"], exp)
    assert r["date"] == f"{y[:4]}-{y[4:6]}-{y[6:]}"
    assert r["source"] == "finra_regsho_csv" and r["proxy"] is True
    assert "volumengewichtet" in r["methodology"] and "dollar" not in r["methodology"].lower()
    # Gegenprobe: Vorgaengerstand erkennt keine Zeile
    assert r_base["ok"] is False and "Keine Universum-Ticker" in r_base["reason"], r_base


def test_t2b_finra_file_integrity():
    d = "20261210"
    P = lambda txt: ma._parse_finra_cnms(txt, ma.DIX_ETF_BASKET, d)
    assert P(_finra_file(d, ROWS_OK))["status"] == "ok"
    only_spy = [r for r in ROWS_OK if r[0] in ("SPY", "AAPL")]
    r = P(_finra_file(d, only_spy))
    assert r["status"] == "error" and "Korb unvollstaendig" in r["reason"] and "QQQ" in r["reason"]
    three = [r for r in ROWS_OK if r[0] != "DIA"]
    r = P(_finra_file(d, three))
    assert r["status"] == "error" and "['DIA']" in r["reason"]
    r = P(_finra_file(d, ROWS_OK, trailer=""))           # Trailer fehlt
    assert r["status"] == "error" and "Trailer" in r["reason"]
    r = P(_finra_file(d, ROWS_OK, trailer="99"))         # Trailer abweichend (abgeschnitten)
    assert r["status"] == "error" and "unvollstaendig" in r["reason"]
    r = P(_finra_file(d, ROWS_OK[:-1] + [("ZZZZ", 1, 2, "20261209")]))   # uneinheitliches Datum
    assert r["status"] == "error" and "Datum" in r["reason"]
    r = ma._parse_finra_cnms(_finra_file(d, ROWS_OK), ma.DIX_ETF_BASKET, "20261211")  # != Dateiname
    assert r["status"] == "error" and "Datum" in r["reason"]
    r = P(_finra_file(d, [("SPY", "x", 1, None)] + ROWS_OK[1:5]))
    assert r["status"] == "error" and "Zahlenformat" in r["reason"]
    for bad in (("SPY", "nan", 14000), ("SPY", 8000, "inf"), ("SPY", -1, 14000), ("SPY", 15000, 14000)):
        rows = [(bad[0], bad[1], bad[2], None)] + [r for r in ROWS_OK if r[0] != "SPY"]
        r = P(_finra_file(d, rows))
        assert r["status"] == "error" and "ungueltig" in r["reason"], (bad, r)
    r = P("Symbol|Foo\n0\n")
    assert r["status"] == "error" and "Kopfzeile" in r["reason"]
    assert P(_finra_file(d, []))["status"] == "empty"      # Kopfzeile + Trailer 0


# ── T3 ───────────────────────────────────────────────────────────────────────
def test_t3_finra_csv_holiday_and_failures():
    y1, y2 = _yesterday_key(1), _yesterday_key(2)
    # gestern Tag ohne Daten (Trailer 0) -> vorgestern
    files = {y1: _finra_file(y1, []), y2: _finra_file(y2, ROWS_OK)}
    r = _with_get(_mock_get_factory(files), lambda: ma.fetch_finra_dix_csv())
    assert r["ok"] is True and r["date"] == f"{y2[:4]}-{y2[4:6]}-{y2[6:]}", r
    # alle 404
    r = _with_get(_mock_get_factory({}), lambda: ma.fetch_finra_dix_csv())
    assert r["ok"] is False and "nicht verfügbar" in r["reason"] and "HTTP 404" in r["reason"]
    # neueste Datei fehlerhaft -> ok=False, kein Rueckgriff auf vorgestern
    files = {y1: _finra_file(y1, ROWS_OK, trailer="3"), y2: _finra_file(y2, ROWS_OK)}
    r = _with_get(_mock_get_factory(files), lambda: ma.fetch_finra_dix_csv())
    assert r["ok"] is False and y1 in r["reason"] and "unvollstaendig" in r["reason"], r


# ── T4 ───────────────────────────────────────────────────────────────────────
def _utc(y, m, d, h=4, mi=15):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


def test_t4_staleness_trading_days():
    S = ma._dix_etf_staleness
    assert ma.DIX_ETF_MAX_MISSED_SESSIONS == 1
    fri = _utc(2026, 12, 11)
    assert S("2026-12-10", fri) == (0, None)
    assert S("2026-12-09", fri) == (1, None)                     # eine Sitzung verpasst: toleriert
    assert S("2026-12-08", fri)[1].startswith("veraltet")       # zwei verpasst
    assert S("2026-01-06", fri)[1].startswith("veraltet")       # Fall vom 11.12.2026
    assert S("2026-12-11", fri) == (0, None)                    # gleicher Tag (Abendlauf)
    assert S("2026-12-11", _utc(2026, 12, 14)) == (0, None)     # Mo frueh, Freitagsdatei
    assert S("2026-11-25", _utc(2026, 11, 27)) == (0, None)     # Thanksgiving dazwischen
    assert S("2026-12-24", _utc(2026, 12, 28)) == (0, None)     # Weihnachten + Wochenende
    assert S("2026-12-31", _utc(2027, 1, 4)) == (0, None)       # Jahreswechsel, 01.01.2027 Fr
    assert S("2026-12-30", _utc(2027, 1, 4)) == (1, None)
    assert S("2026-12-29", _utc(2027, 1, 4))[1].startswith("veraltet")
    assert S("2028-12-22", _utc(2028, 12, 26))[0] == 0         # 25.12.2028 Feiertag (Mo)
    # nach Ablauf der Liste zaehlt jeder Werktag (25.12.2029 waere sonst Feiertag)
    assert S("2029-12-21", _utc(2029, 12, 26))[0] == 2
    for bad in (None, "", "12/10/2026"):
        assert S(bad, fri)[1] is not None, bad
    assert "Zukunft" in S("2026-12-12", fri)[1]


def test_t4b_age_guard():
    now = _utc(2026, 12, 11)
    fresh = {"ok": True, "dix": 55.1, "date": "2026-12-10", "source": "finra_regsho_csv"}
    dg = {}
    assert ma._dix_etf_age_guard(dict(fresh), dg, now) == fresh and dg == {}
    stale = {"ok": True, "dix": 57.38, "date": "2026-01-06", "source": "finra_regshodaily"}
    dg = {}
    r = ma._dix_etf_age_guard(dict(stale), dg, now)
    assert r["ok"] is False and r["reason"].startswith("veraltet")
    assert dg["dixEtfBasketStaleValue"] == 57.38 and dg["dixEtfBasketStaleDate"] == "2026-01-06"
    assert dg["dixEtfBasketStaleSource"] == "finra_regshodaily" and dg["dixEtfBasketStaleReason"]
    nok = {"ok": False, "reason": "x"}
    assert ma._dix_etf_age_guard(nok, {}, now) is nok


# ── T5 ───────────────────────────────────────────────────────────────────────
def test_t5_prompt_line_dix():
    l = ma._prompt_line_dix_etf({"dixEtfBasket": 55.1, "dixEtfBasketSource": "finra_regsho_csv",
                                 "dixEtfBasketDate": "2026-12-10", "dixEtfBasketSize": 4,
                                 "dixEtfBasketPerTicker": {k: {} for k in ("SPY", "QQQ", "IWM", "DIA")}})
    assert "Stand 2026-12-10" in l and "55.1%" in l and "DIA/IWM/QQQ/SPY" in l and "4 ETFs" in l
    assert "DIX-Proxy" in l and "Off-Exchange" in l
    l = ma._prompt_line_dix_etf({"dixEtfBasketStaleDate": "2026-01-06", "dixEtfBasketStaleValue": 57.38,
                                 "dixEtfBasketStaleReason": "veraltet (230 Handelstage seit 2026-01-06)"})
    assert "n/v" in l and "2026-01-06" in l and "57.38" not in l and "veraltet" in l
    l = ma._prompt_line_dix_etf({"dixEtfBasketUnavailableReason": "Korb unvollstaendig ['SPY']"})
    assert l.startswith("DIX (ETF-Korb): n/v") and "Korb unvollstaendig" in l
    assert ma._prompt_line_dix_etf({}).startswith("DIX (ETF-Korb): n/v")
    assert ma._prompt_line_dix_etf(None).startswith("DIX (ETF-Korb): n/v")


# ── T6 ───────────────────────────────────────────────────────────────────────
def test_t6_hy_signal():
    # Befund B5: 3,65 %, Z +2,69
    assert ma._hy_signal_level(3.65) == "normal"       # Niveau-Regel unveraendert
    assert ma._hy_signal_level(4.5) == "erhöht" and ma._hy_signal_level(5.2) == "STRESS"
    assert ma._hy_signal_relative(2.69) == "STRESS"
    assert ma._hy_signal_relative(1.5) == "STRESS" and ma._hy_signal_relative(1.4999) == "erhöht"
    assert ma._hy_signal_relative(0.5) == "erhöht" and ma._hy_signal_relative(0.4999) == "normal"
    assert ma._hy_signal_relative(None) is None
    assert not hasattr(ma, "_hy_signal_combined")      # kein kombiniertes Feld (REVIEW-01 Punkt 3)
    # Schwellen = Client-Registry ko-indicators.json hy_spread (risk zgte 1.5, caution zgte 0.5)
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    blk = src[src.index('result["hy_spread"] = {'):src.index('result["hy_spread"] = {') + 1500]
    assert '"signal":          _hy_signal_level(' in blk and '"signal_relative": _hy_signal_relative(z)' in blk


# ── T7 ───────────────────────────────────────────────────────────────────────
def test_t7_prompt_lines_hy_netliq():
    hy = {"label": "ICE BofA US High Yield Spread (%)", "current": 3.65, "date": "2026-12-09",
          "zscore": 2.69, "percentile": 98, "n_obs": 298, "signal": "normal",
          "signal_relative": "STRESS", "ok": True}
    l = ma._prompt_line_hy(hy)
    assert "{" not in l and "3.65 %" in l and "+2.69" in l and "Perzentil 98" in l
    assert "Stand 2026-12-09" in l
    assert "Niveau-Signal: normal; relative Lage (Z-Regel wie MCM): STRESS" in l
    l2 = ma._prompt_line_hy(dict(hy, percentile=None, signal_relative=None))
    assert "Perzentil n/v" in l2 and "None" not in l2 and "relative Lage" not in l2
    assert ma._prompt_line_hy({"ok": False}) == "HY-Spread: n/v"
    nl = {"current": 5872.9, "trend_4w": 82.2, "date": "2026-12-09", "signal": "EXPANDIEREND", "ok": True}
    l = ma._prompt_line_net_liquidity(nl)
    assert "{" not in l and "5872.9 Mrd USD" in l and "+82.2" in l and "EXPANDIEREND" in l
    assert "None" not in ma._prompt_line_net_liquidity(dict(nl, date=None, signal=None))
    assert ma._prompt_line_net_liquidity(None) == "Net Liquidity (Fed): n/v"


def test_t7b_vvix_skew_labels():
    l = ma._mcm_label_zp("VVIX", {"current": 115.52, "zscore": 1.86, "percentile": 94, "n_days": 178}, "Z-Score")
    assert l == "VVIX: 115.52 Indexpunkte (Z-Score +1.86, Perzentil 94, 178 Tage; Signal aus Z-Score)"
    l = ma._mcm_label_zp("SKEW", {"zscore": -0.81, "percentile": 21}, "Perzentil")   # ohne Rohwert
    assert l.startswith("SKEW: Indexstand n/v (Z-Score -0.81, Perzentil 21")
    ctx = ma.build_server_market_context({"market": {"zscores": {"vvix": {"zscore": 1.86, "percentile": 94}}}})
    assert ctx["factors"]["vvix"]["value"] == 1.86 and ctx["factors"]["vvix"]["label"].startswith("VVIX: Indexstand n/v")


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
            assert new["factors"]["vvix"]["label"].startswith(f"VVIX: {zs['vvix']['current']} Indexpunkte")
        if "skew" in new["factors"]:
            assert new["factors"]["skew"]["label"].startswith(f"SKEW: {zs['skew']['current']} Indexpunkte")


# ── T10 ──────────────────────────────────────────────────────────────────────
def test_t10_prompt_end_to_end():
    snaps = _snapshots()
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
        assert re.search(r"^(DIX-Proxy \(ETF-Korb|DIX \(ETF-Korb\): n/v)", p_new, re.M), name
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


# ── T12 ──────────────────────────────────────────────────────────────────────
class _JResp:
    def __init__(self, rows):
        self.status_code, self._rows, self.headers, self.text = 200, rows, {"Record-Total": str(len(rows))}, ""
    def json(self):
        return self._rows


def test_t12_oauth_function():
    def rows(syms, date="2026-12-10", sh=10, tot=20):
        return [{"securitiesInformationProcessorSymbolIdentifier": s, "shortParQuantity": sh,
                 "totalParQuantity": tot, "tradeReportDate": date} for s in syms]
    env_old = {k: os.environ.get(k) for k in ("FINRA_CLIENT_ID", "FINRA_CLIENT_SECRET")}
    tok_old, ps_old = ma._finra_get_token, None
    os.environ["FINRA_CLIENT_ID"] = os.environ["FINRA_CLIENT_SECRET"] = "test-dummy"
    ma._finra_get_token = lambda *a, **k: "dummy"
    ALL = ["SPY", "QQQ", "IWM", "DIA"]
    try:
        r3 = _with_get(lambda *a, **k: _JResp(rows(ALL[:3])), ma.fetch_finra_dix)
        r4 = _with_get(lambda *a, **k: _JResp(rows(ALL)), ma.fetch_finra_dix)
        bad = {}
        for sh, tot in (("nan", 20), (10, "inf"), (-1, 20), (30, 20)):
            rr = rows(ALL)
            rr[0]["shortParQuantity"], rr[0]["totalParQuantity"] = sh, tot
            bad[(sh, tot)] = _with_get(lambda *a, rr=rr, **k: _JResp(rr), ma.fetch_finra_dix)
        # Pagination: Seite 0 = alle 4 am 09.12. + SPY/QQQ am 10.12. (voll, 5000 Zeilen);
        # Seite 1 = IWM/DIA am 10.12. Alte Abbruchregel haette nach Seite 0 abgebrochen.
        filler = rows(["XXX"], "2026-12-09") * (5000 - 6)
        page0 = rows(ALL, "2026-12-09") + rows(["SPY", "QQQ"]) + filler
        page1 = rows(["IWM", "DIA"])
        calls = []
        def paged(url, params=None, **k):
            calls.append(params["offset"])
            return _JResp(page0 if params["offset"] == 0 else page1)
        rp = _with_get(paged, ma.fetch_finra_dix)
    finally:
        ma._finra_get_token = tok_old
        for k, v in env_old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert r3["ok"] is False and "Korb unvollstaendig" in r3["reason"], r3
    assert r4["ok"] is True and r4["basketSize"] == 4 and r4["proxy"] is True and r4["date"] == "2026-12-10", r4
    for k, v in bad.items():
        assert v["ok"] is False and ("ungueltig" in v["reason"] or "Zahlenformat" in v["reason"]), (k, v)
    assert calls == [0, 5000], calls
    assert rp["ok"] is True and rp["date"] == "2026-12-10" and rp["basketSize"] == 4, rp


# ── T13 ──────────────────────────────────────────────────────────────────────
def test_t13_assemble_flow():
    now = _utc(2026, 12, 11)
    csv_ok = {"ok": True, "dix": 55.0, "date": "2026-12-10", "source": "finra_regsho_csv",
              "basketSize": 4, "perTicker": {k: {} for k in ma.DIX_ETF_BASKET}, "methodology": "m"}
    csv_bad = {"ok": False, "reason": "FINRA CSV 20261210: Datei unvollstaendig: 3 Datensaetze, Trailer 99"}
    import inspect
    assert list(inspect.signature(ma._assemble_finra_dix).parameters) == ["dix_gex", "csv_fn", "now_utc"]
    # a) CSV ok
    dg = {"dix": 45.7, "source": "squeezemetrics"}
    r = ma._assemble_finra_dix(dg, lambda b: dict(csv_ok), now)
    assert r["dix"] == 55.0 and dg["dixEtfBasket"] == 55.0 and dg["dixEtfBasketSource"] == "finra_regsho_csv"
    assert "dixEtfBasketCsvReason" not in dg and dg["dix"] == 45.7
    # b) CSV fehlerhaft -> n/v, Grund sichtbar, kein OAuth (Netzwerksperre wuerde ausloesen)
    dg = {"dix": 45.7, "source": "squeezemetrics"}
    ma._assemble_finra_dix(dg, lambda b: dict(csv_bad), now)
    assert "dixEtfBasket" not in dg and "Trailer 99" in dg["dixEtfBasketCsvReason"]
    assert "Trailer 99" in dg["dixEtfBasketUnavailableReason"] and dg["dix"] == 45.7
    assert "Trailer 99" in ma._prompt_line_dix_etf(dg) and ma._prompt_line_dix_etf(dg).startswith("DIX (ETF-Korb): n/v")
    # c) CSV formal ok, aber veraltet -> n/v
    dg = {}
    ma._assemble_finra_dix(dg, lambda b: dict(csv_ok, date="2026-12-07"), now)
    assert "dixEtfBasket" not in dg and dg["dixEtfBasketStaleDate"] == "2026-12-07"
    assert dg["dixEtfBasketUnavailableReason"].startswith("veraltet")
    # d) CSV-Ausnahme -> n/v
    def boom(b):
        raise RuntimeError("kaputt")
    dg = {}
    ma._assemble_finra_dix(dg, boom, now)
    assert "dixEtfBasket" not in dg and "kaputt" in dg["dixEtfBasketCsvReason"]
    # e) dix leer -> Ersatz mit Kennzeichnung
    dg = {"dix": None, "source": "squeezemetrics_error"}
    ma._assemble_finra_dix(dg, lambda b: dict(csv_ok), now)
    assert dg["dix"] == 55.0 and dg["dixSource"] == "finra_regsho_csv_fallback"
    # f) Produktionsaufruf ohne OAuth
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    assert "_assemble_finra_dix(dix_gex, fetch_finra_dix_csv)" in src
    calls = [l for l in src.splitlines() if "fetch_finra_dix(" in l and not l.lstrip().startswith(("def ", "#"))]
    assert calls == [], calls   # keine Aufrufstelle des OAuth-Ersatzwegs mehr


# ── T14 ──────────────────────────────────────────────────────────────────────
def test_t14_prompt_dix_naming():
    base = {"meta": {"generated": "2026-12-11T04:15:00Z", "last_trading_day": "2026-12-10"},
            "market": {"vixTerm": {"vix": 20.0, "vix3m": 21.5}}}
    m_fb = copy.deepcopy(base)
    m_fb["market"]["dixGex"] = {"dix": 55.0, "dixSource": "finra_regsho_csv_fallback", "source": None,
                                "dixEtfBasket": 55.0, "dixEtfBasketSource": "finra_regsho_csv",
                                "dixEtfBasketDate": "2026-12-10", "dixEtfBasketSize": 4}
    p = _capture_prompt(ma.generate_daily_snapshot, m_fb)
    assert p and "DIX (SqueezeMetrics" not in p and "DIX-Proxy (ETF-Korb" in p
    m_fb2 = copy.deepcopy(m_fb)
    m_fb2["market"]["dixGex"]["source"] = "squeezemetrics"
    p = _capture_prompt(ma.generate_daily_snapshot, m_fb2)
    assert p and "DIX (SqueezeMetrics" not in p
    m_sq = copy.deepcopy(base)
    m_sq["market"]["dixGex"] = {"dix": 45.73, "source": "squeezemetrics", "gex": 1.2}
    p = _capture_prompt(ma.generate_daily_snapshot, m_sq)
    assert "DIX (SqueezeMetrics, SPY-marktweit): 45.73%" in p and "DIX (ETF-Korb): n/v" in p
    src = open(os.path.join(HERE, "market_aggregator.py"), encoding="utf-8").read()
    for fn in ("fetch_finra_dix", "fetch_finra_dix_csv", "_assemble_finra_dix", "_parse_finra_cnms"):
        i = src.index(f"\ndef {fn}(")
        body = src[i:src.index("\ndef ", i + 5)]
        assert "Echter DIX" not in body and "(echt)" not in body, fn


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_t")]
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
