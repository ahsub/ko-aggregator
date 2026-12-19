# -- DAILY MARKET SNAPSHOT (v1.0, 13.07.2026) ----------------------------------
# Serverseitiges Morning Briefing - laeuft im Aggregator (GHA, Owner-Kosten).
# Beta-Tester lesen KV-Key "daily_market_snapshot" - kein eigener Anthropic-Call.
# Architektur: Option A (SUITE.md, Sprints) - ein KV-Key, kein neuer Worker.


# ── CHECKLISTE: NEUES TICKER-FELD HINZUFÜGEN (07.09.2026) ────────────────────
# WICHTIG: ein neues Feld in process_ticker()s Rueckgabe-Dict erreicht NICHT
# automatisch den KI-Prompt. Es gibt (Stand 07.09.2026) SIEBEN unabhaengige,
# handgepflegte Feldlisten ueber zwei Dateien/Sprachen hinweg — jede davon
# muss beim Hinzufuegen eines neuen Feldes einzeln ergaenzt werden, sonst
# geht das Feld irgendwo auf dem Weg zum Modell verloren (genau DAS ist
# fuenfmal in Folge passiert: homeMarket, tightnessPct, sma150, rsRating,
# VCP-Felder, zuletzt ivpPercentile — jedes Mal an einer anderen der sieben
# Stellen). Bis ein struktureller Fix (Option B, zurueckgestellt bis das
# System sich stabil bewaehrt hat — s. /areas/uiq.md) diese sieben Listen
# durch eine einzige gemeinsame Quelle ersetzt, gilt diese Checkliste:
#
# market_aggregator.py (diese Datei):
#   1. scored.append({...})              — die eigentliche Quelle
#   2. top20()s _core-Liste              — generische Leaderboards
#   3. _rebuild_fundamental_lb()s _core  — dividend/value-Leaderboard
#
# axel-scanner/index.html:
#   4. kvDataToTickerData()              — Scanner-Tab-Live-Scan-Pfad
#   5. topResults.push() in openKiBriefing() — Scanner-Tab-KI-Briefing
#   6. buildParameterPool()              — gemeinsamer Pool-Builder
#   7. runAlphaLbKI()s tickerLines-Bauschleife — Alpha-Desk-eigener Pfad
#
# Bei jedem neuen Feld: alle sieben Stellen durchgehen, nicht nur die,
# die gerade im Fokus steht.
#
# AUSNAHME (18.09.2026): master["fairValueV2"] (s. compute_fair_value_v2()
# weiter unten) ist ABSICHTLICH NICHT Teil dieser Checkliste — es ist kein
# Feld auf results[]/scored[], sondern ein eigener, isolierter Top-Level-
# Key in master_market_data.json, bewusst außerhalb aller sieben Weiter-
# reichungsstellen gehalten (Fair-Value-Engine V2 ist PROVISIONAL/nicht
# kalibriert, s. docs/FAIR-VALUE-ENGINE-V2-SPEC-2026-09-17.md — darf noch
# in keinen Score/Leaderboard/Prompt/Digest einfließen).

# ── CHANGELOG-Ergänzung (14.09.2026, Teil 3) ──────────────────────────────────
# NEU: score_underlying_assignment_quality() — "Underlying Assignment
# Quality" (UAQ), UIQ Spec v1.2 §2.1. Eigenständiger Score, ob ein Titel bei
# tatsächlicher CSP-Zuteilung ein guter Übernahme-Kandidat wäre — getrennt
# vom bestehenden Premium-Score (score_options_csp()), der die Prämien-
# Attraktivität misst (dort ist hohe Vola gut, hier bewusst umgekehrt
# gewichtet). Ausschließlich Fundamental-/Bewertungs-/Regime-/Stabilitäts-
# felder, KEINE IV/IV-Rank-Daten. Neues Feld "sUaq" in scored.append() +
# beiden _core-Listen (analog §3). "csp_underlying" als neuer Key in der
# REGIME_FIT-Tabelle (§1.1), aktuell neutral (1.0).
#
# Contract Assignment Quality (CAQ, Kontrakt-Ebene: Strike/DTE/echte IV)
# BEWUSST NICHT implementiert (Axel+Reviewer-Entscheidung, 14.09.2026):
# UIQ hat keine echten Optionsketten-Daten (s. bereits bestehende
# Dokumentation bei calc_multileg_season(), "Stufe 2, wartet auf CapTrader").
# Eine CAQ auf Basis von hvp-Näherungen oder den KI-vorgeschlagenen Feldern
# (strikeSuggestion/dte/deltaTarget, s. KI_SENSITIVE_OPTIONS_LEGACY) wäre
# Scheingenauigkeit. Wird nachgezogen, sobald echte Optionsketten-Daten
# verfügbar sind — UAQ bleibt dann unverändert bestehen (kontrakt-
# unabhängig), CAQ ergänzt als zweite, separate Ebene.

# ── CHANGELOG-Ergänzung (14.09.2026, Teil 2) ──────────────────────────────────
# NEU: "sectors"/"sectorTagVersion" in scored.append() UND top20()s/_rebuild_
# fundamental_lb()s _core-Liste ergaenzt (UIQ Spec v1.2, §3) — dieselbe
# Kategorie Luecke wie bei homeMarket/tightnessPct/sma150/rsRating (s.
# Checkliste am Dateianfang): process_ticker()s Rueckgabe-Dict hatte
# "sectors" (aus SECTOR_WATCHLISTS/TICKER_SECTOR_TAG) schon immer, erreichte
# aber weder scored[] noch die Leaderboards. Zusaetzlich neue Konstante
# SECTOR_WATCHLISTS_VERSION ("4.7") als echtes, abfragbares Versionsfeld
# ("sectorTagVersion" pro Ticker) statt der bisherigen rein informellen
# Datums-Kommentare bei SECTOR_WATCHLISTS. Bewusst KEINE neue Cluster-
# Taxonomie (z.B. ein einzelnes "AI_INFRASTRUCTURE"-Label) eingefuehrt —
# die vorhandene Multi-Tag-Liste (ein Ticker kann mehreren Sektoren
# angehoeren, z.B. NVDA: AI_TECH+SEMIS+ROBOTICS+PICKS_SHOVELS) deckt den in
# der Spec beschriebenen Anwendungsfall bereits ab, eine erzwungene
# Einzelkategorie waere zusaetzliche Komplexitaet ohne Informationsgewinn.

# ── CHANGELOG-Ergänzung (14.09.2026) ─────────────────────────────────────────
# NEU: REGIME_FIT-Tabelle + regime_fit()-Helper (UIQ Spec v1.2, §1.1) —
# build_leaderboards()s is_bull-Zweig behandelte BULL_QUIET und BULL_FRAGILE
# bisher identisch (beide matchen den "is_bull"-Substring-Match), obwohl
# BULL_FRAGILE als Regime-Label bereits seit classify_regime_v2() existiert
# und bei score_options_collar() schon differenziert genutzt wird — Fund
# waehrend Verifikation einer Reviewer-Spec 13./14.09.2026. Jetzt:
# masterScore = BaseScore * regime_fit(regime, strategy) statt einer harten
# Ausschlussregel. WICHTIG: alle Werte in REGIME_FIT stehen aktuell auf 1.0
# (neutral) — echte Kalibrierung (welche Strategie in BULL_FRAGILE tat-
# saechlich ueber-/unterperformt) ist eine Backtest-Frage (ahsub/regime-test),
# keine Annahme ohne empirische Grundlage. Verhalten heute nachweislich
# identisch zu vorher (x * 1.0 == x), nur die Struktur fuer eine spaetere
# Kalibrierung ist jetzt vorhanden. Siehe REGIME_FIT-Kommentar vor
# build_leaderboards() fuer Details.

# ── CHANGELOG-Ergänzung (07.09.2026) ─────────────────────────────────────────
# NEU: echte IV-Perzentil-Daten integriert (fetch_iv_percentile_data(), neue
# Felder ivpPercentile/ivpDays/ivpCurIv/ivpHv20/ivpHv50/ivpHv100). Quelle:
# github.com/ahsub/options-vol-data (Fork von github.com/lvg77/options-vol-data,
# dessen Original-Scraper seit 03.08.2025 defekt war — von Axel/Claude repariert
# und als eigener Fork betrieben, 06./07.09.2026). Liefert fuer ~5.400 Titel
# (inkl. ADRs) die implizite-Volatilitaets-Perzentil-Kennzahl "days_percentile"
# (z.B. "597/45%ile" = aktuelle IV hoeher als 45% der letzten 597 Tageswerte)
# — eine ECHTE IV-Perzentil-Kennzahl, im Unterschied zum bestehenden "hvp"-Feld
# (calc_hv_percentile(), Perzentil der HISTORISCHEN/realisierten Volatilitaet).
# Ergaenzung, kein Ersatz: hvp bleibt fuer alle Ticker aktiv, die die externe
# Quelle nicht abdeckt (kein 1:1-identisches Universum, z.B. SAP fehlt). Ein
# einziger Bulk-Fetch pro Aggregator-Lauf (analog zum RS-Rating-Stufe-2-Muster),
# nicht pro Ticker. Neue Felder durch alle drei bereits bekannten Ebenen
# durchgereicht (scored.append(), top20()s _core-Liste, _rebuild_fundamental_lb()s
# _core-Liste) — dieselben drei Stellen, die beim homeMarket/tightnessPct-Fund
# vom Vortag identifiziert wurden. Fetch-Fehler (Netzwerk, kaputte/leere CSV,
# unerwartetes Spaltenformat, verdaechtig wenige geparste Zeilen) brechen den
# Aggregator-Lauf NIEMALS ab — alle Ticker bekommen dann durchgaengig None fuer
# die neuen Felder, hvp bleibt ueberall als Fallback aktiv. Isoliert getestet
# (Parsing-Logik gegen synthetische Beispiele UND gegen den echten Live-Fork:
# 5.463 von 5.463 Zeilen fehlerfrei geparst, inkl. Nachbesserung fuer Waehrungs-/
# Index-Futures mit Dezimal-HV-Werten). NOCH OFFEN: ko-prompts.js-Guardrail-Texte
# (REASONING-GUARDRAILS und STRATEGIES.*.risikenText), die HVP bisher als reine
# Notloesung fuer implizite Volatilitaet rahmen, muessen an die neue Datenlage
# angepasst werden — separater naechster Schritt, noch nicht Teil dieses Fixes.

# ── CHANGELOG-Ergänzung (06.09.2026) ─────────────────────────────────────────
# NEU: Leaderboard-Datenpfad (build_leaderboards()) um homeMarket/tightnessPct
# ergaenzt — nachdem index.html v491 runAlphaLbKI() auf KoPrompts.get() (9-
# Punkte-Schema) umgestellt hatte, zeigte der erste dividend-Live-Test, dass
# diese Felder (und stillschweigend auch sma150/rsRating) trotz vorhandener
# Rohdaten in process_ticker() nie den KI-Prompt erreichten. ZWEI GETRENNTE
# LUECKEN gefunden: (1) scored.append() (Zeile ~5153) ist ein handverlesenes
# Dict, das homeMarket/tightnessPct/sma150/rsRating NIE aufnahm, obwohl
# top20()s _core-Liste (Zeile ~5228) sie laengst referenzierte — top20()
# bekam dadurch fuer diese vier Felder immer None, fuer ALLE 11 "generischen"
# Leaderboards (long_minervini, long_swing, long_mr, long_breakout,
# short_breakdown, short_fading, ko_long, options_csp, options_cc,
# vcp_setups). Betrifft insbesondere ko_longs Gap-/Overnight-Risiko-
# Guardrail (KO-5, homeMarket) und breakout/vcps Tightness-Kriterium
# (tightnessPct). (2) long_dividend/long_value werden nach dem Fundamental-
# Enrichment KOMPLETT NEU gebaut (_rebuild_fundamental_lb(), Zeile ~10347)
# mit einem noch kleineren, separaten Feldsatz — bisher NUR sym/score/price/
# grade/rsi + Fundamentaldaten, KEINE der generischen technischen Kern-
# Felder (ATR/MACD/OBV/HVP/EMA50/200/etc.) — live bestaetigt im ersten
# dividend-Test (06.09.2026): der Output enthielt ausschliesslich Fundamental-
# kennzahlen, obwohl STRATEGIES.dividend.focus in ko-prompts.js explizit
# technische Kriterien verlangt ("EMA200-Position, RSI nicht ueberhitzt").
# BEIDE Stellen jetzt auf dieselbe _core-Feldliste umgestellt, damit alle
# 14 Leaderboards gleich datenreich sind. Isoliert mit Python-Logiktests
# verifiziert (inkl. Edge-Case: fehlendes Feld im Rohdatensatz liefert None
# statt KeyError).

# ── CHANGELOG-Ergänzung (04.09.2026) ─────────────────────────────────────────
# NEU: process_ticker() liefert jetzt ein Feld "homeMarket" (US/DE/FR/NL/IT/
# CH/UK/DK/SE/AU), abgeleitet aus dem Ticker-Suffix via _derive_home_market().
# Hintergrund: KO-5-Guardrail ("Gap-/Overnight-Risiko bei US-Titeln",
# ko-prompts.js v2.22.4) verlangte vom Sprach-Modell, die US-Zugehoerigkeit
# eines Tickers selbst aus dem Symbol zu erschliessen (z.B. "DE" = Deere & Co.,
# NYSE, nicht zu verwechseln mit dem Laenderkuerzel Deutschland) — im ersten
# echten 9-Punkte-Live-Test (04.09.2026, KO-Trading, Kandidaten DE/SIRI/SLDE)
# ist genau das nicht zuverlaessig gelungen: KO-5 blieb im Output komplett aus,
# obwohl alle drei Kandidaten auf US-Boersen (NYSE/NASDAQ) handeln. Fix liefert
# die Handelsboerse jetzt als Fakt statt als Inferenz — analog zum bestehenden
# "sectors"-Feld (TICKER_SECTOR_TAG). Wichtig: massgeblich ist die HANDELSZEIT
# (Boerse), nicht der Firmensitz — die meisten "EU-Titel" im UIQ-Universum
# (EU_ADR_TICKERS, z.B. SAP, ASML, LVMUY, RIO, NVO) sind ADRs, die selbst auf
# NYSE/NASDAQ handeln und damit ebenfalls dem DE/US-Zeitzonen-Gap-Risiko
# unterliegen. Nur Titel mit explizitem Heimatboersen-Suffix (RHM.DE, BA.L,
# SAAB-B.ST, HO.PA, LDO.MI, ORG.AX) handeln tatsaechlich ausserhalb der
# US-Handelszeiten.

# ══════════════════════════════════════════════════════════════════════════
# MARKET CONTEXT MODULE (MCM) — Python-Port (14.07.2026)
# ══════════════════════════════════════════════════════════════════════════
# Portiert aus dem Frontend (ko-modules JS), damit generate_daily_snapshot()
# denselben market_context + dieselben Strategie-Gates nutzt wie der Client
# (axel-scanner v322/v323, ko-modules@b70ca70). Grund: Der Cache-First-Pfad
# im Frontend liest DIESES serverseitige Briefing — der MCM-Umbau im JS
# betrifft nur den seltenen Fallback-Pfad ohne KV-Cache-Hit. Ohne diesen
# Python-Port wäre der ganze MCM-Sprint für den Regelfall wirkungslos.
#
# VERSIONS-LOCK (kein automatischer Sync, manueller Abgleich nötig):
#   Diese Tabellen sind eine 1:1-Portierung von:
#   - ko-modules/ko-market-state.js v2.1 (STRATEGY-Regime-Tabellen,
#     CONTEXT_DOWNGRADE_RULES) — Commit b70ca70
#   - ko-modules/ko-indicators.json v2.1.0 (signalRules, Calendar-Faktoren)
#   Bei Änderungen an einer Seite MUSS die andere manuell nachgezogen werden.
#   Kein gemeinsames Build-Artefakt vorhanden (JS/Python-Sprachgrenze).

# ── signalRules: Schwellwerte -> 'ok'|'caution'|'risk' (1:1 aus ko-indicators.json) ──
_MCM_SIGNAL_RULES = {
    "vix":               [{"signal": "risk", "gte": 35}, {"signal": "caution", "gte": 25}, {"signal": "ok"}],
    "vvix":              [{"signal": "risk", "gte": 1.5}, {"signal": "caution", "gte": 0.8}, {"signal": "ok"}],
    "skew":              [{"signal": "caution", "gte": 80}, {"signal": "ok"}],
    "pcr":               [{"signal": "caution", "gte": 1.2}, {"signal": "caution", "lte": 0.7}, {"signal": "ok"}],
    "fear_greed":        [{"signal": "caution", "lte": 20}, {"signal": "caution", "gte": 80}, {"signal": "ok"}],
    "intermarket_score": [{"signal": "risk", "gte": 60}, {"signal": "caution", "gte": 40}, {"signal": "ok"}],
    "bull_indicator":    [{"signal": "caution", "lte": 35}, {"signal": "ok"}],
    "treasury_stress":   [{"signal": "risk", "gte": 60}, {"signal": "caution", "gte": 35}, {"signal": "ok"}],
    "ndx_breadth":       [{"signal": "risk", "lte": 35}, {"signal": "caution", "lte": 50}, {"signal": "ok"}],
    # net_liquidity: caution wenn 4W-Trend ≤ 0 (schrumpfend/stabil) — identisch zu
    # ko-indicators.json signalRules (trend4w_lte: 0). Wert = trend_4w in Mrd USD.
    "net_liquidity":     [{"signal": "caution", "lte": 0}, {"signal": "ok"}],
    # NEU (16.08.2026, MCM-Paritaet-Nachzug, Axel-Deep-Debug-Anfrage): 4 Faktoren,
    # die im Client (ko-indicators.json) schon lange registriert waren, aber nie
    # nach Python portiert wurden — dadurch im Server-Briefing (Normalfall,
    # KV-Cache-First) NIE erwaehnt, unabhaengig vom heutigen Fear&Greed-Fund.
    # Werte identisch zu den Client-Schwellen (zgte/gte in ko-indicators.json).
    "move_index":        [{"signal": "risk", "gte": 1.5}, {"signal": "caution", "gte": 0.8}, {"signal": "ok"}],
    "skew_vvix_div":      [{"signal": "caution", "gte": 1.5}, {"signal": "ok"}],
    # breadth_osc: McClellan-Oszillatorwert selbst (kein Z-Score) — negativ = Breite
    # bricht weg. Schwellen an SUITE.md-Backlog-#12-Signalstufen angelehnt
    # (SEHR_BEARISH < -50, BEARISH < -10).
    "breadth_osc":       [{"signal": "risk", "lte": -50}, {"signal": "caution", "lte": -10}, {"signal": "ok"}],
    # distribution_days: dd_max (hoehere von SPY/QQQ) — identisch zu den UI-
    # Severity-Schwellen (Watch>=4, Danger>=6).
    "distribution_days": [{"signal": "risk", "gte": 6}, {"signal": "caution", "gte": 4}, {"signal": "ok"}],
    # NEU (17.08.2026, Axel-Anfrage — Konjunktur-Indikatoren, "auf diesem Auge
    # bislang blind"). Schwellen s. Docstrings der jeweiligen fetch_fred_macro()-
    # Bloecke — Sahm-Rule 0.50 ist die offizielle akademische Trigger-Schwelle,
    # NFCI-Nullpunkt ist Chicago-Fed-eigene Interpretation, restliche Schwellen
    # sind bewusst weich formuliert (keine erfundene Praezision vortaeuschen).
    "nfci":              [{"signal": "risk", "gte": 0.5}, {"signal": "caution", "gte": 0}, {"signal": "ok"}],
    "core_cpi_yoy":      [{"signal": "caution", "gte": 3.0}, {"signal": "ok"}],
    "sahm_rule":         [{"signal": "risk", "gte": 0.5}, {"signal": "ok"}],
    # oecd_cli_score: -2 KONTRAKTION .. +2 EXPANSION (Quadranten-Score, s.
    # fetch_fred_macro()) — risk nur im eindeutigsten Kontraktions-Quadranten.
    "oecd_cli_score":    [{"signal": "risk", "lte": -2}, {"signal": "caution", "lt": 0}, {"signal": "ok"}],
    "heavy_truck_trend": [{"signal": "caution", "lte": -3}, {"signal": "ok"}],
}

# ── Calendar-Faktoren (identische Fenster-/Karenz-Parameter wie ko-indicators.json) ──
_MCM_CALENDAR_FACTORS = {
    "fed_window": {"event_type": "FOMC", "buffer_minutes": 15, "signal": "caution"},
    "nfp_window": {"event_type": "NFP",  "buffer_minutes": 10, "signal": "caution"},
    "cpi_window": {"event_type": "CPI",  "buffer_minutes": 10, "signal": "caution"},
}

# ── Regime-Basis-Gates (1:1 aus ko-market-state.js getStrategyGates(), gekürzt auf
#    Farbe+active — Notes/Labels bleiben Frontend-Domäne, Server braucht nur Ampel) ──
_MCM_REGIME_GATES = {
    "BULL_QUIET": {
        "action": "Trendfolge + CSP voll freigegeben",
        "strategies": {
            "momentum": "green", "breakout": "green", "swing": "green", "ko": "green",
            "csp_wheel": "green", "atmna": "green", "weekly_income": "green", "cc": "green",
            "value": "amber", "dividend": "amber", "meanrev": "red", "fading_short": "red",
        },
    },
    "BULL_FRAGILE": {
        "action": "Trendfolge mit engen Stops, CSP drosseln",
        "strategies": {
            "momentum": "amber", "swing": "amber", "csp_wheel": "amber", "weekly_income": "amber",
            "cc": "amber", "atmna": "amber", "value": "amber", "dividend": "green",
            "breakout": "red", "ko": "red", "meanrev": "red", "fading_short": "red",
        },
    },
    "STRESS_UNSTABLE": {
        "action": "Positionen absichern · Fading-Short prüfen · Defensive CSPs selektiv",
        "strategies": {
            "fading_short": "green", "meanrev": "amber", "csp_wheel": "amber", "value": "amber",
            "cc": "amber", "dividend": "amber", "momentum": "red", "swing": "red",
            "breakout": "red", "ko": "red", "atmna": "red", "weekly_income": "red",
        },
    },
    "POST_PANIC_REVERSION": {
        "action": "Mean Reversion & Income Priorität 1 · Vol-Crush nutzen · Value-Einstiege prüfen",
        "strategies": {
            "meanrev": "green", "csp_wheel": "green", "atmna": "green", "weekly_income": "green",
            "cc": "green", "value": "green", "dividend": "amber", "fading_short": "amber",
            "momentum": "red", "swing": "red", "breakout": "red", "ko": "red",
        },
    },
    "NEUTRAL": {
        "action": "Selektiv vorgehen · Nur höchste Qualität · Kein Leverage",
        "strategies": {
            "momentum": "amber", "swing": "amber", "csp_wheel": "amber", "weekly_income": "amber",
            "cc": "amber", "dividend": "amber", "value": "amber", "atmna": "amber",
            "breakout": "red", "ko": "red", "meanrev": "amber", "fading_short": "red",
        },
    },
}

# ── CONTEXT_DOWNGRADE_RULES (1:1 aus ko-market-state.js) ──
_MCM_DOWNGRADE_RULES = [
    ("treasury_stress",   ["ko", "momentum", "breakout", "swing", "csp_wheel", "atmna", "weekly_income", "cc"]),
    ("ndx_breadth",       ["ko", "momentum", "breakout", "swing"]),
    ("intermarket_score", ["ko", "momentum", "breakout", "swing", "value"]),
    ("vix",               ["ko", "breakout", "atmna"]),
    ("vvix",              ["ko", "breakout", "csp_wheel", "weekly_income"]),
    ("skew",              ["csp_wheel", "atmna", "weekly_income"]),
    ("pcr",               ["momentum", "breakout"]),
    ("fear_greed",        ["momentum", "breakout", "ko"]),
    ("bull_indicator",    ["ko", "momentum", "breakout", "swing"]),
    ("fed_window",        ["ko", "momentum", "breakout", "swing", "csp_wheel", "atmna", "weekly_income"]),
    ("nfp_window",        ["ko", "breakout"]),
    ("cpi_window",        ["ko", "breakout", "csp_wheel"]),
]

_MCM_CALENDAR_CACHE = {"events": None, "loaded": False}


def _mcm_load_macro_calendar():
    """macro-calendar.json von axel-scanner laden (raw.githubusercontent, gecacht).
    FAIL-CLOSED: bei Fehler bleibt events=None -> keine Calendar-Flags."""
    if _MCM_CALENDAR_CACHE["loaded"]:
        return _MCM_CALENDAR_CACHE["events"]
    _MCM_CALENDAR_CACHE["loaded"] = True
    try:
        url = "https://raw.githubusercontent.com/ahsub/axel-scanner/main/macro-calendar.json"
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            _MCM_CALENDAR_CACHE["events"] = data.get("events") or None
            log.info(f"  [MCM] Makro-Kalender geladen — {len(data.get('events', []))} Events")
        else:
            log.warning(f"  [MCM] macro-calendar.json HTTP {r.status_code} — fail-closed, keine Event-Flags")
    except Exception as e:
        log.warning(f"  [MCM] macro-calendar.json nicht ladbar (fail-closed): {e}")
    return _MCM_CALENDAR_CACHE["events"]


def _mcm_eval_signal(rules, val):
    """Erste passende Regel gewinnt. Identisch zu _evalSignalRules() im JS-Port."""
    if val is None or rules is None:
        return None
    for r in rules:
        if r.get("gte") is not None and not (val >= r["gte"]):
            continue
        if r.get("gt") is not None and not (val > r["gt"]):
            continue
        if r.get("lte") is not None and not (val <= r["lte"]):
            continue
        if r.get("lt") is not None and not (val < r["lt"]):
            continue
        return r["signal"]
    return None


def _mcm_eval_calendar_factor(cfg, events, now_utc):
    """Identisch zu _evalCalendarFactor() im JS-Port (decision_utc/meeting_start_utc,
    bufferMinutes-Karenz). FAIL-CLOSED bei fehlendem Kalender."""
    if not events:
        return None
    buf = timedelta(minutes=cfg.get("buffer_minutes", 0))
    for ev in events:
        if ev.get("type") != cfg["event_type"] or not ev.get("decision_utc"):
            continue
        try:
            decision = datetime.fromisoformat(ev["decision_utc"].replace("Z", "+00:00"))
        except Exception:
            continue
        if ev.get("meeting_start_utc"):
            try:
                window_start = datetime.fromisoformat(ev["meeting_start_utc"].replace("Z", "+00:00")) - buf
            except Exception:
                window_start = decision - timedelta(hours=24) - buf
        else:
            window_start = decision - timedelta(hours=24) - buf
        window_end = decision + buf
        if window_start <= now_utc <= window_end:
            hrs = round((decision - now_utc).total_seconds() / 3600)
            return {"signal": cfg["signal"], "label": ev.get("label", cfg["event_type"]) +
                    (f" in {hrs}h" if hrs >= 0 else f" vor {-hrs}h")}
    return None


# ── MCM-PARITÄT: SERVER-PORTS DER 4 CLIENT-FUNKTIONEN (v5.13.0, 21.07.2026) ──────────────
# Port von loadIntermarket() / calcTreasuryStress() / calcBullIndicator() / NDX-Breadth
# aus index.html — exakte Schwellen und Logik 1:1 übernommen.

def _get_closes(hist_data: dict, sym: str, n: int = None) -> list:
    """Hilfsfunktion: letzte n Close-Werte für ein Symbol aus hist_data."""
    df = hist_data.get(sym)
    if df is None or df.empty:
        return []
    closes = df["Close"].dropna().tolist()
    return closes[-n:] if n else closes


def _get_last_price(hist_data: dict, sym: str):
    """Letzter Close-Kurs für ein Symbol."""
    closes = _get_closes(hist_data, sym)
    return closes[-1] if closes else None


def _get_chg5d(hist_data: dict, sym: str):
    """5-Tage-Kursveränderung in % (identisch zu fetchYahooSingle.chg5d im JS)."""
    closes = _get_closes(hist_data, sym)
    if len(closes) < 6:
        return None
    prev5 = closes[-6]
    if prev5 == 0:
        return None
    return round((closes[-1] - prev5) / prev5 * 100, 2)


def calc_mcm_ndx_breadth(hist_data: dict) -> float | None:
    """Port der NDX-Breadth-Berechnung aus calcBullIndicator() in index.html.
    Berechnet % der NDX-100 Titel über ihrer 50-EMA (Näherung: SMA50).
    Schwellen: caution ≤ 50%, risk ≤ 35% (identisch zu _MCM_SIGNAL_RULES).
    Nutzt Scanner-Universum als Proxy (enthält den Großteil der NDX-Titel).
    """
    NDX_PROXY = [
        "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "GOOG", "TSLA", "AVGO", "COST",
        "ASML", "NFLX", "AMD", "AZN", "ADBE", "QCOM", "CSCO", "TMUS", "LIN", "PEP",
        "INTC", "INTU", "AMAT", "AMGN", "ISRG", "MU", "ARM", "BKNG", "LRCX", "REGN",
        "ADI", "KLAC", "PANW", "MDLZ", "FTNT", "SNPS", "CRWD", "CDNS", "MRVL", "CEG",
        "CSGP", "CSX", "ORLY", "NXPI", "MCHP", "PCAR", "AEP", "WDAY", "ROST", "MNST",
        "DXCM", "PAYX", "CHTR", "FANG", "ODFL", "KDP", "EXC", "FAST", "BIIB", "IDXX",
        "ON", "GFS", "KHC", "EA", "DDOG", "CTSH", "VRSK", "GEHC", "XEL", "ANSS",
        "CTAS", "CPRT", "TEAM", "SIRI", "TTWO", "DLTR", "ILMN", "ZS", "ALGN", "WBD",
        "MTCH", "LCID", "PDD", "BIDU", "JD", "MELI", "ABNB", "ZM", "DOCU",
    ]
    above, total = 0, 0
    for sym in NDX_PROXY:
        closes = _get_closes(hist_data, sym, 60)
        if len(closes) < 50:
            continue
        sma50 = sum(closes[-50:]) / 50
        if closes[-1] > sma50:
            above += 1
        total += 1
    if total < 10:  # Zu wenige Daten — kein verlässlicher Wert
        return None
    return round(above / total * 100, 1)


def calc_mcm_intermarket_score(hist_data: dict, market: dict) -> int | None:
    """Port von loadIntermarket() Scoring-Teil aus index.html.
    Score 0-100: niedrig = Risk-On, hoch = Risk-Off (identisch zur JS-Logik).
    Verwendet gewichteten Durchschnitt der verfügbaren Signale.
    Schwellen: caution ≥ 40, risk ≥ 60 (identisch zu _MCM_SIGNAL_RULES).
    """
    score_points, score_count = 0, 0

    # VVIX: <90 OK (15 Pts Risk-On), 90-110 Warnung (8), >110 Risk-Off (2)
    zsc = market.get("zscores", {}) or {}
    vvix_val = (zsc.get("vvix") or {}).get("value")  # Rohwert, nicht Z-Score
    if vvix_val is None:
        vix_term = market.get("vixTerm", {}) or {}
        vvix_val = vix_term.get("vvix")
    if vvix_val is not None:
        pts = 15 if vvix_val < 90 else (8 if vvix_val < 110 else 2)
        score_points += pts; score_count += 1

    # AUD/USD: 5d-Chg >+0.5% = Risk-On (14), <-0.5% = Risk-Off (5), sonst neutral (9)
    aud_chg = _get_chg5d(hist_data, "AUDUSD=X")
    if aud_chg is None:
        aud_chg = _get_chg5d(hist_data, "AUD=X")
    if aud_chg is not None:
        pts = 14 if aud_chg > 0.5 else (5 if aud_chg < -0.5 else 9)
        score_points += pts; score_count += 1

    # JPY/USD: steigend = Risk-Off (5), fallend = Risk-On (14)
    jpy_chg = _get_chg5d(hist_data, "JPYUSD=X")
    if jpy_chg is None:
        jpy_chg = _get_chg5d(hist_data, "JPY=X")
    if jpy_chg is not None:
        pts = 5 if jpy_chg > 0.3 else (14 if jpy_chg < -0.3 else 9)
        score_points += pts; score_count += 1

    # Cu/Gold Ratio: steigend = Risk-On (15), fallend = Risk-Off (4)
    cu_closes  = _get_closes(hist_data, "HG=F", 2)
    gld_closes = _get_closes(hist_data, "GC=F", 2)
    if len(cu_closes) >= 2 and len(gld_closes) >= 2 and gld_closes[-1] > 0 and gld_closes[-2] > 0:
        ratio_now  = cu_closes[-1]  / gld_closes[-1]
        ratio_prev = cu_closes[-2]  / gld_closes[-2]
        cu_gold_chg = (ratio_now - ratio_prev) / ratio_prev * 100 if ratio_prev > 0 else 0
        pts = 15 if cu_gold_chg > 0.5 else (4 if cu_gold_chg < -0.5 else 8)
        score_points += pts; score_count += 1

    # JNK/LQD Spread: steigend = Risk-On (15), fallend = Risk-Off (4)
    jnk_closes = _get_closes(hist_data, "JNK", 2)
    lqd_closes = _get_closes(hist_data, "LQD", 2)
    if len(jnk_closes) >= 2 and len(lqd_closes) >= 2 and lqd_closes[-1] > 0 and lqd_closes[-2] > 0:
        ratio_now  = jnk_closes[-1] / lqd_closes[-1]
        ratio_prev = jnk_closes[-2] / lqd_closes[-2]
        spread_chg = (ratio_now - ratio_prev) / ratio_prev * 100 if ratio_prev > 0 else 0
        pts = 15 if spread_chg > 0.2 else (4 if spread_chg < -0.2 else 8)
        score_points += pts; score_count += 1

    # 10J Treasury: >5% = Risk-Off stark (4), >4.5% = Risk-Off (7), >3.5% = Neutral (10), sonst Risk-On (13)
    tnx = _get_last_price(hist_data, "^TNX")
    if tnx is not None:
        pts = 4 if tnx > 5 else (7 if tnx > 4.5 else (10 if tnx > 3.5 else 13))
        score_points += pts; score_count += 1

    # 2J/10J Yield Spread aus FRED (bereits im Aggregator)
    fred = market.get("fredMacro", {}) or {}
    yc = fred.get("yield_curve", {}) or {}
    if yc.get("ok"):
        spread = yc.get("spread_10y2y")
        if spread is not None:
            pts = 14 if spread > 0.5 else (9 if spread > 0 else (5 if spread > -0.5 else 2))
            score_points += pts; score_count += 1

    if score_count == 0:
        return None
    # Normalisierung auf 0-100 (analog JS: scorePoints / (scoreCount * 15) * 100, invertiert)
    max_possible = score_count * 15
    # JS-Score: hoch = Risk-On. Wir wollen: hoch = Risk-Off (Stress). Invertieren:
    raw_pct = round(score_points / max_possible * 100)
    return 100 - raw_pct  # 0 = pure Risk-On, 100 = pure Risk-Off


def calc_mcm_treasury_stress(market: dict, hist_data: dict) -> int | None:
    """Port von calcTreasuryStress() aus index.html.
    Score 0-100: hoch = Treasury-Stress.
    Schwellen: caution ≥ 35, risk ≥ 60 (identisch zu _MCM_SIGNAL_RULES).
    Auktionsparameter nicht serverseitig verfügbar → nur Marktdaten-Komponenten.
    """
    score = 0
    components = 0

    # Zinskurve: Inversion = +15 Punkte (aus FRED, bereits im Aggregator)
    fred = market.get("fredMacro", {}) or {}
    yc = fred.get("yield_curve", {}) or {}
    if yc.get("ok") and yc.get("inverted"):
        score += 15
    if yc.get("ok"):
        components += 1

    # DXY vs SMA20: starker Dollar = +15 Stress (analog calcTreasuryStress JS)
    dxy_closes = _get_closes(hist_data, "DX-Y.NYB", 25)
    if not dxy_closes:
        dxy_closes = _get_closes(hist_data, "DXY", 25)
    if len(dxy_closes) >= 20:
        sma20 = sum(dxy_closes[-20:]) / 20
        if dxy_closes[-1] > sma20:
            score += 15
        components += 1

    # VIX > 20 = +15 Stress
    vix_term = market.get("vixTerm", {}) or {}
    vix = vix_term.get("vix")
    if vix is not None:
        if vix > 20:
            score += 15
        components += 1

    # MOVE-Index-Level als Anleihe-Vola-Signal
    move = market.get("moveIndex", {}) or {}
    move_val = move.get("current") or move.get("value")
    if move_val is not None:
        # MOVE > 130 = erhöhter Bond-Stress (+10), > 160 = stark (+20)
        if move_val > 160:
            score += 20
        elif move_val > 130:
            score += 10
        components += 1

    if components == 0:
        return None
    return min(100, round(score))


def calc_mcm_bull_indicator(market: dict, hist_data: dict, ios_market: dict) -> int | None:
    """Port von calcBullIndicator() aus index.html.
    Score 0-100: hoch = bullisch, niedrig = bearisch.
    Schwellen: caution ≤ 35 (identisch zu _MCM_SIGNAL_RULES).
    Nutzt server-verfügbare Daten; UI-only Signale (tickerData MACD) werden
    durch ios_market.iosMarketScore ersetzt (semantisch äquivalent).
    """
    total_score, max_score = 0, 0

    # SIGNAL 1: IOS-Market-Score als Marktbreite-Proxy (ersetzt tickerData MACD-Breadth)
    ios_score = ios_market.get("iosMarketScore") if ios_market else None
    if ios_score is not None:
        # Analog zu pctBullMacd in JS: >61 = 20 Pts, >50 = 12, >40 = 6, sonst 2
        pts = 20 if ios_score > 61 else (12 if ios_score > 50 else (6 if ios_score > 40 else 2))
        total_score += pts; max_score += 20

    # SIGNAL 2: JNK/SPY Divergenz (HYG/SPY Divergenz-Port)
    jnk_chg = _get_chg5d(hist_data, "JNK")
    spy_chg  = _get_chg5d(hist_data, "SPY")
    if jnk_chg is not None and spy_chg is not None:
        if spy_chg < -1 and jnk_chg > -0.5:
            pts = 18  # SPY schwach aber JNK stabil — Smart Money kauft
        elif spy_chg > 0 and jnk_chg > 0:
            pts = 15  # Risk-On bestätigt
        elif spy_chg < -2 and jnk_chg < -1:
            pts = 2   # Beide schwach
        else:
            pts = 8   # Neutral
        total_score += pts; max_score += 18

    # SIGNAL 3: VVIX als Frühwarner
    vix_term = market.get("vixTerm", {}) or {}
    zsc = market.get("zscores", {}) or {}
    vvix_val = (zsc.get("vvix") or {}).get("value") or vix_term.get("vvix")
    vvix_chg = _get_chg5d(hist_data, "^VVIX")
    if vvix_val is not None:
        if vvix_val > 100 and vvix_chg is not None and vvix_chg < -5:
            pts = 15  # VVIX fällt von hohem Niveau
        elif vvix_val < 90:
            pts = 12  # Ruhig
        elif vvix_val > 110:
            pts = 2   # Extrem hoch
        else:
            pts = 7
        total_score += pts; max_score += 15

    # SIGNAL 4: CNN Fear & Greed (kontraindikativ)
    fg = market.get("fearGreed", {}) or {}
    fg_score = fg.get("score")
    if fg_score is not None:
        if fg_score <= 20:
            pts = 15  # Extreme Fear = Kontraindikator bullisch
        elif fg_score <= 35:
            pts = 11
        elif fg_score >= 80:
            pts = 2
        elif fg_score >= 65:
            pts = 7
        else:
            pts = 8
        total_score += pts; max_score += 15

    # SIGNAL 5: VIX als Kontraindikator
    vix = vix_term.get("vix")
    if vix is not None:
        if vix > 35:
            pts = 12  # Panik = Kontraindikator
        elif vix > 25:
            pts = 8
        elif vix < 15:
            pts = 6
        else:
            pts = 7
        total_score += pts; max_score += 12

    if max_score == 0:
        return None
    return round(total_score / max_score * 100)


# build_server_market_context() — DUPLIKAT ENTFERNT (31.08.2026, Cleanup-
# Fund beim MCM-PARITAET-KONZEPT.md-Review). War hier byte-identisch ein
# zweites Mal definiert (die spaetere Kopie weiter unten in der Datei war
# durch Pythons Late-Binding ohnehin die einzig aktive — diese hier war
# totes, aber funktionsfaehiges Duplikat, folgenlos aber mit Drift-Risiko
# fuer kuenftige Bearbeitungen). Herkunft unklar (vermutlich ein verlorener
# Merge/Copy-Paste-Rest aus der MCM-Paritaet-Historie). Aktive Definition
# jetzt weiter unten in der Datei, s. MCM-PARITAET-KONZEPT.md fuer Kontext.


def calc_server_strategy_gates(regime, ctx):
    """Pendant zu KoMarketState.calcStrategyGates() im JS-Port. Nur Farben +
    Downgrades — Notes/Labels bleiben UI-Domäne (Frontend zeigt sie an)."""
    base = _MCM_REGIME_GATES.get(regime or "NEUTRAL", _MCM_REGIME_GATES["NEUTRAL"])
    strategies = dict(base["strategies"])  # Kopie
    downgrades = []
    if ctx and ctx.get("factors"):
        for fid, affected in _MCM_DOWNGRADE_RULES:
            f = ctx["factors"].get(fid)
            if not f or not f.get("signal") or f["signal"] == "ok":
                continue
            for s in affected:
                if s not in strategies:
                    continue
                cur = strategies[s]
                if f["signal"] == "caution" and cur == "green":
                    strategies[s] = "amber"
                    downgrades.append({"strategy": s, "from": "green", "to": "amber", "factor": fid})
                elif f["signal"] == "risk" and cur in ("green", "amber"):
                    strategies[s] = "red"
                    downgrades.append({"strategy": s, "from": cur, "to": "red", "factor": fid})
    return {"action": base["action"], "strategies": strategies, "downgrades": downgrades}



def generate_daily_snapshot(master):
    """Generiert das Morning Briefing serverseitig via Anthropic API.

    Input:  master (vollstaendiger Aggregator-Output nach main())
    Output: daily_market_snapshot-Dict fuer KV-Push
    Fehler: fehlerisoliert - Exception bricht main() nie ab.

    BUGFIX (14.07.2026, Axel-Review v323): Vor diesem Fix waren VIX/Regime/PCR
    IMMER "n/v" im Briefing, unabhaengig von der tatsaechlichen Datenlage —
    reine Feldpfad-Fehler, keine Timing-Probleme:
      - regime kam aus meta["regimeUsed"] (existiert dort nie, liegt in der
        Leaderboard-Rueckgabe) -> jetzt: master["masterShortlist_meta"] Fallback
        UND direkter Parameter (siehe main()-Aufrufstelle, dort korrekt injiziert)
      - VIX kam aus snapshot["vix"] (kein VIX-Symbol in fetch_market_snapshot())
        -> jetzt: vixTerm["vix"] (fetch_vix_term() liefert den echten Wert)
      - PCR kam aus pcr["pcr_equity"]/["pcr_index"] (Felder existieren nie im
        Schema, nur ein einzelner Blended-Wert pcr["pcr"]) -> jetzt: pcr["pcr"]
        direkt, ein Wert statt Equity/Index-Split
    MCM-PORT (14.07.2026): market_context + calc_server_strategy_gates() bauen
    denselben Kontext wie der Client (axel-scanner v322/v323) — Prompt bekommt
    jetzt Signal-Flags (ok/caution/risk) + Calendar-Fenster + die bereits
    berechnete Ampel mit dem Auftrag, sie zu erklaeren statt zu widersprechen.
    """
    import urllib.request as _ur
    import json as _j

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        log.warning("  [SNAPSHOT] ANTHROPIC_API_KEY fehlt - uebersprungen")
        return {"ok": False, "reason": "no_api_key"}

    try:
        market    = master.get("market", {})
        snap      = market.get("snapshot", {})
        fg        = market.get("fearGreed", {})
        meta      = master.get("meta", {})
        # BUGFIX: regimeUsed korrekt lesen (siehe Docstring) — Aufruferstelle in
        # main() injiziert regimeUsed zusaetzlich in meta, siehe dortigen Patch.
        regime_aggregator = meta.get("regimeUsed") or "-"
        vix_term  = market.get("vixTerm", {}) or {}
        pcr_d     = market.get("pcr", {}) or {}
        # NEU (15.08.2026, Fortsetzung §5 Client-Fix vom selben Tag): dixGex lag
        # bereits vollstaendig in master["market"]["dixGex"] vor (siehe main()-
        # Merge), wurde aber bislang nie in mlines/den Prompt aufgenommen -
        # server-seitiger Prompt kannte DIX/GEX bis hierher ueberhaupt nicht.
        dix_gex   = market.get("dixGex", {}) or {}
        shortlist = master.get("masterShortlist", [])[:10]
        snap_ts   = meta.get("generated", "-")
        ltd       = meta.get("last_trading_day", "-")

        # regime_v2 (validiert 23.08.2026, s. Nachtrag REGIME-BACKTEST-
        # VALIDIERUNG.md) ist die EINZIGE Regime-Quelle (Server + Client) --
        # ersetzt die fruehere Divergenz zwischen KI-Text und Client-Badge
        # (bis 19.08.2026: regime_aggregator vs. determine_mse_regime(),
        # seit 23.08.2026 nicht mehr moeglich, da beide Pfade dieselbe
        # Formel nutzen).
        regime, _ = classify_regime_v2(
            vix_term.get('vix') if vix_term else None,
            vix_term.get('vix3m') if vix_term else None,
            dix_gex.get('gex'),
        )

        def _fmt(val, decimals=2, suffix=""):
            if val is None:
                return "n/v"
            try:
                return f"{round(float(val), decimals)}{suffix}"
            except Exception:
                return str(val)

        # ── MCM: market_context + deterministische Strategie-Gates ──────
        ctx   = build_server_market_context(master)
        ctx["regime"] = regime if regime != "-" else None
        gates = calc_server_strategy_gates(regime if regime != "-" else None, ctx)

        mlines = [
            f"SNAPSHOT-ZEITPUNKT: {snap_ts} UTC (Aggregator-Lauf, serverseitig)",
            f"LETZTER HANDELSTAG: {ltd}",
            "DATENBINDUNG: Ausschliesslich diese Messwerte - kein Trainingswissen.",
            "",
            "--- REGIME & TREND ---",
            f"Markt-Regime (MSE, client-aequivalent): {regime}",
        ]
        for key, label in [("spy", "SPY"), ("qqq", "QQQ"), ("iwm", "IWM")]:
            s = snap.get(key, {})
            if s.get("ok"):
                mlines.append(f"{label}: {_fmt(s.get('price'))} USD ({_fmt(s.get('chg_pct'), 2, '%')})")

        mlines += ["", "--- VOLATILITAET & SENTIMENT ---"]
        # BUGFIX: VIX aus vixTerm (fetch_vix_term()), nicht aus snapshot (kein VIX-Symbol dort)
        if vix_term.get("vix") is not None:
            mlines.append(f"VIX: {_fmt(vix_term.get('vix'))}")
        if vix_term.get("vix3m") is not None:
            mlines.append(f"VIX3M: {_fmt(vix_term.get('vix3m'))}")
        # BUGFIX: PCR-Schema hat nur einen Blended-Wert (pcr["pcr"]), keine Equity/Index-Trennung
        if pcr_d.get("pcr") is not None:
            mlines.append(f"Put/Call-Ratio: {_fmt(pcr_d.get('pcr'))} ({pcr_d.get('signal', '—')})")
        # NEU (15.08.2026): DIX/GEX (SqueezeMetrics, SPY-marktweit) - bisher komplett
        # gefehlt, obwohl Rohdaten laengst im master-Dict vorlagen (§5, s.o.).
        if dix_gex.get("dix") is not None:
            mlines.append(f"DIX (SqueezeMetrics, SPY-marktweit): {_fmt(dix_gex.get('dix'))}%")
        if dix_gex.get("gex") is not None:
            mlines.append(f"GEX (SqueezeMetrics, Markt-Gamma): {_fmt(dix_gex.get('gex'), 3)} Mrd USD"
                          + (" [negativ = Gamma-Flip-Zone, erhoehtes Gap-Risiko]" if dix_gex.get("gex", 0) < 0 else ""))
        if dix_gex.get("dixEtfBasket") is not None:
            mlines.append(f"DIX (ETF-Korb-Heuristik, {dix_gex.get('dixEtfBasketSource', '-')}): "
                          f"{_fmt(dix_gex.get('dixEtfBasket'))}%")
        # Fear & Greed — robuster Check: score muss vorhanden und eine Zahl sein
        fg_score = fg.get('score') if fg else None
        if fg_score is not None:
            mlines.append(f"Fear & Greed: {fg_score}/100 ({fg.get('rating', '-')})")
        # IOS Market Score — war bisher nicht in mlines! KI erfand ihn aus Training.
        ios_mkt = market.get("iosMarket") or {}
        ios_score = ios_mkt.get("iosMarketScore")
        if ios_score is not None:
            ios_rating = ios_mkt.get("iosMarketRating", "-")
            ios_decision = ios_mkt.get("iosMarketDecision", "-")
            mlines.append(f"IOS Market Score: {ios_score}/100 ({ios_rating} — {ios_decision})")

        mlines += ["", "--- MAKRO ---"]
        fred = market.get("fredMacro", {})
        if fred:
            mlines.append(f"HY-Spread: {_fmt(fred.get('hy_spread'))} %")
            mlines.append(f"Net Liquidity (Fed): {_fmt(fred.get('net_liquidity'), 0)} Mrd USD")

        mlines += ["", "--- ROHSTOFFE & FX ---"]
        for key, label in [("gold", "Gold"), ("oil_wti", "Oel WTI"), ("btc", "Bitcoin")]:
            s = snap.get(key, {})
            if s.get("ok"):
                mlines.append(f"{label}: {_fmt(s.get('price'))} ({_fmt(s.get('chg_pct'), 2, '%')})")

        zscores   = market.get("zscores", {})
        sektor_rs = zscores.get("sector_rs", {})
        if sektor_rs:
            sorted_rs = sorted(sektor_rs.items(), key=lambda x: x[1] if x[1] else 0, reverse=True)
            top3  = ", ".join(f"{k}:+{v:.2f}" for k, v in sorted_rs[:3]  if v and v > 0)
            flop3 = ", ".join(f"{k}:{v:.2f}"  for k, v in sorted_rs[-3:] if v and v < 0)
            if top3:  mlines.append(f"Sektor RS Top:  {top3}")
            if flop3: mlines.append(f"Sektor RS Flop: {flop3}")

        if shortlist:
            mlines += ["", "--- TOP-10 SHORTLIST ---"]
            for t in shortlist:
                mlines.append(
                    f"{t.get('sym', '?')}: Score {t.get('score', '?')}/100,"
                    f" Strategie {t.get('strategy', '?')}"
                )

        # ── MCM: Context + berechnete Ampel als eigener Block ────────────
        mlines += ["", "--- MARKET CONTEXT (Single Source of Truth, MCM) ---"]
        mlines.append(f"Aggregiertes Risk-Level: {ctx['summary']['risk_level'].upper()}"
                      + (f" | Caution: {', '.join(ctx['summary']['caution_flags'])}" if ctx['summary']['caution_flags'] else "")
                      + (f" | Risk: {', '.join(ctx['summary']['risk_flags'])}" if ctx['summary']['risk_flags'] else ""))
        for fid, f in ctx["factors"].items():
            sig = f" [{f['signal'].upper()}]" if f.get("signal") else ""
            if f.get("label"):
                mlines.append(f"{f['label']}{sig}")
            else:
                mlines.append(f"{fid}: {f.get('value')}{sig}")
        mlines += ["", "--- STRATEGIE-AMPEL (bereits berechnet, regelbasiert) ---"]
        if gates["downgrades"]:
            dg_txt = " · ".join(f"{d['strategy']} {d['from']}->{d['to']} ({d['factor']})" for d in gates["downgrades"])
            mlines.append(f"Context-Downgrades: {dg_txt}")
        else:
            mlines.append("Keine Context-Downgrades — Regime-Basis-Gates gelten unveraendert.")
        gates_txt = ", ".join(f"{k}:{v}" for k, v in gates["strategies"].items())
        mlines.append(f"Berechnete Gates: {gates_txt}")
        mlines.append("AUFGABE: Deine Markteinschaetzung MUSS konsistent mit diesen Gates sein. Erklaere die Datenlage, die zu ihnen fuehrt — widersprich ihnen nicht.")

        messwerte = "\n".join(mlines)

        prompt = (
            "Du bist UIQ Market Analyst. Erstelle das Morning Briefing fuer heute.\n\n"
            "PFLICHTREGELN:\n"
            "- Ausschliesslich die unten stehenden Messwerte verwenden - KEIN Trainingswissen.\n"
            "- Keine Kurse, Zahlen oder Prozente erfinden. Fehlende Werte: n/v schreiben.\n"
            "- Ampeln (gruen/gelb/rot/leer) NUR aus den bereits berechneten Gates uebernehmen, nie selbst schaetzen.\n"
            "- JEDER Faktor aus MARKET CONTEXT mit Signal [CAUTION] oder [RISK] MUSS explizit im SENTIMENT-\n"
            "  oder MAKRO-KONDENSAT-Abschnitt namentlich genannt werden — unabhaengig davon, ob er in der\n"
            "  STRUKTUR-Liste unten als Pflichtinhalt aufgefuehrt ist. Diese Liste ist eine Mindestanforderung,\n"
            "  keine abschliessende Aufzaehlung. (16.08.2026: vorher stand ohne diese Regel im Ermessen der KI,\n"
            "  ob z.B. VVIX/SKEW/MOVE Index/Breadth-Oszillator bei caution/risk erwaehnt werden.)\n"
            "- Sprache: Deutsch, direkt, praezise. Keine Floskeln.\n\n"
            "STRUKTUR (immer diese Reihenfolge, siehe PFLICHTREGEL oben zu zusaetzlichen Pflichtnennungen):\n"
            "1. MARKTLAGE (3-4 Saetze): Regime + Trend + wichtigste Abweichung heute.\n"
            "2. SENTIMENT (2-3 Saetze, laenger falls zusaetzliche caution/risk-Faktoren zu nennen sind): VIX-Zone, PCR, DIX/GEX, Fear&Greed, IOS Market Score (jeweils falls in Messwerten vorhanden).\n"
            "3. MAKRO-KONDENSAT (2 Saetze, laenger falls zusaetzliche caution/risk-Faktoren zu nennen sind): HY-Spread + Net Liquidity.\n"
            "4. STRATEGIE-AMPEL (je Zeile: [Ampel] STRATEGIE - 1 Satz mit Messwert, Ampel-Farbe aus den berechneten Gates uebernehmen):\n"
            "   Momentum/SEPA | Swing-Trading | Mean Reversion Long | CSP/Wheel | Covered Call | KO-Long | KO-Short\n"
            "5. TOP-KANDIDATEN (max 5 Ticker, 1 Zeile: Ticker - Strategie - Kernaussage)\n\n"
            + messwerte
        )

        body = _j.dumps({
            "model":      "claude-sonnet-4-6",
            "max_tokens": 4500,
            "messages":   [{"role": "user", "content": prompt}]
        }).encode()
        req2 = _ur.Request(
            "https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "Content-Type":      "application/json",
                "x-api-key":         api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST"
        )
        with _ur.urlopen(req2, timeout=90) as resp:
            rd = _j.loads(resp.read().decode())
            briefing_text = rd.get("content", [{}])[0].get("text", "")

        log.info(f"  [SNAPSHOT] Morning Briefing generiert ({len(briefing_text)} Zeichen)")
        return {
            "ok":               True,
            "generated":        snap_ts,
            "last_trading_day": ltd,
            "regime":           regime,             # MSE-Regime (client-aequivalent) — fuehrend fuer Anzeige/Text
            "regimeAggregator": regime_aggregator,   # Markov/VIX-Term-Heuristik — nur Referenz, s. Docstring
            "briefing":         briefing_text,
            "messwerte_lines":  len(mlines),
            "model":            "claude-sonnet-4-6",
            "marketContext":    ctx,     # MCM: fuer Frontend/Konsistenz-Checks verfuegbar
            "strategyGates":    gates,   # MCM: deterministische Ampel, identisch zur Client-Berechnung
            "finArchive":       master.get("finArchive", {}),   # Russell3000-Shard-Status (fin_layer)
            "ivArchive":        master.get("ivArchive",  {}),   # IV-Archiv-Status (iv_layer)
        }
    except Exception as e:
        log.warning(f"  [SNAPSHOT] Fehler: {e}")
        return {"ok": False, "reason": f"exception: {e}"}#!/usr/bin/env python3
"""
UnderlyingIQ Market Aggregator v5.36.2
=====================================
Single-Source-of-Truth Aggregator für Alpha Desk + Scanner Tab.
Läuft als GitHub Actions Cron-Job (täglich 04:00 UTC nach US-Schluss).
Version 3.0: EU-ADR-Universum (US-gelistete ADRs statt Heimatbörsen .DE/.PA/.L),
Multi-Strategy Scoring Engine (Gemini v3), Macro Risk Overlay (GEX/PCR),
KV-basierte Scanner-Architektur (Single Source of Truth).
Version 3.1 (30.06.2026): Fibonacci-Screening-Modul (Gemini-Blueprint) —
calc_fibonacci_levels() pro Ticker: Retracement/Extension-Level aus 52W-Range,
Confluence-Score (0-100), Setup-Klassifikation (CSP_ZONE/BREAKOUT/EXTENSION).
Version 3.2 (30.06.2026): Extra-Ticker-Erweiterung — fetch_approved_extra_tickers()
liest admin-freigegebene Ticker-Vorschläge (Fibo-Tab → Pending-Review → KV) und
mergt sie zusätzlich zu den fest codierten Listen in die Ticker-Universe.
Version 3.3 (30.06.2026): pusht zusätzlich known_universe_tickers nach KV (volle
Ticker-Liste nach jedem Lauf), damit der ko-ai Worker Extra-Ticker-Vorschläge
gegen bereits vorhandene Ticker abgleichen kann (Dedupe vor Admin-Review).
Bugfix: meta["version"] im Output war seit der Fibo-Erweiterung (v3.1) hartcodiert
"3.0" und lief vom Docstring-Header auseinander — jetzt zentrale AGGREGATOR_VERSION-
Konstante als einzige Quelle der Wahrheit für beide Stellen.
Version 3.4 (30.06.2026): Fibo-Score → Options-Scoring-Boost (offener Punkt aus
Übergabeprotokoll) — score_options_csp() erhält bis zu +15 Pkt bei CSP_ZONE-Setup,
score_options_covered_call() bis zu +15 Pkt bei EXTENSION-Setup, jeweils skaliert
mit dem Fibo-Confluence-Score. Hand-verifiziert gegen Live-Daten (SCHW, 30.06.2026).
Version 3.5 (30.06.2026): f_setup/f_score (als fSetup/fScore) zusätzlich in
optionsWatchlist-Output aufgenommen — vorher nur intern für die Score-Berechnung
genutzt, im Output unsichtbar, daher Boost-Wirkung nicht nachvollziehbar/prüfbar.
Version 3.6 (30.06.2026): IOS v1.2 Leader-Boost in Minervini-Scoring integriert
(Batch-2-Punkt aus Übergabeprotokoll) — score_long_minervini() erhält +10 Pkt
wenn iosIsLeader=true UND Stage-2-Gate bereits bestanden (s_minervini>0). Vorher
liefen IOS-Score und Minervini-Score komplett unabhängig nebeneinander her.
Version 3.7 (01.07.2026): Short-Strategien Phase 1 (Gemini-Blueprint):
calc_squeeze_risk() — Proxy-Score (0-100) für Short-Squeeze-Risiko aus HVP/RSI/
BB-Position/Volumen (kein SI-API nötig), hartes Gate für score_short_fading().
calc_ko_short_leverage() — dynamische Hebelempfehlung (3-8x) aus ATR/Preis.
score_short_fading() erweitert: Squeeze-Risk-Gate, Penny-Stock-Gate (<$15),
ATH-Gate (kein Short nahe 52W-Hoch), Sektor-RS-Boost (_sector_rs5 Feld).
squeezeRisk + koShortLev im Scored-Output sichtbar für Frontend-Darstellung.
Version 3.8 (01.07.2026): Bugfix — squeezeRisk/koShortLev und alle Strategie-
Scores wurden zwar im Leaderboard-Pass (scored[]) berechnet, aber nie in den
tickers-Output (results[]) zurückgeschrieben → tickers["squeezeRisk"] war immer
None. Fix: scored_by_sym-Merge schreibt alle Short-Felder nach dem Leaderboard-
Pass zurück in results[], sodass sie im tickers-JSON-Output sichtbar werden.
Version 3.9 (01.07.2026): 3 Erweiterungen:
1. _calc_squeeze_risk_df(): Gemini-Blueprint v2 — direktionaler Volumen-Check
   (Spike an grünem Tag) in process_ticker() mit hist_df-Zugriff statt altem
   nicht-direktionalem Proxy. Berechnung jetzt vor dem Leaderboard-Pass.
2. Fundamental-Enrichment auf 3 Kernfelder reduziert (80/20-Review):
   analystUpside, fcfYield, debtToEquity (Versorger/REITs ausgenommen).
3. macdLine + macdSignal (waren berechnet aber nicht im result-Dict).
Version 4.0 (01.07.2026): Sektor-Tag-Architektur (Zwischenstufe):
TICKER_SECTOR_TAG automatisch aus SECTOR_WATCHLISTS invertiert — jeder Ticker
bekommt ein sectors-Feld [...] im Output. Governance: neue Ticker NUR in
SECTOR_WATCHLISTS eintragen, TICKER_SECTOR_TAG wird automatisch abgeleitet.
Defence erweitert (RHTRY/BAESY/SAABY/THLLY + US-Titel). ROBOTICS als eigene
Watchlist. RS_SECTOR_ETFS: XAR, PPA, DFEN, IRBO, ROBO neu aufgenommen.
Mittelfristig: Migration zu TICKER_SECTOR_MAP als echter Single Source of Truth.
Version 4.2 (02.07.2026): Ticker-Erweiterung (Gemini-Liste, Governance-konform):
DEFENSE +4 (AVAV/LHX/BWXT/PLTR), ROBOTICS +11 (SYM/ROK/MBLY/TDY/CGNX/PATH/
ZBRA/IR/ADI/NXPI/MCHP), 5 neue Watchlists: MATERIALS, CYBERSECURITY,
NUCLEAR_ENERGY, SPACE, BIOTECH_LONGEVITY. Governance-Entscheidungen: CEG nur
in NUCLEAR_ENERGY (Kernkraft-Versorger, kein Rohstoffwert); IBM/HON nicht in
CYBERSECURITY (Mischkonzerne verwässern Sektor-Filter); COGN aus Gemini-Liste
→ CGNX korrigiert (Cognex). RS_SECTOR_ETFS + SECTOR_ETFS_US erweitert:
HACK/CIBR (Cyber), NLR/URA (Nuclear), ARKX (Space), ARKG (Biotech).
Ticker-Korrekturen Bestand: HEICO→HEI, BRKS→AZTA (Umbenennung 2022),
CCO→CCJ (CCO = Clear Channel Outdoor, nicht Cameco — falsche Firma!).
Bugfix (latent, kritisch): calc_fg_proxy()-Fallback referenzierte sector_rs
VOR dessen Definition (Schritt 5b) → NameError-Crash bei CNN-API-Ausfall.
Fallback-Block hinter die Sektor-RS-Berechnung verschoben.
Kosmetik: Startup-Log nutzt AGGREGATOR_VERSION statt hartcodiert "v3.0";
Fundamental-Log printet die 3 realen Felder statt der in v3.9 entfernten.
Version 4.3 (02.07.2026): KRITISCHER FIX — Regime-Routing war invertiert:
vix_term['ratio'] (VIX/VIX3M, <1=gesund) wurde gegen Schwellen der inversen
Konvention VIX3M/VIX geprüft → ruhiger Contango-Markt als STRESS_UNSTABLE
geroutet (Lauf v4.2: 13× MR-Long + 7 Shorts bei VIX 16/CONTANGO). Fix:
_regime_ratio jetzt einheitlich VIX3M/VIX aus Rohwerten. Ticker-Fixes:
SQ→XYZ (Block-Umbenennung 01/2025), NOVA entfernt (Sunnova delistet nach
Insolvenz), MOOG→MOG-A (Yahoo-Symbolik). Zusätzlich 10 strukturell tote
Ticker aus dem Fehler-Log des v4.2-Laufs bereinigt: SGEN (Pfizer 2023),
ANSS (Synopsys 2025), INFN (Nokia 2025), TTM/VEDL (ADRs delistet),
EWF (ungültig, Frankreich=EWQ), FMXB→FMX, PROSSY→PROSY, ZI→GTM
(ZoomInfo-Umbenennung 2025), ORG→ORG.AX. Verbleibende Fehlticker (MMC,
ABB, EXAS, NTT, 1COV.DE, CYBR u.a.) bewusst NICHT angefasst — Regel:
erst nach 2. Fehllauf in Folge als strukturell behandeln (transiente
yfinance-Aussetzer vs. echte Delistings). Entdeckt durch Output-Review
des ersten v4.2-Laufs. Shiller CAPE komplett entfernt (80/20: alle drei
Quellen defekt, kein Einfluss auf 2-30-Tage-Setups) — Frontend behandelt
fehlendes market.shillerCape bereits sauber als n/v.
Version 4.4 (03.07.2026): Track-Record-Layer Phase A (tr_layer.py, Spez:
docs/TRACK_RECORD_SPEC.md v1.1) — nächtlicher Snapshot aller Empfehlungen
(masterShortlist + Top-10 je Leaderboard, tages-dedupliziert, fresh-Flag
gegen Vortag) nach tr:snap:<Handelstag> + tr:index. Fehlerisoliert: Layer-
Fehler brechen den Hauptlauf nie; Schreibstatus in master["trackRecord"].
Cron-Härtung im Workflow: 03:37 UTC statt 04:00 (GitHub-Queue-Verzögerungen
zur vollen Stunde, am 02.07. waren es 3h23min).
Version 4.5 (03.07.2026): Track-Record-Layer Phase B — Evaluator + Aggregation
(tr_layer.py v1.1, Spez v1.2): bewertet fällige Snapshot-Tage nach 7/30/90
Handelstagen (Bar-Zählung, +3-Bar-Puffer für EU-Kalender) gegen die im Lauf
ohnehin geladene Historie; richtungsgerechte Rendite, Alpha vs. SPY, MFE/MAE,
KI-Trade-Simulation (Same-Bar konservativ = STOP). Schreibt tr:eval:<Tag> und
aggregiert tr:stats (Zellen Strategie×Regime×Horizont, fresh-getrennt,
noData-Ausweis, h30-Rollups). Zusätzlich tr_backup.py: samstäglicher Export
aller tr:*-Keys nach backups/ (Workflow-Commit — Git-History als Archiv,
RUNBOOK §7.3). Erste Bewertungen fällig ab ~13.07.2026 (Tag 0 + 7 Bars + Puffer).
Version 4.6 (05.07.2026): FIN-Archiv (fin_layer.py, Value-Modul Phase 0):
Point-in-Time-Fundamentaldaten-Archiv — Fundamentaldaten sind nicht
rückwirkend beschaffbar, daher wöchentliche Rohdaten-Sammlung (24 Felder,
modellagnostisch) über Russell 3000 (iShares-IWV-Holdings, Konstituenten
mit-archiviert → survivorship-frei) ∪ Smart-Picks (data/value_smart_picks
.txt) ∪ UIQ-Universum. Wochentags-Sharding Mo–Fr (crc32, ~600/Nacht) → KV
fin:shard:<1-5>; Samstag Merge → data/fundamentals/<YYYY-WW>.json.gz per
Workflow-Commit (Git-History = Archiv). Implementiert nebenbei die VAL-MOD-
Layer-1-Sharding-Infrastruktur. Status in master["finArchive"].
 
Version 4.7 (05.07.2026): Supercycle-Sektoren (Gemini-Brainstorm, Claude-
Audit: ~15% der Vorschläge waren tote/falsche Ticker — aussortiert): 5 neue
Watchlists GRID_ELECTRIFICATION, PRECIOUS_METALS, AGRICULTURE, WATER sowie
PICKS_SHOVELS (vom Frontend-Index-Slot zum getaggten Sektor befördert);
NUCLEAR_ENERGY +Fuel-Cycle (LEU/UEC/UUUU/NXE), MATERIALS +HBM/ERO/LAC.
Demografie-Titel als Value-Thema ins VAL-MOD-Register (kein Scan-Sektor).
 
Version 5.36.1 (14.08.2026): DIX/GEX-Datenquellen-Prioritaet korrigiert
(fetch_dix_gex()) — squeezemetrics wurde am 09.07.2026 (v4.8, Commit
7c7140d) faelschlich als "historisch, meist 403 von GitHub Actions"
eingestuft und FlashAlpha (Free-Tier, nur AAPL-Proxy, kein echtes SPY/QQQ)
vorgezogen. Ein am 10.08.2026 eingerichteter Stability-Check
(data/datasource_stability/log.jsonl, 2x/Tag) zeigte seither 100%
Erfolgsquote fuer squeezemetrics — die "meist 403"-Einschaetzung war
veraltet, nie nach der Korrektur zurueckgespielt. Nach Prioritaetsumkehr
traten zwei Folgefehler auf, beide durch Log-Diagnose (nicht Vermutung)
aufgeloest: (1) Custom-Header ("Mozilla/5.0"-Fake-Browser-UA, dann
Python-requests-Default-UA) fuehrten zu stillem Fallback auf FlashAlpha
ohne Log-Spur — behoben durch expliziten "curl/8.5.0"-UA (identisch zum
bereits bewaehrten Stability-Check) UND ein neues else-Log fuer
unerwartete HTTP-Antworten (vorher: non-200-Antworten liefen komplett
ungeloggt durch). (2) Das neue Logging deckte dann den eigentlichen
Fehler auf: URL nutzte "dix.csv" (klein), tatsaechliche Ressource ist
"DIX.csv" (gross) — HTTP 404 auf case-sensitivem Hosting. Nach Fix
bestaetigt source="squeezemetrics" im Live-Snapshot (Run #213,
17:19 UTC). Bekannte Einschraenkung: squeezemetrics' oeffentliches
DIX.csv liefert vermutlich keine gex-Spalte (gex=0.0 im Snapshot) —
GEX-Wert dadurch moeglicherweise nicht nutzbar trotz korrekter Quelle;
nicht abschliessend verifiziert, da squeezemetrics.com außerhalb des
Sandbox-Netzwerkzugriffs liegt. FlashAlpha bleibt als Sekundaerquelle
erhalten (gamma_flip/call_wall/put_wall, falls Basic-Tier spaeter
aktiviert wird). Begleitfix axel-scanner/index.html v461: GEX-
Textbaustein im KI-Prompt-Kontext pruefte hartcodiert nur auf
source==='flashalpha_free' — neuer Zweig fuer 'squeezemetrics' ergaenzt.

Version 5.36.2 (14.08.2026): Zwei Nachbesserungen zum DIX/GEX-Fix aus
v5.36.1, beide noch am selben Tag entdeckt:
1. CRLF-Parsing-Bug in fetch_dix_gex(): squeezemetrics' DIX.csv nutzt
   Windows-Zeilenumbrueche (\r\n). r.text.strip().split("\n") liess ein
   unsichtbares \r am Ende jeder Zeile stehen — betraf nur die LETZTE
   CSV-Spalte ("gex\r" statt "gex"), daher lieferte gex durchgehend 0.0
   trotz korrekter Quelle (source="squeezemetrics" war schon richtig).
   Per Nutzer-Screenshot der echten squeezemetrics-Rohdaten verifiziert
   (Kopfzeile UND aktuellste Zeile enthalten echte, plausible gex-Werte,
   keine Platzhalter). Fix: splitlines() statt split("\n") + zusaetzliches
   .strip() auf Header-/Datenzeile. Offline mit simuliertem CRLF-Datensatz
   gegengeprueft (9180506464.63999 → korrekt 9.181 Mrd geparst), danach
   live in Run #214 bestaetigt (dixGex.gex=9.181, vorher 0.0).
2. DIX-Feld-Kollision aufgeloest: dix_gex["dix"] wurde bisher IMMER vom
   FINRA-ETF-Korb-Wert ueberschrieben (SPY/QQQ/IWM/DIA-Proxy, strukturell
   hoeher als klassischer S&P-500-DIX), auch nachdem squeezemetrics seit
   diesem Tag zuverlaessig den "echten" DIX liefert. Auf Axel-Entscheidung:
   beide Werte parallel fuehren statt einen zu verwerfen — "dix" bleibt
   squeezemetrics (S&P-500-Basis), FINRA-Wert + Metadaten jetzt unter
   dixEtfBasket* (dixEtfBasket, dixEtfBasketSource, dixEtfBasketMethodology,
   dixEtfBasketPerTicker, dixEtfBasketSize, dixEtfBasketDate). Fallback
   erhalten: falls squeezemetrics komplett ausfaellt, dix_gex["dix"] wird
   aus dem ETF-Korb-Wert befuellt (source-Suffix "_fallback" zur
   Kennzeichnung). BEKANNTE LUECKE, BEWUSST ZURUECKGESTELLT: axel-scanner/
   index.html prueft an 8 Stellen weiterhin dixSource==='finra_regshodaily'
   fuer die ETF-Korb-Anzeige (UI-Widgets, KI-Prompt-Kontext, bedingte
   Fragen) — diese Stellen zeigen die ETF-Korb-DIX-Zeile bis zur naechsten
   Session NICHT mehr an, obwohl die Daten weiterhin korrekt im Backend
   vorliegen (nur unter neuem Feldnamen). Kein Datenverlust, nur temporaer
   unsichtbar im Frontend. Naechste Session: alle 8 Stellen auf
   dixEtfBasketSource/dixEtfBasket ummuenzen. 
Version 5.36.14 (17.08.2026): Sieben neue Konjunktur-Indikatoren (Axel-
Anfrage — "auf diesem Auge bislang blind"): NFCI (Chicago Fed Financial
Conditions), Core CPI YoY, Arbeitslosenrate + offizielle Sahm-Rule
(FRED-Serie SAHMREALTIME, nicht selbst approximiert), University of
Michigan Consumer Sentiment, Heavy Truck Sales (10M-Schnitt, Axel-
Vorschlag), OECD Composite Leading Indicator (Quadranten-Logik), sowie
2Y/10Y-Zinskurve um "positiv seit N Handelstagen" + 3-Monats-Bestaetigung
erweitert. Alle FRED-Serien-IDs einzeln per Browser-Live-Check gegen die
echte FRED-Seite verifiziert (nicht aus dem Gedaechtnis uebernommen) —
zwei der drei von Axel vorgeschlagenen IDs waren tatsaechlich falsch:
CPIAUCSL ist Headline- statt Core-CPI (richtig: CPILFESL), TRUCKSUSSA
existiert nicht (404, richtig: HTRUCKSSAAR); NFCI-ID war korrekt benannt,
aber mit der ID eines anderen Index (STLFSI = St.-Louis-Fed-Variante)
verwechselt. Zusaetzlich zwei Sektor-Ratio-Signale (Consumer Staples vs.
Discretionary, Growth vs. Value) — beide OHNE neue API-Calls, da
XLP/XLY bereits im Ticker-Universum liegen und IWF/IWD (Growth/Value)
nur als 2 weitere Ticker in den bestehenden yfinance-Batch aufgenommen
wurden. Alle sieben Indikatoren ins MCM-Faktorsystem eingebunden
(_MCM_SIGNAL_RULES + build_server_market_context()) — erscheinen damit
automatisch im MARKET-CONTEXT-Block des Prompts und unterliegen der
bestehenden PFLICHTREGEL (§4 vom 16.08.). Bewusst nur etablierte,
dokumentierte Schwellen verwendet (Sahm-Rule 0.50 = akademischer
Standard, NFCI-Nullpunkt = Chicago-Fed-eigene Interpretation, OECD-CLI-
Quadranten = offizielle OECD-Methodik) statt erfundener Cutoffs.
BEKANNTE LUECKE: Client-seitige Parity (ko-indicators.json/-loader.js)
noch NICHT nachgezogen — analog zu frueheren MCM-Paritaets-Luecken
bewusst offen benannt, nicht verschwiegen. NICHT LIVE VERIFIZIERT.

Version 5.36.13 (17.08.2026): DIX/GEX-Bulk-Historie-Nebenfund verifiziert
und genutzt (Axel-Anfrage, Fortsetzung des SUITE.md/REGIME-BACKTEST-
VALIDIERUNG.md-Nebenfunds vom 16.08.2026). Live per Browser-Fetch
bestaetigt: squeezemetrics.com/monitor/static/DIX.csv liefert nicht nur
die aktuellste Zeile, sondern die volle taegliche Historie seit
2011-05-02 (3846 Zeilen, kostenlos, kein Auth) — im Widerspruch zur
aelteren "DIX/GEX ist tot"-Doku. fetch_dix_gex() liest jetzt zusaetzlich
die letzten 60 Handelstage (HISTORY_DAYS, deckt sich mit dem Cap in
KoMarketState.addDataPoint()) und legt sie unter dix_gex["history"] ab
(dates/dix/gex/n). Zweck: clientseitiger Backfill der lokalen Z-Score-
Historie (KoMarketState._history.gex/.dix) — vorher musste diese Historie
erst ueber mehrere Tage/Wochen Live-Betrieb akkumuliert werden (Symptom
vom selben Tag: "DIX Z-Score n/v - keine Historie" nach dem Wochenende).
Client-seitige Anbindung (ko-market-state.js backfillHistory() + Aufruf-
stelle in axel-scanner/index.html) im selben Zug ergaenzt.

Version 5.36.12 (17.08.2026): IOS-Market-Decision-Strings imperativfrei
umformuliert — Axel-Entscheidung im Rahmen der Rechtsgutachten-Vorbereitung
(BaFin-Konformitaet). calc_ios_market_score() gab bisher fuenf Entscheidungs-
Label zurueck, von denen zwei einen expliziten Kauf-Imperativ enthielten
("KAUFEN ERLAUBT", "SELEKTIV KAUFEN") — im direkten Widerspruch zur eigenen
STRIKTEN BaFin-REGEL andernorts im Prompt-Code ("Keine Empfehlungen zum Kauf...
auch nicht implizit"). Alle fuenf Labels jetzt als deskriptive Zustands-
beschreibung, gebunden an Strategie-Klassen, konsistent zum parallel schon
existierenden "mode"-Feld (OFFENSIV/SELEKTIV/NEUTRAL/DEFENSIV/KAPITAL
SCHUETZEN): "OFFENSIV — Trendfolge & Breakouts begünstigt" / "SELEKTIV —
Qualitäts-Setups begünstigt" / "NEUTRAL — nur Top-Setups vertretbar" /
"DEFENSIV — neue Breakouts zurückhaltend" / "KAPITALSCHUTZ — Absicherung im
Fokus". apply_ios_market_overlay() nutzt dieselben Strings fuer die
Confidence-Bonus/Daempfungs-Logik bei Options-Kandidaten (String-Vergleich,
kein Enum) — dort mitgezogen, sonst waere die Logik nach dem Rename
stillschweigend nie mehr getriggert worden. Reine Formulierungsaenderung,
keine Aenderung an Schwellenwerten oder Score-Berechnung. Betrifft nur
"iosMarketDecision" — das parallele "iosMarketMode"-Feld war schon vorher
imperativfrei und bleibt unveraendert.

Version 5.36.11 (16.08.2026): PFLICHTREGEL ergaenzt — Axel-Anschlussfrage:
"wird VVIX/SKEW/VIX3M von der KI gewuerdigt?" Empirische Pruefung des
generierten Textes (v5.36.10-Lauf) zeigte: Distribution Days/McClellan/
NDX-Breadth/Intermarket-Score/VIX3M-Termstruktur wurden trotz fehlender
STRUKTUR-Nennung korrekt diskutiert — aber NUR weil deren Signal zufaellig
[CAUTION]/[RISK] war und die KI das aus eigenem Ermessen fuer erwaehnens-
wert hielt. VVIX/SKEW/MOVE Index/SKEW-VVIX-Divergenz waren an [OK] und
wurden nicht erwaehnt — nicht unterscheidbar, ob aus Ermessen (nichts
Auffaelliges) oder weil die STRUKTUR-Liste sie nicht vorschreibt. Neue
PFLICHTREGEL macht das zur Vorschrift statt Kulanz: jeder [CAUTION]/[RISK]-
Faktor aus MARKET CONTEXT MUSS explizit genannt werden, unabhaengig von
der fixen 5-Punkte-STRUKTUR-Liste (die als Mindestanforderung, nicht
abschliessend, markiert wurde). SENTIMENT/MAKRO-KONDENSAT duerfen bei
Bedarf laenger als die genannten 2-3 Saetze werden. STATUS: NICHT LIVE
VERIFIZIERT. Bekannter Folgepunkt (noch nicht umgesetzt): dieselbe Regel
fehlt im Client-Fallback-Prompt (ko-prompts.js, _getMorningPrompt()) —
seltener genutzter Pfad, daher niedrigere Prioritaet.

Version 5.36.10 (16.08.2026): v5.36.9 live bestaetigt (KV-Direktabfrage) —
^VIX3M lieferte im Einzel-Download 237 Tage (vorher 1 im Batch), Schnitt-
menge jetzt 227 Tage statt 1. vvix_zscore/skew_zscore beide "ok": true
(Z=0.35/P74 bzw. Z=0.33/P68, n_days=227). Alle 14 MCM-Faktoren (10
bestehende + move_index/skew_vvix_div/breadth_osc/distribution_days aus
v5.36.5) gleichzeitig im selben Lauf bestaetigt — move_index war in
diesem Lauf zusaetzlich erfolgreich (das ^MOVE-Datenproblem aus v5.36.6
war offenbar transient und hat sich von selbst geloest). Temporaeres
_debug-Feld aus v5.36.8/v5.36.9 wieder entfernt (Zweck erfuellt).
Damit ist die gesamte Fund-Kette dieser Session geschlossen: DIX/GEX
(v5.36.3) -> Distribution-Days-Score (v5.36.4) -> Fear&Greed (ko-modules
v2.4.0) -> MCM-Paritaets-Nachzug 4 Faktoren (v5.36.5) -> MOVE-Index-Crash
(v5.36.6) -> mse_history Root Cause ^VIX3M-Batch-Bug (v5.36.9). Alle live
verifiziert, keine offenen Punkte aus der heutigen Session mehr.

Version 5.36.9 (16.08.2026): Echter Root-Cause-Fix (dank _debug-Feld aus
v5.36.8 gefunden): NICHT ein Timestamp/TZ-Problem (v5.36.7-Hypothese war
falsch) — der gebuendelte 4-Symbol-yf.download(group_by="ticker") lieferte
zuverlaessig fuer ^VIX3M nur 1 Tag Historie, waehrend ^VVIX/^SKEW/^VIX
245-254 Tage lieferten (_debug-Beweis: {"^VVIX":254,"^SKEW":254,"^VIX":245,
"^VIX3M":1}). Die anschliessende Schnittmenge war dadurch zwangsweise auf
maximal 1 Tag limitiert, unabhaengig von jeder Timestamp-Normalisierung.
fetch_vix_term() (LIVE-Werte, nicht Historie) holt VIX/VIX3M bereits
EINZELN und funktioniert zuverlaessig — dasselbe Muster jetzt fuer die
Historie uebernommen (4 separate Einzel-Downloads statt 1 gebuendeltem
Call). _debug-Feld bleibt vorerst drin zur Live-Bestaetigung, danach
Cleanup. STATUS: NICHT LIVE VERIFIZIERT — naechster Schritt: GHA-Lauf +
KV-Direktabfrage (dates_len sollte jetzt ~180-190 statt 1 sein).

Version 5.36.8 (16.08.2026): fetch_mse_history()-Fix aus v5.36.7 hat das
Problem NICHT behoben (live verifiziert: dates_len weiterhin 1 nach dem
naechsten Lauf) — die Timestamp-Normalisierungs-Hypothese war falsch oder
unvollstaendig. Da Claude keinen Zugriff auf GHA-Job-Logs hat (Azure Blob
Storage nicht in der Netzwerk-Freigabe), wurde stattdessen ein temporaeres
_debug-Feld direkt ins mseHistory-Ergebnis-Dict aufgenommen (Rohdaten-
Laenge pro Ticker VOR der Schnittmenge + Schnittmengen-Laenge + Sample-
Timestamps von ^VVIX/^VIX) — dadurch ueber den normalen KV-Abruf sichtbar,
ohne Log-Zugriff. Wird nach Root-Cause-Fund wieder entfernt. STATUS:
Diagnose-Lauf, noch kein Fix.

Version 5.36.7 (16.08.2026): fetch_mse_history() Index-Timestamp-Mismatch-
Fix — vvix/skew Z-Scores lieferten "nur 1 Werte" statt der erwarteten
~180 Handelstage (trotz period=257d), dadurch vvix/skew komplett aus dem
MCM-Kontext verschwunden (Fund waehrend der v5.36.5/v5.36.6-Live-
Verifikation, unabhaengig von jenen Fixes). Root Cause (Verdacht, NICHT
mit echten yfinance-Daten reproduzierbar getestet — kein Netzwerkzugriff
auf Yahoo Finance in der Sandbox): .index.intersection() ueber die 4
Ticker (^VVIX/^SKEW/^VIX/^VIX3M) vergleicht volle Timestamps (Datum+Zeit+
TZ) — bei Multi-Symbol-yf.download() koennen einzelne Ticker minimal
abweichende Zeitstempel-Metadaten mitbringen, wodurch die Schnittmenge
fast alle Tage verliert und nur zufaellig exakt uebereinstimmende
Zeitstempel behaelt. Fix: Index vor der Schnittmenge auf reines
Kalenderdatum normalisiert (tz_localize(None) + normalize()). Zusaetzlich
Diagnose-Logging ergaenzt (Rohdaten-Laenge pro Ticker + Schnittmengen-
Laenge), damit ein Wiederauftreten schneller einzugrenzen ist. STATUS:
NICHT LIVE VERIFIZIERT — naechster Schritt: GHA-Lauf + KV-Direktabfrage.

Version 5.36.6 (16.08.2026): fetch_move_index() Robustheits-Fix — squeeze()
konnte bei nur 1 verbleibendem Datenpunkt (nach dropna()) zu einem nackten
numpy.float64-Skalar kollabieren statt einer Series, wodurch .values fehlte
(AttributeError). War durch das try/except der Funktion bereits fehler-
isoliert (kein Absturz des Gesamtlaufs), aber move_index blieb dadurch bei
"ok": false, unabhaengig vom eigentlichen MOVE-Index-Datenstand. Gefunden
waehrend der Live-Verifikation von v5.36.5 (MCM-Paritaets-Nachzug) — ohne
diesen Fix war move_index der einzige der 4 neuen Faktoren, der sich nicht
live bestaetigen liess. Fix: klare Diagnose-Meldung statt rohem
AttributeError, keine Verhaltensaenderung im Erfolgsfall.

Version 5.36.5 (16.08.2026): MCM-Paritaets-Nachzug — Axel-Anschlussfrage nach
den drei DIX/GEX/F&G/DD-Fixen desselben Tages: "kann das auch bei anderen
Metriken passiert sein?" Antwort: ja. Vier Faktoren waren im Client
(ko-indicators.json v2.2.0/v2.3.0, 20./27.07.2026) laengst registriert,
aber NIE nach build_server_market_context() portiert — der Docstring
behauptete "MCM-Paritaet vollstaendig", das galt nur fuer den Stand vom
21.07. (4-Faktoren-Sprint, s. MCM-PARITAET-KONZEPT.md), nicht fuer spaeter
hinzugekommene Client-Faktoren. Betraf move_index, skew_vvix_div,
breadth_osc, distribution_days — alle vier fehlten im server-generierten
Morning Briefing (dem Normalfall, KV-Cache-First) komplett, unabhaengig
von jeglichem heutigem Bug. Zusaetzlicher Fund bei der Verifikation:
zwei der vier Faktoren waren AUCH im Client-Fallback-Pfad strukturell
kaputt (move_index pruefte _mkt.zscores.move — existiert nie, echte Daten
liegen unter _mkt.moveIndex; skew_vvix_div nutzte signal_eq==="WARNUNG"
gegen einen ganzen Satz als Vergleichswert, nie exakt gleich, Caution-Flag
feuerte nie) — beide in ko-indicators-loader.js mitgefixt. compute_
distribution_days() liefert jetzt zusaetzlich dd_max explizit (vorher nur
lokale Variable, nie im Output-Dict). _add()-Helper um optionales label-
Argument erweitert (bessere KI-lesbare Prompt-Zeilen fuer die 4 neuen
Faktoren statt nacktem "fid: wert"). NICHT LIVE VERIFIZIERT — nur
py_compile-geprueft, naechster Schritt: GHA-Lauf + KV-Direktabfrage.

Version 5.36.4 (16.08.2026): Distribution-Days-Score-Boden-Effekt behoben —
siehe Docstring bei compute_distribution_days() fuer vollstaendige
Begruendung. Kurz: Score floorte bei dd_max>=7 hart auf 0 (Faktor 15),
Skala jetzt linear bis dd_max=12. Nur der Score betroffen, dd_spy/dd_qqq/
dd_severity/dd_alert unveraendert. NICHT LIVE VERIFIZIERT — nur inhaltlich
gegen 4 historische Snapshots (04./07./13./16.08.) durchgerechnet.

Version 5.36.3 (15.08.2026): Server-seitiger Morning-Briefing-Prompt kannte
DIX/GEX bis hierher ueberhaupt nicht — dies war der ungeloeste Rest-Befund
aus §5 der Uebergabe vom selben Tag: der Client-Pfad (ko-prompts.js) wurde
bereits gefixt, aber generate_daily_snapshot() (server-seitig, GHA-Cron,
Ergebnis geht per KV-Cache in den "Neu"-Button) baute mlines/den Prompt
komplett unabhaengig davon und liess DIX/GEX an keiner Stelle einfliessen,
obwohl master["market"]["dixGex"] laengst vollstaendig befuellt vorlag
(dix, gex, dixEtfBasket* — s. Changelog v5.36.2 oben). Fix: dix_gex analog
zu vix_term/pcr_d aus market extrahiert, DIX (SqueezeMetrics)/GEX (inkl.
Gamma-Flip-Hinweis bei negativem Wert)/DIX (ETF-Korb) in den SENTIMENT-
Block von mlines aufgenommen, STRUKTUR-Punkt 2 des Prompts um "DIX/GEX"
ergaenzt (vorher nur VIX/PCR/Fear&Greed/IOS genannt — Daten waren zwar da,
aber keine Aufforderung, sie zu nutzen). NICHT LIVE VERIFIZIERT — Fix ist
nur per py_compile syntaktisch geprueft, noch kein echter GHA-Lauf
abgewartet und kein tatsaechlich generiertes Briefing gegengelesen.

Ablauf:
  1. Lädt OHLCV-Daten für ~600 Ticker via yfinance (parallel)
  2. Berechnet technische Indikatoren (EMA, RSI, MACD, OBV, ATR, BB, HVP, hv10)
  3. Berechnet Markov 2.0 Regime-Signale
  4. Berechnet Composite Score + 5 Strategie-Scores (Gemini v3)
  5. Lädt DIX/GEX von squeezemetrics (wenn verfügbar)
  6. Lädt PCR von CBOE
  7. Wendet Macro Risk Overlay (GEX/PCR) auf Options-Kandidaten an
  8. Pusht master_market_data.json → Cloudflare KV


Umgebungsvariablen (GitHub Secrets):
  CF_ACCOUNT_ID   — Cloudflare Account ID
  CF_API_TOKEN    — Cloudflare API Token (KV Write)
  CF_KV_NS_ID     — Cloudflare KV Namespace ID
  ANTHROPIC_API_KEY — Claude API für KI-Enrichment
"""

import os
import re
import json
import time
import math
import logging
import requests
import numpy as np
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# Einzige Quelle der Wahrheit für die Versionsnummer (NEU 30.06.2026 — vorher war
# meta["version"] unten hartcodiert "3.0" und lief seit der Fibo-Erweiterung (v3.1)
# unbemerkt aus dem Gleichschritt mit dem Docstring-Header oben in der Datei).
# ⚠️ Erneut gedriftet: v5.31.0–v5.36.0 (07./08.08.2026) wurden committet,
# ohne diese Konstante mitzuziehen. Verlaessliche Codestand-Zuordnung im
# Track Record laeuft seit 12.08.2026 ueber aggSha (GITHUB_SHA) in tr_layer.py.
AGGREGATOR_VERSION = "5.52.0"
# v5.52.0 (Entwurf, uiq-tracker #144, Vorlage PRODUKTIONSSCHRITT-ABRUF-DIAGNOSE): REIN BEOBACHTEND.
#   fetch_batch protokolliert (1) das tatsaechlich gebildete Abfragefenster je Aufruf ([ABRUF-FENSTER])
#   und (2) fuer das Referenzsymbol SPY genau eine Audit-Zeile ([ABRUF-SPY] SPY_FETCH_AUDIT {json}) mit
#   jedem tatsaechlich ausgefuehrten Versuch (Zeilenzahl, Ergebnis, bei Ausnahme nur die Fehlerart;
#   bei Ausnahme nach gelieferter Tabelle bleibt deren Zeilenzahl erhalten),
#   dem ausgewaehlten Versuch, Grund und Status. Erzeugt aus denselben Objekten, die fetch_one
#   zurueckgibt. Keine Kurswerte. Die Audit-Funktionen fangen eigene Fehler selbst ab und koennen
#   den Abruf nicht beeinflussen. Keine Aenderung an Abrufparametern, Versuchsfolge, Schwelle,
#   Daten, Scores, Gates, Snapshot oder tr:snap; keine zusaetzlichen Netzwerkzugriffe.
# v5.51.0 (13.12.2026): Morning Briefing Schritt 3-S (uiq-tracker #110, Konzept 04, Abnahme Axel
#   12.12.2026): daily_market_snapshot enthaelt zusaetzlich den Block "tearsheet" — eine Projektion
#   vorhandener Master-Felder desselben Laufs (vixTerm, pcr, dixGex, iosMarket, distributionDays,
#   sectorRS) fuer das Tearsheet im Client (Schritt 3-C, v520). Additiv; Gates, marketContext,
#   Prompt und tr:snap unveraendert. Fehler beim Bau des Blocks -> {"_error": ...}, Snapshot bleibt.
# v5.50.0 (11.12.2026): Morning Briefing Schritt 2 (uiq-tracker #112, Entscheidung Axel 11.12.2026,
# Variante A). Kanonischer Tagesstand daily_market_snapshot:<R> (write-once, erster vollstaendiger
# und validierter Lauf nach Handelsschluss von R; Validierung inkl. D26/D27-Diagnose); nicht zulaessige
# -> :rejected:<R>:<Lauf>; spaetere -> :late:<R>:<Lauf>; Lese-Schluessel daily_market_snapshot =
# Kopie des juengsten kanonischen Stands, nur vorwaerts.
# R und Handelsschluss wie ko-watchdog.js (21:30 UTC, NYSE_HOLIDAYS). daily_market_snapshot_us
# wird nicht mehr geschrieben. DIX_US_HOLIDAYS* heisst jetzt NYSE_HOLIDAYS* (gemeinsame Liste).
# Keine Aenderung an Daten, Scores, Gates, Regime oder tr:snap.
# v5.49.0 (11.12.2026): Morning-Briefing Schritt 1 (uiq-tracker #109, #114, #88; Muse-Zwischenbilanz
# B5/B8/B12 + DIX). Nur Prompt-Text und DIX-ETF-Korb-Anzeige — KEINE Aenderung an MCM-Faktorwerten,
# Signalen, Strategie-Gates, Scores, Regime oder tr:snap-Inhalt (in tr:snap aendern sich nur
# aggVersion/aggSha wie bei jeder Version). Runde-2-neutral.
#   (1) MCM-Faktoren vvix/skew bekommen ein Label (Rohwert + Z + Perzentil); value/signal unveraendert.
#   (2) Prompt: HY-Spread und Net Liquidity formatiert statt rohem Dict-Dump (_fmt(dict) -> str(dict)).
#   (3) HY: "signal" (Niveau-Regel) unveraendert; neu "signal_relative" nach der Z-Regel des
#       Client-MCM (ko-indicators.json hy_spread: risk Z>=1.5, caution Z>=0.5); Prompt nennt beide.
#       Nur KI-Text, kein Gate-Eingang (geprueft 11.12.2026, REVIEW-01 Punkt 3).
#   (4) Prompt: VIX-Termstruktur als VIX3M/VIX mit den Baendern von classify_regime_v2 (0,98/1,05).
#   (5) FINRA-CSV: Spalten per Kopfzeile (Layout seit 28.02.2011: Date|Symbol|ShortVolume|...);
#       bisher Symbol in Spalte 0 angenommen -> nie ein Treffer -> stiller Fallback auf OAuth,
#       der ohne Datumsfilter die aeltesten Zeilen liefert (Stand 2026-01-06). Pruefungen:
#       Trailer = Datensatzanzahl, ein Datum = Dateidatum, Korb SPY/QQQ/IWM/DIA vollstaendig;
#       Trailer 0 -> Vortag; Fehler -> ok=False mit Grund im Log. Kennzahl als DIX-Proxy
#       beschrieben (Off-Exchange, volumengewichtet), proxy=True.
#   (6) DIX-ETF-Korb mit mehr als DIX_ETF_MAX_MISSED_SESSIONS verpassten NYSE-Handelstagen,
#       ohne/unlesbares oder kuenftiges Datum wird nicht ausgegeben (dixEtfBasket=None,
#       dixEtfBasketStale*); Prompt nennt Datenstand, Korbgroesse oder n/v mit Grund.
#   (7) Ablauf CSV -> Aktualitaet in _assemble_finra_dix() (testbar); CSV-Grund in
#       dixEtfBasketCsvReason. OAuth-Ersatzweg (fetch_finra_dix, _finra_get_token) entfernt: lieferte
#       ohne Datumsfilter nur die aeltesten Zeilen (Lauf 48773067240, Stand 2026-01-06). Server-Prompt nennt "dix" nur bei Quelle SqueezeMetrics (ein
#       FINRA-Ersatzwert mit dixSource *_fallback erscheint dort nicht). CSV-Werte: nur endlich,
#       nicht negativ, ShortVolume <= TotalVolume. FINRA-Funktionen nicht mehr "echter DIX".
# v5.48.0 (06.10.2026): D26 Variante A-1 (Axel-Entscheidung 06.10.2026) — REIN DIAGNOSTISCH.
# D26 (P0): in Nacht-/Frueh-Laeufen liefert yfinance eine letzte Tageszeile mit Datum und
# Volumen, aber Open/High/Low/Close = NaN. Folge in process_ticker(): price = Schluss des
# Vortags, _dataAsOf und volRatio gehoeren zum Label-Tag (Befundregister, Teil 4;
# docs/D26-REPARATURENTWURF-2026-10-06.md). Neu, rein ADDITIV und nur BEOBACHTEND:
#   - je Ticker `_lastRowIncomplete` (Close der letzten Zeile ist NaN) und `_lastCloseDate`
#     (Datum der letzten Zeile mit gueltigem Close);
#   - je Lauf `meta.data_integrity` (calc_data_integrity(): Anteile, SPY-Flag, Flags
#     LAST_ROW_INCOMPLETE / LABEL_AHEAD_OF_TICKER_DATA) plus Logzeilen.
# UNVERAENDERT (Test: tests/test_data_integrity.py, Golden-Fixture aus v5.47.0): price, volRatio,
# _dataAsOf, closes/volumes, alle Scores, Leaderboards, Regime, DCE, Track-Record, Breadth,
# KV-Push, get_last_trading_day(), validate_data_freshness(). KEIN Gate, KEINE Korrektur,
# KEIN Abbruch, KEIN Unterdruecken von TR oder Public-Output. LABEL_AHEAD_OF_TICKER_DATA ist
# nur ein Beobachtungsflag (Ursache offen, D27). Die beiden Ticker-Felder stehen bewusst NUR
# im Ticker-Dict (nicht in scored/top20/_core-Listen, nicht im Prompt).
# v5.47.0 (01.10.2026): SUITE №72, P1 #3 Schritt 1 (Axel-Entscheidung 01.10.2026) —
# Earnings-Zustand sichtbar machen (Befund D16: earningsDTE = None heisst "nicht
# abgefragt", nicht "keine Earnings"; 116 von 200 abgefragten Daten sind
# vergangen). Neu, rein ADDITIV: Feld `earningsStatus` je Ticker (earnings_status.py:
# KNOWN_FUTURE | STALE_PAST | NOT_QUERIED | NO_DATE | LOOKUP_ERROR) und
# compute_earnings_calendar() liefert zusaetzlich `earningsLookup` (OK|NO_DATE|ERROR).
# UNVERAENDERT (Test: tests/test_earnings_status.py): earningsDTE, alle Scores,
# _earnings_gate(), Leaderboards, Kandidatenauswahl, die 200er-Abfragegrenze.
# v5.46.0 (30.09.2026): SUITE №72 / Runmap 2 (Batch 1b, Nacht A), ADR-1 —
# DCE-Trennung (nur Feldfluss, KEINE Aenderung der Messlogik, Scores oder
# Filter). Entscheidungen Axel + Review 30.09.2026:
#  (1) Das interne DCE-Objekt (confidence, mode, direction, position_size,
#      warnings, ...) verlaesst den Aggregator nicht mehr oeffentlich:
#      master_market_data.json (Generator-Eingang) und KV master_market_data
#      erhalten eine Kopie OHNE `dce` und OHNE meta.dce_cusum_buffer, dafuer
#      mit `dce_public` (Whitelist, dce_public.py). Das volle Objekt geht in
#      den eigenen KV-Key `dce_internal` (Worker: GET /owner/dce, nur Owner)
#      und bleibt im PRIVATEN Archiv-Snapshot erhalten.
#  (2) dce_public Stufe 1: nur Signalbreite; CUSUM und VaR = n/v mit Ursache
#      (Befund: CUSUM-Statistik ist mathematisch immer 0 und der Puffer wird
#      nie persistiert; der EVT-Zweig laeuft bei n=60 nie). Keine Korrektur
#      hier — eigenes Paket mit Praeregistrierung (SUITE №75).
#  (3) Fallback-DCE wird intern mit fallback: true gekennzeichnet und nie als
#      Signal in dce_public uebernommen.
# Test: tests/test_dce_public.py
# v5.45.0 (30.09.2026): SUITE №72, P1 #2 "Spitzengruppe" (Axel-Entscheidung
# 29.09.2026) — Gleichstandsgroesse der Options-Leaderboards ausweisen.
# Neu: master["leaderboardMeta"][<options_*>] = {rankField, minScore,
# candidatesAtOrAboveMin, topScore, topTieCount}. Gezaehlt wird VOR der
# Kuerzung auf 20 Zeilen (top20() kappt; die Leaderboard-Zeilen allein
# zeigen daher nur "mindestens 20"). Rein ADDITIV: leaderboards,
# masterShortlist, Reihenfolge, Filter und Scores bleiben unveraendert
# (Test: tests/test_leaderboard_meta.py). Kein Tie-Breaker — der wird
# gesondert entschieden.
# v5.44.1 (29.09.2026, Claude + Axel, SUITE №72 Folgeaudit Teil 2, Befund G1):
# Ranking-Score der Options-Leaderboards wird jetzt mitgeliefert. Root Cause
# (belegt, nicht vermutet): top20() fuehrt sCsp/sAtmna/sCc nicht in _core,
# die fuenf Options-Leaderboards (options_csp/atmna/weekly/collar/cc) trugen
# das Sortierfeld daher in KEINER Zeile (0/20 in allen 26 Snapshots seit
# 16.09.2026). generate_public_recommendations.js (UIQ-Suite) las
# candidate[sCsp|sAtmna|sCc] ?? candidate.score und fiel dadurch still auf
# den Composite-Score zurueck (strategy_score in Decision-Snapshot, Ledger,
# Public Digest und Kandidaten-Pool-Archiv). Fix: die fuenf Options-
# Leaderboards uebergeben ihr Sortierfeld per extra_fields (gezielt, statt
# _core zu erweitern — Equity-Zeilen bleiben unveraendert; _core und
# _rebuild_fundamental_lb() bleiben wie zuvor). Reihenfolge, Filter,
# Scores und alle anderen Ausgabefelder unveraendert; neu sind ausschliesslich
# die Felder sCsp (options_csp/weekly/collar), sAtmna (options_atmna) und
# sCc (options_cc) je Leaderboard-Zeile. Historische Snapshots/Ledger-Werte
# werden NICHT veraendert (s. Generator v1.26: LEGACY-Kennzeichnung).
# v5.44.0 (24.09.2026, Claude + Axel + Reviewer): TICKER_MASTER-Migration
# Phase C, Schritte 1-6 (Plan: UIQ-Suite/docs/TICKER-MASTER-MIGRATION-PHASE-AB.md
# Abschnitt 5). Zwei getrennte Aenderungen:
# (1) PARITAETS-MIGRATION (verhaltensneutral): ticker_master.py (neu, gleiches
#     Verzeichnis) ist Single Source of Truth fuer alle statischen Ticker-
#     Listen, die Sektor-Watchlists, deren Reihenfolge und SECTOR_WATCHLISTS_
#     VERSION. SP500_TICKERS, NASDAQ100_EXTRA, EU_ADR_TICKERS, INTL_TIER1,
#     SECTOR_ETFS_BROAD/_US/_EXUS, CRYPTO_TICKERS, RS_SECTOR_ETFS,
#     BEAR_US_TICKERS, BEAR_DE_EU_TICKERS und SECTOR_WATCHLISTS werden daraus
#     abgeleitet (Kompatibilitaetsschicht, gleiche Namen). build_ticker_
#     universe() liest den statischen Teil ueber _TM.static_universe_
#     candidates(); KV-Extras, ex-IWV und BAD_SYMS bleiben hier (Laufzeit).
#     Die 201 Kommentarzeilen aus den bisherigen Listen-Literalen sind in
#     ticker_master.py den jeweiligen Tickern/Sektoren zugeordnet erhalten.
#     Paritaet lokal gegen v5.43.1 geprueft (Mitgliedschaft, Reihenfolge,
#     Pro-Ticker-Metadaten, Laufzeitquellen inkl. BAD_SYMS) — einzige
#     beabsichtigte Abweichung: Duplikate INNERHALB einer Liste (SP500:
#     NEE/UPST/HOOD/AFRM/SOFI; INTL_TIER1: VALE/BHP/RIO) sind in den
#     abgeleiteten Listen nur noch einmal enthalten (erste Position). Wirkung:
#     keine (Universum dedupliziert ohnehin, Listen werden sonst nur per
#     "in" genutzt).
# (2) ENTFERNUNG NACHWEISLICH UNGENUTZTER LEGACY-LISTEN (separat dokumentiert):
#     DAX40_TICKERS, MDAX_TICKERS, TECDAX_TICKERS, EUROSTOXX_TICKERS_LEGACY
#     (+ Alias EUROSTOXX_TICKERS), FTSE100_TICKERS, STOXX_EU_EXTRA und die
#     sieben master["markets"]-Gruppen dax40/mdax/tecdax/eurostoxx/intl_eu/
#     ftse100/stoxx_eu. Restsuche 24.09.2026: kein Leser des markets-Blocks
#     in 84 Code-Dateien aus 6 Repos. Die Listen waren schon zuvor bewusst
#     NICHT im Universum (ersetzt durch EU_ADR_TICKERS); die Gruppen enthielten
#     daher fast nur BEAR_DE_EU-Titel (dax40: 12 von 13). Output-Aenderung:
#     diese sieben Schluessel fehlen ab jetzt in master["markets"].
# Offen, NICHT Teil dieser Version: ex-IWV-Survivorship-Fix vermutlich
# inaktiv (_load_ex_iwv_tickers() sucht ausserhalb des Repos; Datei
# data/ex_iwv_tickers.csv existiert nicht) — separater Bug-Eintrag.
# v5.43.1 (16.09.2026): Backlog #64 final abgeschlossen — Validierungs-
# Baseline (Top-20/50/100/200-Overlap zwischen sCsp/sAtmna, Spearman/
# Pearson-Korrelation) als Docstring-Kommentar bei score_options_atmna()
# dokumentiert, s. dort. Reine Dokumentations-Ergaenzung, keine Code-
# Aenderung — Gewichtung von score_options_atmna() bewusst NICHT angepasst
# (Axel-Entscheidung nach Robustheitspruefung: niedrige Korrelation ist
# inhaltlich erwuenscht, kein Korrekturbedarf). weekly_income/collar
# bleiben unangetastet (Scope bewusst nicht wieder geoeffnet).
# v5.43.0 (16.09.2026): Backlog #64 — eigenstaendiger score_options_atmna(),
# nach Ontologie-Review-Entscheidung. Bisher teilte sich das options_atmna-
# Leaderboard den Score mit options_csp (top20("sCsp",50)) — bewusste
# Entscheidung vom 09.09.2026 ("Weg 1"), aber fuer die KANDIDATENBASIS
# gedacht (identische Screening-Kriterien EMA200/HVP/Earnings), nicht fuer
# die RANKING-Logik. Reviewer-Fund: score_options_csp() belohnt starkes
# Oversold (RSI<30, BB-Ausverkauf) massiv — passend fuer eine weit-OTM CSP
# (Delta 0.15-0.30 lt. ko-strategy-registry.js) mit viel Kurspuffer. Bei
# ATM/NA (Delta "ATM per Definition", kein Puffer lt. Registry) ist ein
# bereits stark ausverkaufter Titel STRUKTURELL RISKANTER, nicht attraktiver
# — Assignment ist schon wahrscheinlich, Management laeuft ueber aggressive
# Fruehausstiege/3-Stufen-Rollsystem statt Praemienpuffer.
#
# Fix, zweiteilig:
#   1. _options_base_candidate_gates() — gemeinsame Gates (Earnings/EMA200/
#      HVP) aus score_options_csp() extrahiert, jetzt von beiden Score-
#      Funktionen genutzt (verhindert Divergenz zwischen den beiden Basis-
#      Kriterien-Saetzen — dasselbe Prinzip wie bei ko-strategy-registry.js
#      gestern: eine Quelle statt zwei unabhaengig gepflegte).
#   2. score_options_atmna() — NEU: Neutralitaets-/Stabilitaetsbonus statt
#      Oversold-Bonus (RSI-Sweet-Spot 40-60 statt <30, BB-Sweet-Spot 30-70%
#      statt <=20%, zusaetzlicher tightnessPct-Stabilitaetsbonus). Bewusst
#      KEINE reine Score-Umkehrung (Reviewer-Einwand: haette ueberkaufte
#      Titel bevorzugt, zu aggressiv) — Regime/HVP-Gewichtung identisch zu
#      CSP uebernommen, nur RSI/BB neu gewichtet.
#   weekly_income bleibt BEWUSST bei sCsp (kurzfristige CSP-Variante,
#   dieselbe Short-Put-Logik, kein konkreter Grund fuer eigene Ranking-
#   Logik). collar bleibt VORERST ebenfalls bei sCsp, aber explizit als
#   dokumentierte Wissensluecke markiert (Axel-Einwand): Collar ist
#   strukturell Long Stock + Protective Put + Covered Call, keine Short-
#   Put-Position — sCsp beantwortet moeglicherweise die falsche Frage.
#   Bewusst NICHT jetzt score_options_collar() gebaut (Scope-Disziplin).
#
#   VERIFIZIERT: score_options_csp() nach Refactor gegen 2000 randomisierte
#   Testfaelle byte-identisch zum Vorher-Stand (0 Abweichungen) — die
#   Reviewer-Vorgabe "score_options_csp() bleibt unveraendert" ist damit
#   nicht nur behauptet, sondern getestet. score_options_atmna() gegen drei
#   Beispielszenarien plausibilisiert (Extrem-Oversold: CSP=100/ATMNA=45;
#   Neutral+eng: CSP=50/ATMNA=100; Ueberkauft: CSP=30/ATMNA=5) — noch NICHT
#   gegen echte Live-Daten verifiziert, das zeigt erst der naechste Lauf.
# v5.42.3 (15.09.2026): dritte Fundstelle desselben alten Fence-Stripping-
# Bug-Patterns behoben — Master-Shortlist-KI-Enrichment (die "KI {sym}:
# Trigger=... SL=... CRV=..."-Zeilen) nutzte noch die alte, fragile Logik
# (`if text.startswith("```"): text.split('\n')[1:-1]`). Diese Stelle
# zeigte heute KEINE Live-Fehler (Prompt hat bereits "Antworte NUR mit dem
# JSON-Objekt — kein Markdown, kein Praeambel" — dieselbe starke Anweisung,
# die beim ersten Options-KI-Call auch fehlerfrei lief), aber derselbe
# strukturelle Bug war latent vorhanden. Fix: _extract_json_object() dafuer
# UND fuer enrich_options_watchlist_with_ai() gemeinsam genutzt — dazu von
# einer lokal verschachtelten Funktion auf Modulebene gehoben (vorher: in
# enrich_options_watchlist_with_ai() verschachtelt, nur dort aufrufbar).
# Vermeidet eine dritte Kopie desselben Codes (genau das Kopie-Drift-Muster,
# das in diesem Projekt bereits mehrfach dokumentiert Probleme verursacht
# hat). Gleiches Diagnose-Logging (roher Text bei Parse-Fehler) ergaenzt,
# konsistent mit den beiden anderen Call-Sites. max_tokens (400) und Prompt
# unveraendert gelassen — kein akuter Fehlerbefund, der das rechtfertigt.
# v5.42.2 (15.09.2026): Options-KI EIC-Layer — ZWEITE Iteration nach echtem
# Rohtext (Diagnose-Log aus v5.42.1 direkt live ausgewertet, s.u.). Die
# v5.42.1-Hypothese ("nur eine ueberschuessige Fence-Zeile") war FALSCH.
# Echter Rohtext zeigte zwei Muster, beide ausschliesslich beim zweiten
# Call (strike_prompt/EIC-Layer, NIE beim ersten): (a) valides JSON gefolgt
# von Fence + mehrzeiliger Herleitung (ACAD/PYPL/SHW/MFG/TRP/VICI) — die
# alte $-verankerte Fence-Regex griff nicht, da die Fence nicht am Textende
# stand; (b) Modell schreibt ausfuehrliche Herleitung VOR dem JSON, das
# knappe max_tokens=150-Budget war dann oft aufgebraucht, BEVOR ueberhaupt
# JSON generiert wurde (UNP/NSC/PLD/ADBE/ODFL/ENGIY/XLRE) — kein JSON im
# Response-Text auffindbar. Root Cause fuer beide: strike_prompt hatte,
# anders als der erste (fehlerfreie) Options-KI-Prompt, KEINE explizite
# "kein Markdown/keine Erlaeuterung"-Anweisung. Fix, zweiteilig:
#   1. strike_prompt um "Antworte AUSSCHLIESSLICH mit dem JSON-Objekt
#      selbst. Keine Herleitung, keine Erlaeuterung, kein Markdown, keine
#      Code-Fence, kein Text davor oder danach." ergaenzt (Root-Cause-Fix,
#      adressiert primaer Muster (b), spart nebenbei Tokens/Kosten, da das
#      Modell keine unerwuenschte Prosa mehr generiert).
#   2. _strip_json_fence() durch _extract_json_object() ersetzt (Klammer-
#      Extraktion statt Fence-Heuristik) — findet das erste vollstaendige,
#      klammerbalancierte JSON-Objekt unabhaengig von Position/Umgebung,
#      robuste Absicherung fuer Muster (a) und jede Kombination aus Prosa
#      vor/nach dem JSON. Gegen alle vier Muster-(a)-Rohtexte von heute
#      (PYPL/SHW/MFG/VICI) lokal getestet, alle vier parsen jetzt korrekt.
#   Muster (b) NICHT vorab testbar (kein JSON im geloggten Text vorhanden) —
#   ob der Prompt-Fix dafuer ausreicht, zeigt erst der naechste Live-Lauf.
#   max_tokens=150 bewusst NICHT erhoeht (kostenbewusst): bei entfernter
#   Prosa ist das Budget fuer das kompakte 4-Feld-JSON deutlich ausreichend.
# v5.42.1 (15.09.2026): Options-KI JSON-Fence-Fix. Nach dem max_tokens-Fix
# (v5.42.0) sank die Options-Watchlist-Fehlerquote von 12/50 auf 6/50, blieb
# aber bestehen — Live-Log zeigte bei ALLEN verbleibenden Fehlern dasselbe
# Muster: "Extra data: line 7 column 1", nahezu identischer Char-Offset
# (93-96) UNABHAENGIG vom Ticker (MSFT/DE/NOW/NUE/NICE/IYW). Root Cause:
# enrich_options_watchlist_with_ai()s Fence-Stripping
# (`if text.startswith("```"): text.split('\n')[1:-1]`) entfernte eine
# Markdown-Fence nur, wenn Text MIT einer oeffnenden Fence begann UND eine
# schliessende als letzte Zeile hatte — beides zusammen zwingend. Die
# betroffenen Antworten hatten trotz expliziter Prompt-Anweisung ("kein
# Markdown") offenbar NUR eine schliessende ```-Zeile ohne oeffnende Fence;
# die alte Bedingung griff nicht, json.loads() parste das valide JSON
# korrekt, stiess danach aber auf die uebrig gebliebene Fence-Zeile. NICHT
# gegen den rohen API-Response-Text verifiziert (nur gegen das Fehlerbild
# rekonstruiert) — daher als Hypothese mit starker Indizienlage behandelt,
# nicht als bestaetigter Fakt. Fix: neue _strip_json_fence()-Hilfsfunktion,
# entfernt oeffnende und schliessende Fence unabhaengig voneinander (beide
# optional), lokal getestet gegen alle vier Kombinationen (keine/nur-
# oeffnend/nur-schliessend/beide). NOCH NICHT LIVE VERIFIZIERT — deshalb
# zusaetzlich Diagnose-Logging ergaenzt: bei einem verbleibenden Parse-
# Fehler wird jetzt der rohe Response-Text (bis 500 Zeichen) mitgeloggt,
# bevor die Exception weitergereicht wird — damit ein naechster Fund (falls
# einer bleibt) auf echtem Text statt einer weiteren Hypothese basiert.
# v5.42.0 (15.09.2026): ZWEI Fixes nachtraeglich versioniert — beide bereits
# committet/live, aber ohne diese Konstante mitzuziehen (exakt das in der
# Warnung unten beschriebene Wiederholungsmuster, hier zum dritten Mal
# passiert: v5.31.0-v5.36.0, dann diese beiden). Uebergabeprotokoll-Header
# wird um einen expliziten Versionierungs-Pflicht-Hinweis ergaenzt (Axel-
# Entscheidung, 15.09.2026), um das strukturell abzustellen.
#   1. sUaq-Fix (Commit a49c4576, mittags): score_underlying_assignment_
#      quality() lief in build_leaderboards() vor dem Fundamental-Enrichment
#      -> sUaq war fuer 100% der Kandidaten in allen 13 top20()-basierten
#      Leaderboards hart 0 (Gate schlug immer zu, da peForward/pb/fcfYield/
#      ownerEarningsYield zu diesem Zeitpunkt noch None), zusaetzlich nie
#      auf results[] zurueckgeschrieben -> bei long_dividend/long_value
#      sogar None statt 0. Fix: sUaq nach dem Enrichment fuer alle
#      results[] neu berechnen und auf r selbst schreiben, bereits gebaute
#      Leaderboard-Eintraege nachsynchronisieren. LIVE VERIFIZIERT (zwei
#      unabhaengige GHA-Laeufe, 15.09. 12:56 und 14:46 Uhr, jeweils gegen
#      die heruntergeladene master_market_data.json geprueft: echte
#      Wertstreuung 0/10/13/14/18/25/28/31/37/38/43/46/52/53/55 statt
#      durchgaengig 0).
#   2. Options-KI max_tokens-Fix (Commit folgt): enrich_options_watchlist_
#      with_ai() nutzte max_tokens=500 fuer ein Antwortschema (bis zu 4
#      positiveFactors + 3 riskFactors + 3 requiredChecks + modelParamRange
#      + note, deutschsprachig), das im echten Lauf regelmaessig abriss —
#      12/50 Kandidaten (24%) scheiterten am json.loads() mit "Unterminated
#      string"/"Extra data"/"Expecting value" (Log-Fund 15.09., 14:52-14:54
#      Uhr: ACAD/UNP/NSC/DUK/PLD/VICI/ADBE/PYPL/SHW/ODFL/VOD/ENGIY),
#      Kandidat blieb dann ganz ohne ki/ki_eic-Feld im Output. Fix:
#      max_tokens auf 1000 angehoben (max_tokens ist eine Obergrenze, kein
#      Zielwert — Kosten steigen nur fuer die zuvor abgeschnittenen Faelle).
#      NOCH NICHT LIVE VERIFIZIERT — naechster force_regenerate-Lauf sollte
#      die Fehlerquote gegen 0 zeigen.
#

# war byte-identisch ZWEIMAL definiert (Fund beim MCM-PARITAET-KONZEPT.md-
# Review, urspruenglicher Sprint 21.07.2026). Pythons Late-Binding nutzte
# ohnehin durchgaengig die spaetere der beiden Kopien — funktional folgenlos,
# aber Drift-Risiko: eine kuenftige Bearbeitung nur der ersten Kopie (z.B.
# weil ein Editor beim Suchen die erste Fundstelle zeigt) haette beide
# Definitionen unbemerkt auseinanderlaufen lassen, ohne Fehler oder Absturz.
# Erste Kopie entfernt, durch Verweis-Kommentar ersetzt. Herkunft des
# Duplikats unklar, vermutlich ein Merge-/Copy-Paste-Rest aus der MCM-
# Paritaets-Historie (mehrere Nachzug-Runden, s. v5.13.0/v5.14.0/v5.36.5
# unten). Rein strukturelle Aenderung, keine Verhaltensaenderung.
#
# v5.40.0 (31.08.2026): VVIX/SKEW-Kanonisierung (Prioritaet 2 aus Uebergabe-
# protokoll 30.08. §8/§4.3) — Pendant zum VIX-Fix aus v5.39.0. Der v5.39.0-
# Root-Cause-Fix (fetch_mse_history()-Intersection-Kopplung) schuetzt VIX/
# VVIX/SKEW zwar bereits gemeinsam, aber nur VIX bekam zusaetzlich eine
# unabhaengige Live-Einzelwert-Kanonisierung in calc_macro_zscores() — VVIX/
# SKEW hingen fuer 'current' weiterhin ausschliesslich an vals[-1] der
# 252T-Historie, ohne Gegenprobe. Neue Funktion fetch_vvix_skew_live()
# (^VVIX/^SKEW einzeln per yfinance, analog fetch_vix_term(), aber ohne
# Ratio/Spread/Contango-Konzept — nur Einzelwerte). calc_macro_zscores()
# bekommt neuen optionalen Parameter vvix_skew_term; 'current' fuer beide
# Serien kommt jetzt kanonisch von dort, Z-Score/Perzentil weiterhin aus der
# 252T-Verteilung, aber gegen den kanonischen Wert berechnet — identisches
# Muster wie beim VIX-Fix. Log-Warnung bei >10% Abweichung, nicht
# blockierend. Kanonisierung laeuft VOR dem SKEW/VVIX-Divergenz-Detektor,
# der damit ebenfalls auf den kanonischen Z-Scores basiert. Weiterhin offen
# (§4.3, bewusst nicht Teil dieses Fixes): Client/Server-Aufspaltung
# #m-vix + ~40 UI-Stellen — separater, groesserer Architektur-Punkt.
# v5.39.0 (30.08.2026): VIX-Single-Source-of-Truth-Fix (Axel-Fund, MB-Text
# zitierte "18.77" vs. "14.43" im selben Fliesstext). Root Cause (belegt per
# GHA-Log vom 29.08.2026 10:25 UTC): fetch_mse_history() bildete die
# VIX/VVIX/SKEW-Kern-Schnittmenge bisher GEGEN ^VIX3M mit -- an diesem Lauf
# lieferte ^VIX3M nur 147 statt 176-177 Tage und zog dadurch VIX/VVIX/SKEW
# faelschlich auf ein ~1 Monat aelteres gemeinsames Enddatum zurueck (VIX
# zeigte 18.77 statt des tatsaechlichen 14.43 -- 30% Abweichung, direkt in
# KI-Prompts gelandet). Zwei Fixes: (1) Kern-Schnittmenge nur noch ueber
# VIX/VVIX/SKEW, ^VIX3M/vixRatio bekommt eigene Tag-fuer-Tag-Zuordnung ohne
# Rueckwirkung auf die anderen drei Serien. (2) calc_macro_zscores(): 'current'
# fuer VIX kommt jetzt kanonisch aus dem einfacheren, unabhaengigen
# fetch_vix_term()-Live-Fetch statt aus vals[-1] der Intersection-Historie;
# Z-Score/Perzentil weiterhin aus der 252T-Verteilung, aber gegen diesen
# kanonischen Wert berechnet. Log-Warnung bei >10% Abweichung zwischen altem
# und kanonischem Wert, nicht blockierend. Live gegen echte Yahoo-Daten
# verifiziert (isolierte Funktionsextraktion + Ausfuehrung, s. Session
# 30.08.2026): 'current' stimmt danach exakt mit vix_term.vix ueberein.
# Betrifft dieselbe Fehlerklasse wie die wiederholten VIX3M-Squeeze-Bugs vom
# 16./19.08.2026 (s.u.) -- diesmal die Intersection-Kopplung selbst, nicht
# der einzelne Fetch.
# v5.37.2 (23.08.2026): IWV-Holdings-Update (Jul 24 -> Aug 20, 2026) + Fix
# fuer Namens-Matching in build_sector_holdings()/_resolve(): iShares hat die
# IWV-Namenskonvention systematisch geaendert (INC/CORP/CORPORATION aus ~49%
# der 2.579 Namen entfernt). Bei "X INC CLASS A" -> "X CLASS A"-Faellen (122
# betroffene Ticker, u.a. ROKU/CLOUDFLARE/GITLAB/MONGODB/DOORDASH/REDDIT/
# MASTERCARD) brach das bisherige 15-Zeichen-Substring-Matching, weil INC/CORP
# genau vor der Cut-Grenze saß -- waere ohne Fix eine stille Verschlechterung
# der Match-Rate gewesen (bislang 93%, s. Run #125). Neue _norm()-Hilfsfunktion
# entfernt Rechtsform-Suffixe (INC/CORP/CORPORATION/LTD/PLC) vor dem Substring-
# Vergleich, als zusaetzlicher Fallback NACH dem bisherigen unnormalisierten
# Vergleich (Abwaertskompatibel). 120/122 Faelle dadurch geloest -- 2 Restfaelle
# (SEI: Solaris Oilfield->Energy Infrastructure, BEN: Franklin Resources->
# Templeton) sind echte Firmenumbenennungen, kein Matching-Bug, ggf. spaeter
# MANUAL_NAME_MAP-Eintrag noetig falls sie als unresolved auftauchen.
# v5.37.1 (23.08.2026): Aufraeumen nach regime_v2-Umstellung. Beide toten
# determine_mse_regime()-Bloecke (inkl. _mse_z_score()/_mse_percentile_rank()/
# _MSE_LOOKBACK/_MSE_THRESHOLDS, je 128 Zeilen) entfernt -- seit v5.37.0 ohne
# Aufrufstelle. Veraltete, sich selbst widersprechende Kommentare an beiden
# classify_regime_v2()-Aufrufstellen (Stand 19.08.2026, verwiesen noch auf
# das geloeschte determine_mse_regime()-Docstring) konsolidiert. [SNAPSHOT-
# DIAG]-Truncation-Diagnose-Logging vom 21.08.2026 entfernt (laut eigenem
# Kommentar nur fuer 1-2 Laeufe gedacht, Zweck erfuellt). Rein kosmetisch,
# keine Verhaltensaenderung.
# v5.37.0 (23.08.2026): regime_v2 UIQ-weit uebernommen (s. Nachtrag
# UIQ-Suite/docs/REGIME-BACKTEST-VALIDIERUNG.md). Neue Funktion
# classify_regime_v2() (VIX3M/VIX-Ratio + VIX-Level + validierte
# GEX<0-Override-Regel) ersetzt sowohl den bisherigen market_regime_str-
# Block als auch determine_mse_regime() (Python-Port des 5-Faktor-Modells,
# 19.08.2026, verworfen) — Server nutzt jetzt nur noch eine Formel, deckt
# sich mit ko-market-state.js v2.4 (Client). Grund: faire Neuvalidierung
# aller drei bis dahin konkurrierenden Regime-Berechnungen auf identischer
# CBOE-Primaerdatenbasis zeigte regime_v2 als durchgaengig mindestens
# gleichwertig, bei BULL_FRAGILE klar ueberlegen. Alte
# determine_mse_regime()-Funktionsdefinitionen (beide Kopien, s.
# 22.08.-Protokoll "Funktions-Duplikate") bewusst NICHT geloescht — toter
# Code, keine Aufrufstelle mehr, Entfernen ist unkritisches spaeteres
# Aufraeumen, kein Funktionsrisiko. Noch NICHT live verifiziert.
# v5.12.4 (19.07.2026): SECTOR_ETF_LIST auf alle 10 ETFs erweitert
# (XLP/XLC/XLB fehlten — waren nicht in der Liste trotz vorhandener Dateien).
# v5.12.3 (19.07.2026): SSGA-US-Download deaktiviert — US-Format inkompatibel
# mit EMEA-Parser (CUSIP/SEDOL in Spalte 2 statt Security Name). Ausschliesslich
# lokale EMEA-UCITS-Dateien (data/holdings_{ETF}.xlsx). Root Cause Run#123:
# Download-Versuch erfolgreich (GHA erreicht ssga.com), aber falsches Format.
# v5.12.2 (19.07.2026): parse_ssga_holdings_xlsx() auf EMEA-UCITS-Format umgestellt
# (kein Ticker-Feld, openpyxl statt pandas, Header Zeile 5, Daten ab Zeile 6).
# build_sector_holdings(): MANUAL_NAME_MAP + IWV-Name-Matching statt
# resolve_company_name_to_ticker(). Alle 10 Sektor-ETF-xlsx committed
# (XLK/XLF/XLE/XLV/XLI/XLY/XLP/XLU/XLC/XLB). Match-Rate 149/150.
# v5.12.1 (19.07.2026): Regime-Bug-Fix in score_options_collar() —
# market_regime_str (MSE) statt r["regime"] (Ticker-Markov). market_regime_str-Berechnung
# vor options_candidates-Loop verschoben (war Zeile ~5370, Loop bei ~5231).
# v5.12.0 (19.07.2026): score_options_collar() — Collar/Protective-Put-Score 0-100.
# Neue Funktion nach demselben Muster wie score_options_csp/cc/spread.
# Regime-Gate: BULL_FRAGILE=+50 (Priorität 1, identifizierte Lücke in Regime-Coverage-Analyse),
# NEUTRAL=+20, STRESS_UNSTABLE/bear=return 0. RSI-Überdehnung als Absicherungsbedarf-Proxy.
# HVP-Fenster 25-65 ideal (Put nicht zu teuer), ATR/Preis-Ratio als Kosten-Proxy.
# Eingebaut in: Output-Dict (scoreCollar), optsScore (max aller 4 Scores),
# apply_macro_risk_overlay (Collar +20% bei GEX<0, Collar NICHT gedämpft bei IOS-Kapitalschutz).
# Frontend: index.html v375 — Collar-Tab im Options-Deck-Board + Chip-Anzeige.

# yfinance für Marktdaten
try:
    import yfinance as yf
except ImportError:
    os.system("pip install yfinance --quiet")
    import yfinance as yf

# Thread-Safety für yfinance
try:
    yf.set_tz_cache_path(None)
except AttributeError:
    pass  # Ältere yfinance-Version ohne diese Methode
except Exception:
    pass

import socket

# Pattern/Entry-Engine (10.07.2026, Pine-Script-Review) — echte VCP/Pocket-Pivot/
# Darvas-Mustererkennung + Entry-Timing. Datei liegt im selben Repo (Root-Ebene).
try:
    from ios_pattern_entry_engine import score_pattern_setup, score_entry_timing
    _PATTERN_ENGINE_AVAILABLE = True
except ImportError as _e:
    logging.getLogger(__name__).warning(f"ios_pattern_entry_engine nicht ladbar: {_e}")
    _PATTERN_ENGINE_AVAILABLE = False
socket.setdefaulttimeout(30)  # 30s: genug für 2y-Downloads, aber keine ewigen Hänger

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("aggregator")

# v5.50.0 (#107, minimal): Herkunft des letzten Rueckgabewerts von get_last_trading_day():
# "spy" = Datum der letzten SPY-Tageskerze, "fallback_today" = Kalenderdatum nach Abruffehler.
# Landet als meta.last_trading_day_source im Master; das Morning Briefing verlangt "spy".
_LAST_TRADING_DAY_SOURCE = None


def get_last_trading_day():
    """
    Bestimmt den letzten echten US-Handelstag.
    Berücksichtigt Wochenenden und US-Feiertage via yfinance SPY-Daten.
    Rueckgabewert unveraendert; Herkunft in _LAST_TRADING_DAY_SOURCE (v5.50.0, #107).
    """
    global _LAST_TRADING_DAY_SOURCE
    try:
        spy = yf.download("SPY", period="5d", interval="1d",
                          auto_adjust=True, progress=False, threads=False)  # Fix: 10d→5d, socket timeout greift
        if spy is not None and len(spy) > 0:
            last_date = spy.index[-1].date()
            log.info(f"  Letzter Handelstag (via SPY): {last_date}")
            _LAST_TRADING_DAY_SOURCE = "spy"
            return last_date
    except Exception as e:
        log.warning(f"  get_last_trading_day Fehler: {e}")
    from datetime import date
    _LAST_TRADING_DAY_SOURCE = "fallback_today"
    log.warning("  get_last_trading_day: Rueckfall auf Kalenderdatum (last_trading_day_source=fallback_today)")
    return date.today()

def validate_data_freshness(results):
    """
    Prüft ob die geladenen Daten vom letzten Handelstag stammen.
    Warnt wenn Daten veraltet sind (z.B. nach Feiertag).

    FIX (13.09.2026, Claude+Axel, Fund waehrend Verifikation von Run #301):
    frueher wurde hier gegen r['updated'] verglichen — das ist aber der
    Verarbeitungszeitpunkt (datetime.now(utc) beim process_ticker()-Aufruf,
    s. process_ticker()), NICHT das Datum der zugrunde liegenden Kursdaten.
    Dadurch konnte diese Funktion strukturell nie echte Datenstaende pruefen
    (ein Ticker mit veralteten Kerzen bekommt trotzdem ein druck-frisches
    'updated', da das Feld unabhaengig vom Kerzeninhalt gesetzt wird) UND
    schlug an jedem Nicht-Handelstags-Lauf (Wochenende/manueller Trigger)
    fuer JEDEN Ticker gleichzeitig fehl, da 'now' dann nie mit last_trading_day
    uebereinstimmt (0/735 aktuell am 13.09.2026 bei einem Sonntagslauf, obwohl
    die Daten selbst in Ordnung waren). Jetzt gegen r['_dataAsOf'] verglichen
    (echtes Datum der letzten Kerze aus hist_df, s. process_ticker()) — das
    ist wetterunabhaengig vom Verarbeitungszeitpunkt und prueft damit
    tatsaechlich, was die Funktion laut Docstring pruefen soll.
    """
    last_trading_day = get_last_trading_day()
    stale_count = 0
    fresh_count = 0

    for r in results:
        if r.get('_dataAsOf'):
            try:
                data_date = r['_dataAsOf'][:10]  # YYYY-MM-DD
                if data_date == str(last_trading_day):
                    fresh_count += 1
                else:
                    stale_count += 1
            except:
                pass

    log.info(f"  Datenfreshe: {fresh_count} aktuell · {stale_count} veraltet")
    log.info(f"  Letzter Handelstag: {last_trading_day}")

    # Warnung wenn mehr als 20% der Daten nicht vom letzten Handelstag
    if stale_count > 0 and (stale_count / max(fresh_count + stale_count, 1)) > 0.2:
        log.warning(f"  ⚠ Viele veraltete Daten — möglicher Feiertag oder Datenproblem!")

    return str(last_trading_day)


# D26-Diagnose (v5.48.0): Schwelle fuer die Lauf-Flags (Anteil der US-Ticker, in %).
# Archiv (182 Snapshots, 06.10.2026): LAST_ROW_INCOMPLETE 26 Laeufe bei 91,8-97,5 %, alle
# uebrigen <= 7,9 %, dazwischen kein Lauf; LABEL_AHEAD (seit 13.09.) 11 Laeufe bei 100 %,
# uebrige <= 2,6 %. 50 % liegt in beiden Faellen in der Mitte der Luecke.
DATA_INTEGRITY_FLAG_SHARE_PCT = 50.0


def calc_data_integrity(results, last_trading_day):
    """D26-Diagnose (v5.48.0) — REIN BEOBACHTEND, reine Funktion (veraendert `results` nicht).

    Fasst je Lauf zusammen:
      lastRowIncomplete.us / .nonUs  Anteil der Ticker mit `_lastRowIncomplete == True`
                                     (US = homeMarket 'US', ohne SPY; Nicht-US getrennt, weil dort die
                                     unvollstaendige Zeile laenger bleibt und kein Lauf-Flag ausloest)
      lastRowIncomplete.spy          SPY-Flag (True/False/None)
      labelAheadOfTickerData.us      Anteil der US-Ticker mit `_dataAsOf != last_trading_day`
    flags (nur Beobachtung, KEINE Ursachenaussage):
      LAST_ROW_INCOMPLETE            SPY-Flag gesetzt ODER US-Anteil >= DATA_INTEGRITY_FLAG_SHARE_PCT
      LABEL_AHEAD_OF_TICKER_DATA     US-Anteil >= DATA_INTEGRITY_FLAG_SHARE_PCT
    Es gibt weder Gate noch Korrektur; die Funktion wird in main() nur protokolliert und in
    meta.data_integrity abgelegt. Jede Ausnahme -> leeres Ergebnis ohne Flags."""
    out = {
        "schema": "data_integrity/1",
        "lastRowIncomplete": {
            "us":    {"n": 0, "of": 0, "sharePct": None},
            "nonUs": {"n": 0, "of": 0, "sharePct": None},
            "spy":   None,
        },
        "labelAheadOfTickerData": {"us": {"n": 0, "of": 0, "sharePct": None}},
        "flags": [],
    }
    try:
        us = out["lastRowIncomplete"]["us"]
        non = out["lastRowIncomplete"]["nonUs"]
        ahead = out["labelAheadOfTickerData"]["us"]
        ltd = str(last_trading_day)[:10] if last_trading_day else None
        for r in (results or []):
            if not isinstance(r, dict):
                continue
            flag = r.get("_lastRowIncomplete")
            if r.get("sym") == "SPY":
                out["lastRowIncomplete"]["spy"] = flag if isinstance(flag, bool) else None
                continue
            is_us = (r.get("homeMarket") or "US") == "US"
            grp = us if is_us else non
            if isinstance(flag, bool):
                grp["of"] += 1
                grp["n"] += 1 if flag else 0
            if is_us and ltd and r.get("_dataAsOf"):
                ahead["of"] += 1
                ahead["n"] += 1 if str(r["_dataAsOf"])[:10] != ltd else 0
        for g in (us, non, ahead):
            g["sharePct"] = round(100.0 * g["n"] / g["of"], 1) if g["of"] else None
        if out["lastRowIncomplete"]["spy"] is True or \
                (us["sharePct"] is not None and us["sharePct"] >= DATA_INTEGRITY_FLAG_SHARE_PCT):
            out["flags"].append("LAST_ROW_INCOMPLETE")
        if ahead["sharePct"] is not None and ahead["sharePct"] >= DATA_INTEGRITY_FLAG_SHARE_PCT:
            out["flags"].append("LABEL_AHEAD_OF_TICKER_DATA")
    except Exception:
        return {"schema": "data_integrity/1", "flags": []}
    return out

# ── TICKER UNIVERSUM ──────────────────────────────────────────────────────────
# Phase C (24.09.2026): Einzige Quelle der Wahrheit fuer alle statischen
# Ticker-Listen und Sektor-Watchlists ist ticker_master.py (gleiches Verzeichnis).
# Die Listennamen unten bleiben als abgeleitete Kompatibilitaetsschicht erhalten
# — NICHT hier editieren, sondern in ticker_master.py (Governance s. dort).
import ticker_master as _TM

# ══════════════════════════════════════════════════════════════════════════════
# TICKER UNIVERSUM v3.0  (~600 Titel)
# Struktur: US-Aktien | DE/EU Aktien | FTSE Non-US | Sektor-ETFs US+ExUS | Crypto
# Datenquelle: Yahoo Finance (Xetra .DE fuer DE/EU — beste Datenqualitaet)
# ══════════════════════════════════════════════════════════════════════════════

# ── US LARGE/MID CAP (S&P500 Kern + Nasdaq Wachstum) ─────────────────────────
SP500_TICKERS = _TM.derive_list("SP500_TICKERS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

NASDAQ100_EXTRA = _TM.derive_list("NASDAQ100_EXTRA")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# ── ENTFERNT (Phase C, 24.09.2026): DAX40_TICKERS, MDAX_TICKERS, TECDAX_TICKERS,
# EUROSTOXX_TICKERS_LEGACY (+ Alias EUROSTOXX_TICKERS), FTSE100_TICKERS,
# STOXX_EU_EXTRA — nachweislich ungenutzte Legacy-Listen. Sie wurden schon
# vorher NICHT ins Universum eingebunden (bewusst durch EU_ADR_TICKERS ersetzt,
# s.u.) und speisten nur sieben Gruppen im master["markets"]-Block (dax40, mdax,
# tecdax, eurostoxx, intl_eu, ftse100, stoxx_eu), fuer die in 84 Code-Dateien
# aus 6 Repos (ko-aggregator, UIQ-Suite, axel-scanner, ko-modules, workers,
# ko-sync) kein Leser existiert. Befund dazu: die "dax40"-Gruppe bestand zu 12/13
# aus BEAR_DE_EU_TICKERS (irrefuehrend). Details: Changelog v5.44.0 bei
# AGGREGATOR_VERSION. Wiederaufnahme deutscher Heimatboersen-Titel ins Universum
# waere ein eigenes Feature (dann als Daten in ticker_master.py).


# ── EU BLUE CHIPS — US-gelistete ADRs (Options-faehig, liquid) ───────────────
# Ersetzt DAX40, MDAX, TecDAX, EuroStoxx, FTSE100, STOXX_EU_EXTRA im Universum.
# Nur US-gelistete Ticker: NYSE/NASDAQ-ADRs oder primär US-notierte Titel.
# Quelle: OTC Markets / NYSE ADR-Datenbank — geprüft auf Optionsliquidität.
EU_ADR_TICKERS = _TM.derive_list("EU_ADR_TICKERS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# ── FTSE ALL-WORLD NON-US TOP 150 ─────────────────────────────────────────────
# ADRs (US-listed) bevorzugt — bessere yfinance-Datenqualitaet
# Heimatboersen als Fallback fuer Titel ohne liquides ADR
INTL_TIER1 = _TM.derive_list("INTL_TIER1")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# ── SEKTOR-ETFs USA (2-5 pro Sektor) ─────────────────────────────────────────
# Breite Markt-Benchmarks
SECTOR_ETFS_BROAD = _TM.derive_list("SECTOR_ETFS_BROAD")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# US Sektoren (SPDR XL-Familie + Alternativen)
SECTOR_ETFS_US = _TM.derive_list("SECTOR_ETFS_US")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# Ex-US Sektoren (iShares / Vanguard international)
SECTOR_ETFS_EXUS = _TM.derive_list("SECTOR_ETFS_EXUS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# Zusammengefasst (fuer Aggregator)
SECTOR_ETFS = list(dict.fromkeys(
    SECTOR_ETFS_BROAD + SECTOR_ETFS_US + SECTOR_ETFS_EXUS
))

# ── KRYPTO ────────────────────────────────────────────────────────────────────
CRYPTO_TICKERS = _TM.derive_list("CRYPTO_TICKERS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# ── SEKTOR-WATCHLISTEN (fuer Deep-Dive & EIC-Vorschlaege) ────────────────────
SECTOR_WATCHLISTS = _TM.derive_sector_watchlists()  # Phase C (24.09.2026): Zuordnung + Reihenfolge -> ticker_master.py

# ── SEKTOR-TAG-INDEX (automatisch abgeleitet, NICHT manuell pflegen!) ─────────
# Invertierung von SECTOR_WATCHLISTS: {ticker → [sektoren]}.
# Zwischenstufe auf dem Weg zu TICKER_SECTOR_MAP als einziger Wahrheitsquelle.
#
# GOVERNANCE — NEUE TICKER AUFNEHMEN:
#   (Phase C, 24.09.2026) Ticker/Sektor-Zuordnung in ticker_master.py pflegen —
#   SECTOR_WATCHLISTS und TICKER_SECTOR_TAG werden automatisch abgeleitet.
#   KEIN manueller Eintrag hier nötig — diese Variable nie direkt editieren!
#
# ERLEDIGT (Phase C, 24.09.2026): ticker_master.py ist der Single Source of
#   Truth (ticker-zentrisch: Listen- UND Sektor-Zugehoerigkeit je Ticker).
TICKER_SECTOR_TAG = {}
for _sector, _tickers in SECTOR_WATCHLISTS.items():
    for _t in _tickers:
        TICKER_SECTOR_TAG.setdefault(_t, []).append(_sector)

# ── SECTOR_WATCHLISTS-VERSION (UIQ Spec v1.2, §3, 14.09.2026, Claude+Axel) ─────
# Ersetzt die bisherigen informellen Datums-Kommentare ("v4.2", "v4.7" im
# Kommentartext oben) durch eine tatsaechlich abfragbare Version, die pro
# Ticker mitgefuehrt wird (Feld "sectorTagVersion", s. process_ticker()).
# Zweck: nachvollziehen koennen, unter welcher Kategorisierung ein Ticker
# an einem bestimmten Datum eingestuft wurde -- wichtig, sobald
# SECTOR_WATCHLISTS sich aendert (Ticker verschoben/ergaenzt/entfernt),
# damit historische Daten nicht rueckwirkend semantisch umgedeutet werden.
# Bei jeder inhaltlichen Aenderung an SECTOR_WATCHLISTS hochzaehlen.
SECTOR_WATCHLISTS_VERSION = _TM.SECTOR_WATCHLISTS_VERSION  # Phase C: Wert ("4.7") wird jetzt in ticker_master.py gepflegt

# ── RS-REFERENZ ETFs fuer Sektor Relative-Staerke ─────────────────────────────
RS_SECTOR_ETFS = _TM.derive_list("RS_SECTOR_ETFS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py



# ── BEAR-KANDIDATEN US (Momentum/Hype-Titel mit hohem Rückschlagpotenzial) ───
BEAR_US_TICKERS = _TM.derive_list("BEAR_US_TICKERS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

# ── BEAR-KANDIDATEN DE/EU (Zykliker, Immobilien, Hochverschuldete) ───────────
BEAR_DE_EU_TICKERS = _TM.derive_list("BEAR_DE_EU_TICKERS")  # Phase C (24.09.2026): Inhalt, Reihenfolge und Kommentare -> ticker_master.py

def fetch_approved_extra_tickers():
    """Liest vom Frontend vorgeschlagene + per Admin-Review freigegebene Ticker
    aus Cloudflare KV (Key: approved_extra_tickers, geschrieben vom ko-ai Worker
    nach /extra-tickers/approve). Erweitert die feste Ticker-Universe NEU
    (30.06.2026) — siehe ko-ai-worker.js für den Review-Workflow.
    Fehlerfall (KV nicht erreichbar, keine Credentials, leere Liste): gibt
    einfach [] zurück, bricht den Lauf NICHT ab — fest codierte Listen bleiben
    die verlässliche Grundlage."""
    account_id = os.environ.get("CF_ACCOUNT_ID")
    api_token  = os.environ.get("CF_API_TOKEN")
    ns_id      = os.environ.get("CF_KV_NS_ID")
    if not all([account_id, api_token, ns_id]):
        return []

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/storage/kv/namespaces/{ns_id}/values/approved_extra_tickers"
    headers = {"Authorization": f"Bearer {api_token}"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            log.info(f"  Keine approved_extra_tickers in KV (Status {r.status_code}) — übersprungen.")
            return []
        entries = r.json()
        if not isinstance(entries, list):
            return []
        syms = [e.get("sym") for e in entries if isinstance(e, dict) and e.get("sym")]
        if syms:
            log.info(f"  ✅ {len(syms)} Extra-Ticker aus Admin-Review-KV übernommen: {', '.join(syms[:20])}{' ...' if len(syms) > 20 else ''}")
        return syms
    except Exception as e:
        log.warning(f"  Extra-Ticker-Abruf fehlgeschlagen (nicht kritisch): {e}")
        return []


def _load_ex_iwv_tickers() -> list:
    """Lädt herausgefallene IWV-Ticker aus data/ex_iwv_tickers.csv.
    Diese werden weiter getracked (Survivorship-Bias-Fix, SWOT T3, 07.08.2026).
    Gibt Liste von Ticker-Strings zurück.
    """
    import csv as _csv
    ex_path = Path(__file__).parent.parent / 'data' / 'ex_iwv_tickers.csv'
    if not ex_path.exists():
        return []
    ex_tickers = []
    try:
        with open(ex_path, newline='', encoding='utf-8') as fh:
            reader = _csv.DictReader(fh)
            for row in reader:
                t = (row.get('Ticker') or '').strip()
                if t:
                    ex_tickers.append(t)
    except Exception as e:
        log.warning(f'[ex_iwv] Fehler beim Laden: {e}')
    return ex_tickers


def build_ticker_universe():
    seen = set()
    result = []
    # Ex-IWV Ticker laden (Survivorship-Bias-Fix, SWOT T3, 07.08.2026)
    ex_iwv = _load_ex_iwv_tickers()
    if ex_iwv:
        log.info(f'  [ex_iwv] {len(ex_iwv)} herausgefallene IWV-Ticker weiter getracked')
    # Alle Quellen zusammenführen
    # Phase C (24.09.2026): statischer Teil kommt aus ticker_master.py, in
    # exakt der bisherigen Reihenfolge (SP500 + NASDAQ100_EXTRA + EU_ADR +
    # BEAR_US + BEAR_DE_EU + INTL_TIER1 + SECTOR_ETFS + CRYPTO + Sektor-
    # Watchlists). Laufzeitquellen (KV-Extras, ex-IWV) und der BAD_SYMS-Filter
    # bleiben bewusst HIER (Master = statische Konfiguration).
    all_sources = (
        _TM.static_universe_candidates() +
        # NEU (30.06.2026): per Fibo-Tab vorgeschlagene + admin-freigegebene Ticker
        fetch_approved_extra_tickers() +
        # SWOT T3 (07.08.2026): ex-IWV Ticker weiter tracken
        ex_iwv
    )
    # Filter: keine leeren Strings, keine bekannt ungueltige Symbole
    # Fix Gemini: Doppelte BAD_SYMS zusammengeführt (zweite Zeile überschrieb erste)
    BAD_SYMS = {"CS","SAMSUNG","SoftBank","CSCO.DE","SDAX.DE","MDNT.DE",
                "STRN.DE","SKB.DE","SLT.DE","ARND.DE","SSNLF","2330.TW",
                "9988.HK","0700.HK","3690.HK","1810.HK",
                "STLAM.MI","WDP.BR","ARND.DE","GLPG.BR",  # schlechte Verfuegbarkeit
                "SPX.L","BME.L","MNG.L","SDAX",  # nicht eindeutig
                }  # Schlechte Yahoo-Daten
    for t in all_sources:
        if t and t not in seen and t not in BAD_SYMS:
            seen.add(t)
            result.append(t)
    return result

# ── TECHNISCHE INDIKATOREN ────────────────────────────────────────────────────

def ema(series, period):
    """Exponentiell gewichteter Durchschnitt."""
    k = 2.0 / (period + 1)
    result = [None] * len(series)
    # Initialisierung mit einfachem Durchschnitt
    valid_start = None
    for i, v in enumerate(series):
        if v is not None:
            valid_start = i
            break
    if valid_start is None:
        return result
    # Erster EMA = SMA der ersten `period` Werte
    if len([v for v in series[valid_start:valid_start+period] if v is not None]) < period:
        return result
    sma_vals = [v for v in series[valid_start:valid_start+period] if v is not None]
    result[valid_start + period - 1] = sum(sma_vals) / len(sma_vals)
    for i in range(valid_start + period, len(series)):
        if series[i] is not None:
            # Fix A: Wenn vorheriger EMA None (Datenlücke), hole letzten verfügbaren Wert
            prev_ema = next((result[j] for j in range(i-1, -1, -1) if result[j] is not None), None)
            if prev_ema is not None:
                result[i] = series[i] * k + prev_ema * (1 - k)
        else:
            # Datenlücke: letzten bekannten EMA weiterführen (kein None-Kaskaden-Bug)
            result[i] = result[i-1]
    return result

def sma(series, period):
    result = [None] * len(series)
    for i in range(period - 1, len(series)):
        window = [v for v in series[i-period+1:i+1] if v is not None]
        if len(window) == period:
            result[i] = sum(window) / period
    return result

def calc_rsi(closes, period=14):
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i-1]
        gains.append(max(delta, 0))
        losses.append(max(-delta, 0))
    if len(gains) < period:
        return None
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)

def calc_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return None
    trs = []
    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i-1]),
            abs(lows[i] - closes[i-1])
        )
        trs.append(tr)
    if len(trs) < period:
        return None
    return round(sum(trs[-period:]) / period, 4)

def calc_macd(closes, fast=12, slow=26, signal=9):
    if len(closes) < slow + signal:
        return None, None, None
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)
    macd_line = []
    for f, s in zip(ema_fast, ema_slow):
        macd_line.append(f - s if f is not None and s is not None else None)
    valid_macd = [v for v in macd_line if v is not None]
    if len(valid_macd) < signal:
        return None, None, None
    signal_line = ema(valid_macd, signal)
    if not signal_line or signal_line[-1] is None:
        return None, None, None
    macd_val    = valid_macd[-1]
    signal_val  = signal_line[-1]
    hist_val    = macd_val - signal_val
    return round(macd_val, 4), round(signal_val, 4), round(hist_val, 4)

def calc_obv_trend(closes, volumes, days=5):
    """OBV-Trend über `days` Bars. Positiv = bullisch."""
    if len(closes) < days + 1 or len(volumes) < days + 1:
        return None
    obv = 0
    obvs = [0]
    for i in range(1, len(closes)):
        if closes[i] > closes[i-1]:
            obv += volumes[i]
        elif closes[i] < closes[i-1]:
            obv -= volumes[i]
        obvs.append(obv)
    if len(obvs) < days + 1:
        return None
    trend = obvs[-1] - obvs[-(days+1)]
    # Gemini Bug C: Normalisierung auf Avg-Vol-20 → vergleichbar zwischen Titeln
    lookback_vol = min(20, len(volumes))
    avg_vol = sum(volumes[-lookback_vol:]) / lookback_vol if lookback_vol > 0 else 0
    if avg_vol and avg_vol > 0:
        return round(trend / avg_vol, 3)
    return trend

def calc_bb(closes, period=20, std_dev=2):
    """Bollinger Band Position (0-1)."""
    if len(closes) < period:
        return None
    window = closes[-period:]
    mid = sum(window) / period
    variance = sum((v - mid) ** 2 for v in window) / period
    std = math.sqrt(variance)
    if std == 0:
        return 0.5
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    price = closes[-1]
    bb_pos = (price - lower) / (upper - lower) if (upper - lower) != 0 else 0.5
    return round(max(0, min(1, bb_pos)), 3)

def calc_overheat(closes, highs, lows, ema200_val, atr_val):
    """Überhitzungs-Score (0-100)."""
    if ema200_val is None or atr_val is None or atr_val == 0:
        return 0
    price = closes[-1]
    dist_atr = (price - ema200_val) / atr_val
    score = 0
    if   dist_atr > 5: score += 40
    elif dist_atr > 4: score += 30
    elif dist_atr > 3: score += 20
    elif dist_atr > 2: score += 10

    rsi = calc_rsi(closes)
    if rsi:
        if   rsi > 80: score += 30
        elif rsi > 75: score += 20
        elif rsi > 70: score += 10
        elif rsi > 65: score += 5

    bb = calc_bb(closes)
    if bb:
        if   bb > 0.95: score += 30
        elif bb > 0.85: score += 15
        elif bb > 0.75: score += 5

    return min(100, score)


def calc_vcp(closes, highs, lows, ema150=None, ema200=None,
             swing_window=5, min_contractions=2, lookback=90, volumes=None):
    """VCP (Volatility Contraction Pattern, Minervini) — Sprint 1+2: Preis-Struktur + Volumen.
    Volumen-Bestätigung ergänzt (22.07.2026, Sprint 2, SUITE.md Backlog #18):
      vcpVolContraction: Volumen waehrend letzter Contraction vs. 20T-Schnitt (<0.6 = stark getrocknet)
      vcpBreakoutVol: volRatio des letzten Bars (Ausbruch-Bestaetigung)

    Methodik:
    1. Swing-Hochs/-Tiefs über ein gleitendes Fenster (swing_window) im
       Lookback-Bereich identifizieren (lokale Extrempunkte).
    2. Contractions = aufeinanderfolgende Hoch->Tief-Bewegungen, als
       prozentuale Korrektur berechnet.
    3. Toleranz-Regel (Axel-Entscheidung 14.07.2026): NICHT streng monoton
       (nicht "jede Contraction < vorherige"), sondern "letzte Contraction <
       Durchschnitt der vorherigen Contractions" — robuster gegen
       Datenrauschen, vermeidet False Negatives bei real leicht
       unregelmäßigen Mustern.
    4. Trend-Kontext-Gate: Preis über EMA150 (falls vorhanden) — VCP ist nur
       im intakten Aufwärtstrend relevant (Minervini Trend Template, partiell;
       volle Trend-Template-Prüfung liegt bereits anderswo im Aggregator vor).

    Returns: dict mit vcpDetected, vcpContractions, vcpLastPct,
             vcpAvgPrevPct, vcpTightening — oder None bei zu wenig Daten.
    """
    n = len(closes)
    if n < lookback or len(highs) < n or len(lows) < n:
        return None

    window_highs = highs[-lookback:]
    window_lows  = lows[-lookback:]
    wn = len(window_highs)

    # ── Swing-Hochs/-Tiefs: lokale Extrempunkte über swing_window ────────
    swing_points = []  # [(index, 'high'|'low', preis), ...]
    for i in range(swing_window, wn - swing_window):
        seg_h = window_highs[i-swing_window:i+swing_window+1]
        seg_l = window_lows[i-swing_window:i+swing_window+1]
        if window_highs[i] == max(seg_h):
            swing_points.append((i, 'high', window_highs[i]))
        elif window_lows[i] == min(seg_l):
            swing_points.append((i, 'low', window_lows[i]))

    if len(swing_points) < min_contractions * 2:
        return {"vcpDetected": False, "vcpContractions": 0, "vcpLastPct": None,
                "vcpAvgPrevPct": None, "vcpTightening": False,
                "vcpVolContraction": None, "vcpBreakoutVol": None, "tightnessPct": None}

    # Alternierende Hoch/Tief-Folge erzwingen (bei Gleichstand: höheren Wert behalten)
    seq = []
    for pt in swing_points:
        if seq and seq[-1][1] == pt[1]:
            # gleiche Art zweimal hintereinander -> den extremeren behalten
            if pt[1] == 'high' and pt[2] > seq[-1][2]:
                seq[-1] = pt
            elif pt[1] == 'low' and pt[2] < seq[-1][2]:
                seq[-1] = pt
            continue
        seq.append(pt)

    # ── Contractions extrahieren: Hoch -> darauffolgendes Tief ───────────
    contractions = []
    for i in range(len(seq) - 1):
        if seq[i][1] == 'high' and seq[i+1][1] == 'low':
            high_val = seq[i][2]
            low_val  = seq[i+1][2]
            if high_val > 0:
                pct = round((high_val - low_val) / high_val * 100, 2)
                contractions.append(pct)

    num_contractions = len(contractions)
    if num_contractions < min_contractions:
        return {"vcpDetected": False, "vcpContractions": num_contractions,
                "vcpLastPct": contractions[-1] if contractions else None,
                "vcpAvgPrevPct": None, "vcpTightening": False,
                "vcpVolContraction": None, "vcpBreakoutVol": None, "tightnessPct": None}

    last_pct  = contractions[-1]
    prev_pcts = contractions[:-1]
    avg_prev  = round(sum(prev_pcts) / len(prev_pcts), 2) if prev_pcts else None

    tightening = (avg_prev is not None and last_pct < avg_prev)

    # Trend-Kontext-Gate: Preis über EMA150 (falls vorhanden)
    price = closes[-1]
    trend_ok = True
    if ema150 is not None:
        trend_ok = price > ema150

    vcp_detected = bool(tightening and trend_ok and num_contractions >= min_contractions)

    # ── Tightness-Metrik (23.07.2026, P1-Sprint) ────────────────────────
    # 5-Tage-Range: (max(high[-5:]) - min(low[-5:])) / close * 100
    # Minervini: <3% = "Tight" (ideale Konsolidierung), <5% = akzeptabel
    tightness_pct = None
    if len(highs) >= 5 and len(lows) >= 5 and closes[-1] > 0:
        h5 = max(highs[-5:])
        l5 = min(lows[-5:])
        tightness_pct = round((h5 - l5) / closes[-1] * 100, 2)

    # ── Volumen-Metriken (Sprint 2, 22.07.2026) ──────────────────────────
    # vcpVolContraction: Wie stark hat das Volumen während der letzten
    # Contraction abgenommen? Vergleich: Contraction-Durchschnitt vs. 20T davor.
    # <0.6 = stark getrocknet (ideales VCP-Signal), >1.0 = kein Trockenlegung
    vcp_vol_contraction = None
    vcp_breakout_vol    = None
    if volumes is not None and len(volumes) >= 25:
        # Letzte Contraction: vereinfacht = letzte 5-15 Bars je nach Muster
        # Pragmatisch: letzte max(5, lookback//15) Bars als Contraction-Proxy
        contraction_len = max(5, lookback // 15)
        vol_contraction_period = volumes[-contraction_len-1:-1]  # ohne letzten Bar
        vol_20d_before = volumes[-contraction_len-21:-contraction_len-1]
        if len(vol_contraction_period) > 0 and len(vol_20d_before) > 0:
            avg_contraction = sum(vol_contraction_period) / len(vol_contraction_period)
            avg_20d = sum(vol_20d_before) / len(vol_20d_before)
            if avg_20d > 0:
                vcp_vol_contraction = round(avg_contraction / avg_20d, 2)
        # vcpBreakoutVol: letzter Bar vs. 20T-Schnitt (Ausbruch-Bestätigung)
        vol_20d_ma = sum(volumes[-21:-1]) / 20 if len(volumes) >= 21 else None
        if vol_20d_ma and vol_20d_ma > 0:
            vcp_breakout_vol = round(volumes[-1] / vol_20d_ma, 2)

    return {
        "vcpDetected":      vcp_detected,
        "vcpContractions":  num_contractions,
        "vcpLastPct":       last_pct,
        "vcpAvgPrevPct":    avg_prev,
        "vcpTightening":    tightening,
        "vcpVolContraction":vcp_vol_contraction,  # NEU: <0.6 ideal
        "vcpBreakoutVol":   vcp_breakout_vol,     # NEU: >1.5 Ausbruch bestätigt
        "tightnessPct":     tightness_pct,        # NEU: 5T-Range/Kurs% (<3%=Tight, <5%=OK)
    }


def calc_hv_percentile(closes, window=30, lookback=252):
    """
    Berechnet Historical Volatility Percentile (HVP).
    HVP = wie hoch ist die aktuelle 30T-HV im Vergleich zu den letzten 252 Handelstagen?
    Returns: int 0-100 oder None
    """
    import math
    # Adaptiver lookback: passt sich an verfügbare Bars an
    # Behebt: period="1y" liefert nur ~251 Bars, fixer Guard 302 blockiert alle
    available = len(closes) - window - 5  # 5 Bars Sicherheitsabstand
    if available < 30:  # Mindestens 30 historische HV-Punkte für stabilen Percentil
        return None
    lookback = min(lookback, available)  # Adaptiv: nie mehr als vorhanden
    # Diagnose (temporär)
    import logging as _lg; _lg.getLogger("aggregator").debug(f"[HVP] available={available} lookback={lookback} closes={len(closes)}")
    try:
        def hv30(cls):
            # Fix: Filter Nullen/negative Preise (yfinance Datenfehler)
            cls = [c for c in cls if c and c > 0]
            if len(cls) < 2:
                return None
            log_rets = [math.log(cls[i] / cls[i-1]) for i in range(1, len(cls))]
            if not log_rets:
                return None
            mean_lr = sum(log_rets) / len(log_rets)
            variance = sum(x**2 for x in log_rets) / len(log_rets) - mean_lr**2
            # Fix: max(0,...) verhindert sqrt negativer Zahl (Float-Precision)
            return math.sqrt(252) * math.sqrt(max(0.0, variance))

        # Aktuelle HV
        current_hv = hv30(closes[-window:])
        if current_hv is None:
            return None

        # Historische HV-Serie — per-Window Exception-Handling
        # Gemini Fix 1: i=1 statt i=0 → current_hv nicht in historischer Verteilung
        # (sonst wird current_hv doppelt gezählt → Perzentil-Verzerrung)
        hv_series = []
        for i in range(1, lookback + 1):
            try:
                end = len(closes) - i
                start = end - window
                if start < 0:
                    break
                hv = hv30(closes[start:end])
                # Gemini Fix 2: hv=0.0 = flache Kurshistorie → unbrauchbar für Perzentil
                if hv is not None and hv > 0.0:
                    hv_series.append(hv)
            except Exception:
                continue  # Schlechtes Fenster überspringen

        if not hv_series:
            return None

        # Percentile: wie viele historische HVs sind kleiner als die aktuelle?
        pct = sum(1 for h in hv_series if h < current_hv) / len(hv_series) * 100
        return round(pct)
    except Exception:
        return None



def _earnings_gate(r: dict, dte_window: int = 14) -> tuple:
    """Earnings-Gate für Options-Scorer (SWOT/Backlog, 07.08.2026).

    Gibt (blocked: bool, reason: str, severity: str) zurück.

    Logik:
      - earningsDTE ≤ 0:  Earnings bereits vergangen oder heute → kein Block
      - earningsDTE 1–7:  HARTE Sperre (return 0 in Scorer)
      - earningsDTE 8–14: WEICHE Warnung (Malus -20 Pkt, kein Hard-Stop)
      - earningsDTE > dte_window: kein Einfluss

    Begründung: Earnings innerhalb DTE einer Option erzeugen massives IV-Crush-
    Risiko (CSP/CC) oder Gap-Risk (alle Strategien). Bei Short-Optionen mit
    Earnings im DTE-Fenster ist der Erwartungswert negativ — unabhängig vom
    technischen Setup. Dies ist die häufigste Fehlerquelle bei Optionsanfängern.

    dte_window: Fenstergröße in Tagen (default 14 = 2 Wochen).
    """
    dte = r.get("earningsDTE")
    if dte is None or dte <= 0:
        return False, "", "none"

    if dte <= 7:
        return True, f"Earnings in {dte}T — Sperre (IV-Crush/Gap-Risk)", "hard"
    if dte <= dte_window:
        return False, f"Earnings in {dte}T — Malus", "soft"
    return False, "", "none"


def _options_base_candidate_gates(r: dict) -> tuple:
    """
    Gemeinsame Gates fuer alle CSP-Varianten (csp_wheel/atmna/weekly_income/
    collar) — Earnings-Gate, EMA200-Gate, HVP-Gate. NEU (16.09.2026, Backlog
    #64, Ontologie-Review-Entscheidung): extrahiert aus score_options_csp(),
    damit score_options_atmna() dieselben Titelauswahl-Kriterien nutzt, ohne
    sie unabhaengig zu pflegen (Divergenz-Risiko sonst identisch zum
    5-Feldlisten-Fund vom 07.09.2026). Gemeinsame Kandidatenbasis-
    Entscheidung vom 09.09.2026 ("Weg 1") bleibt unveraendert — nur die
    RANKING-Logik INNERHALB dieser Basis unterscheidet sich jetzt je nach
    Positionsstruktur (OTM-Puffer vs. ATM-ohne-Puffer).

    Returns: (blocked: bool, eg_sev: str|None)
    Bei blocked=True soll die aufrufende Score-Funktion sofort 0
    zurueckgeben, ohne eg_sev weiter zu verwenden.
    """
    price  = r.get("price", 0) or 0
    ema200 = r.get("ema200")

    # Gate 0: Earnings-Gate (HARTE Sperre bei Earnings ≤7T)
    _eg_blocked, _eg_reason, _eg_sev = _earnings_gate(r, dte_window=14)
    if _eg_blocked:
        return True, None

    # Gate 1 (Gemini Fix: aufgeweicht auf 15% für Bear/MR-Setups)
    if not ema200:
        return True, None
    if price < ema200 * 0.85:   # Gemini: war 0.95 → 0.85
        return True, None

    # Gate 2: Mindest-Volatilität für attraktive Prämie
    hvp = r.get("hvp", 0) or 0
    if hvp < 20:
        return True, None

    return False, _eg_sev


def score_options_csp(r: dict) -> int:
    """
    Cash-Secured Put Score 0-100 — Unleashed v2 (Gemini-Blueprint).
    Deckt Wheel und wöchentliche CSP+LongCall-Kombinationen ab (NICHT mehr
    ATM-CSP — s. score_options_atmna(), 16.09.2026, eigene Score-Logik).

    Kernänderung: Ema200-Gate aufgeweicht auf 5%-Puffer (Bodenbildungsphase
    erlaubt), damit hohe Prämien in Pullback-Phasen nicht gefiltert werden.
    Seitwärtsregime wird stärker belohnt als Bull (Theta-Decay-Paradisziplin).

    v5.35: Earnings-Gate (07.08.2026) — Sperre bei Earnings ≤7T, Malus ≤14T.
    Earnings im DTE-Fenster = negativer Erwartungswert (IV-Crush + Gap-Risk).

    v5.43 (16.09.2026): Gates nach _options_base_candidate_gates() ausgelagert
    (identisches Verhalten, nur intern refaktoriert — regressionsgetestet
    gegen 50+ synthetische Faelle, byte-identische Scores vor/nach Refactor).
    """
    blocked, eg_sev = _options_base_candidate_gates(r)
    if blocked:
        return 0

    hvp    = r.get("hvp", 0) or 0
    rsi    = r.get("rsi", 50) or 50
    bbpos  = r.get("bbPos")
    regime = (r.get("regime") or "").lower()

    s = 0

    # Bollinger-Position: ATM/Wheel liebt Ausverkauf am unteren Band
    if bbpos is not None:
        if   bbpos <= 0.20: s += 30   # Krasser Ausverkauf = maximale Prämie am Support
        elif bbpos <= 0.40: s += 15

    # Regime: Seitwärtsphasen sind Paradedisziplin für CSPs (Theta-Verfall maximal)
    if   regime == "side":     s += 30
    elif regime == "bull":     s += 20
    elif regime == "volatile": s += 10

    # RSI: Überverkaufte Situationen bieten den höchsten statistischen Edge
    if   rsi < 30:       s += 35   # Extremer Ausverkauf — beste ATM-Prämien
    elif rsi <= 45:      s += 25   # Gesunder Pullback
    elif rsi <= 60:      s += 10   # Neutrale Zone noch akzeptabel

    # HVP-Bonus: je höher die historische Vola, desto attraktiver die Prämie
    s += min(hvp // 5, 15)         # Max 15 Pkt (HVP 75+ → voll)

    # 10-Tage-HV Short-Term Boost (für Weeklies): wenn vorhanden und erhöht
    hv10 = r.get("hv10")
    if hv10 is not None and hv10 > 25:
        s += 5                     # Kurzfristiger Vola-Spike begünstigt Weeklies

    # Fibonacci-Boost (NEU 30.06.2026, Gemini-Blueprint-Zuordnung) — CSP_ZONE
    # bestaetigt unabhaengig von BB/RSI/Regime, dass der Kurs nahe einem
    # Retracement-Level (61.8%/78.6%) liegt = klassische CSP-Einstiegszone.
    # Skaliert mit Confluence-Score (0-100), max +15 Pkt bei Score>=75.
    if r.get("f_setup") == "CSP_ZONE":
        s += min(int((r.get("f_score", 0) or 0) * 0.20), 15)

    # Earnings-Malus (weich, 8-14T): -20 Pkt Vorsichtsabschlag
    if eg_sev == "soft":
        s = max(0, s - 20)

    return max(0, min(100, s))


def score_options_atmna(r: dict) -> int:
    """
    ATM/NA (At-The-Money, No Adjustment) Score 0-100 — NEU (16.09.2026,
    Backlog #64, Ontologie-Review-Entscheidung).

    ═══ VALIDIERUNGS-BASELINE (16.09.2026, master_market_data.json vom
    16.09.2026 07:24, 733 Ticker, Gate-Population 450) — NICHT als
    Zielwerte misszuverstehen, sondern als Referenzpunkt: falls eine
    kuenftige Aenderung an score_options_csp()/score_options_atmna() diese
    Struktur deutlich verschiebt (insbesondere: Top-20/50-Overlap wieder
    > 0%, oder die monoton wachsende Overlap-Kurve verschwindet), war das
    vermutlich unbeabsichtigt — die beiden Scores sollten bewusst
    unterschiedliche Praeferenzen im selben Kandidatenuniversum abbilden,
    keine leicht variierten Versionen desselben Rankings. ═══
        Top-20 Overlap:   0%
        Top-50 Overlap:   0%
        Top-100 Overlap: 14%
        Top-200 Overlap: 40%
        Spearman rho (gesamte Gate-Population): 0.0957 (p=0.042)
        Pearson r:                              0.108
    Erwartete Struktur, nicht Zielwerte: starke Trennung an den
    Extremraendern (CSP sucht Oversold/Puffer, ATMNA sucht Neutralitaet/
    Stabilitaet), wachsende Ueberlappung mit zunehmender Rangbreite,
    identische Gate-Population. Herleitung/Diskussion im Chat-Verlauf
    16.09.2026 (Ontologie-Review-Session), nicht in einer separaten Datei.

    Nutzt dieselben Gates wie score_options_csp() (_options_base_candidate_
    gates()) — die Titelauswahl-Basis (EMA200/HVP/Earnings) ist fuer alle
    CSP-Varianten identisch (Entscheidung 09.09.2026, "Weg 1", unveraendert).

    ABER: score_options_csp() belohnt starkes Oversold (RSI<30, BB-Ausverkauf
    am unteren Band) massiv — sinnvoll fuer eine WEIT AUS DEM GELD liegende
    CSP (Delta 0.15-0.30 laut ko-strategy-registry.js csp_wheel.rules): viel
    Puffer zum Strike, ein weiter fallender Kurs bedroht die Position noch
    nicht sofort. Bei ATM/NA liegt der Strike laut Registry "ATM per
    Definition" (deltaRange: null, kein Delta-Fenster) — kein Puffer. Ein
    bereits stark ausverkaufter Titel ist hier riskanter statt attraktiver:
    Assignment ist strukturell schon wahrscheinlich, das Management laeuft
    ueber aggressive Fruehausstiege (Registry: profitTaking 50-70% je nach
    Rest-DTE) und ein 3-stufiges Rollsystem, nicht ueber Praemien-Puffer.

    Score-Semantik (Reviewer-Entscheidung 16.09.2026): "Wie geeignet ist
    dieser Titel fuer einen ATM-Put, bei dem Stabilitaet und kontrolliertes
    Management wichtiger sind als maximaler Abstand zum Strike?" — bewusst
    KEINE reine Umkehrung des CSP-Scores (waere zu aggressiv, wuerde bereits
    ueberkaufte Titel bevorzugen), sondern ein Neutralitaets-/Stabilitaets-
    Bonus fuer die mittlere Zone, mit mildem statt hartem Malus an den
    Raendern.

    weekly_income bleibt BEWUSST bei score_options_csp() (Reviewer-
    Entscheidung: keine dritte Ranking-Logik ohne konkreten strategischen
    Grund — anders als bei ATM/NA gibt es fuer Weekly-Puts, laut Registry
    mit Delta-Bandbreite 0.25-0.50, keinen ebenso klaren Puffer-Unterschied
    zu CSP, der eine eigene Score-Logik rechtfertigen wuerde).

    collar bleibt ebenfalls vorerst bei score_options_csp() — ABER das ist
    eine dokumentierte Wissensluecke, kein Fall wie weekly_income (Axel-
    Einwand 16.09.2026): Ein Collar ist strukturell Long Stock + Protective
    Put + Covered Call, keine Short-Put-Position wie CSP — sCsp beantwortet
    hier moeglicherweise die falsche Frage. S. Backlog-Kommentar bei der
    options_collar-Leaderboard-Zeile.
    """
    blocked, eg_sev = _options_base_candidate_gates(r)
    if blocked:
        return 0

    hvp       = r.get("hvp", 0) or 0
    rsi       = r.get("rsi", 50) or 50
    bbpos     = r.get("bbPos")
    regime    = (r.get("regime") or "").lower()
    tightness = r.get("tightnessPct")   # 5T-Range% aus calc_vcp(), hier als
                                         # Stabilitaetsproxy zweckentfremdet

    s = 0

    # RSI: neutrale Zone (40-60) bevorzugt statt Extrem-Oversold — s. Docstring.
    if   rsi < 30:  s -= 10   # zu weit ausverkauft fuer ATM (kein Puffer)
    elif rsi < 40:  s += 5    # leicht positiv
    elif rsi <= 60: s += 30   # Sweet Spot fuer ATM/NA
    elif rsi <= 70: s += 0    # neutral
    else:           s -= 15  # überkauft

    # Bollinger-Position: mittlere Zone bevorzugt statt Ausverkaufszone am
    # unteren Band (dort punktet score_options_csp() maximal, hier bewusst
    # nicht).
    if bbpos is not None:
        if   bbpos <= 0.20: s += 0    # kein Bonus (anders als CSP: dort +30)
        elif bbpos <= 0.70: s += 20   # Sweet Spot
        elif bbpos <= 0.80: s += 0    # neutral
        else:               s -= 10  # überkauft

    # Regime: identisch zu CSP — Seitwaertsphasen bleiben Paradedisziplin,
    # unabhaengig von OTM-Puffer oder ATM (Reviewer-Tabelle: "wichtig" fuer
    # beide, keine Differenzierung vorgegeben).
    if   regime == "side":     s += 30
    elif regime == "bull":     s += 20
    elif regime == "volatile": s += 10

    # HVP-Bonus: identisch zu CSP-Gewichtung (Reviewer-Tabelle: "wichtig"
    # fuer beide, keine Differenzierung vorgegeben).
    s += min(hvp // 5, 15)

    # NEU ggü. CSP: Stabilitaets-Bonus ueber tightnessPct (bereits etablierte
    # 5T-Range%-Metrik aus calc_vcp()/VCP-Scoring, <3%=Tight/<5%=OK) — enge
    # juengste Handelsspanne passt strukturell besser zu ATM (kein Puffer
    # noetig, wenn der Kurs ohnehin wenig schwankt) als ein bereits laufender
    # Ausverkauf.
    if tightness is not None:
        if   tightness < 3: s += 15
        elif tightness < 5: s += 8

    # Earnings-Malus (weich, 8-14T): identisch zu CSP.
    if eg_sev == "soft":
        s = max(0, s - 20)

    return max(0, min(100, s))


def score_underlying_assignment_quality(r: dict, market_regime: str = "NEUTRAL") -> int:
    """
    Underlying Assignment Quality (UAQ), 0-100 — UIQ Spec v1.2 §2.1 (14.09.2026,
    Axel + Reviewer + Claude).

    Beantwortet: "Wie gut wäre dieser Titel, wenn ich ihn tatsächlich per
    CSP-Assignment übernehmen müsste?" — unabhängig vom konkreten Kontrakt
    (Strike/DTE/IV). Die Kontrakt-Ebene ("Contract Assignment Quality", CAQ)
    ist bewusst NICHT Teil dieser Funktion und wird nicht implementiert,
    solange UIQ keine echten Optionsketten-Daten hat (Strike/DTE/Bid-Ask/
    echte IV) — s. bereits bestehende Dokumentation bei calc_multileg_season()
    ("Stufe 2, wartet auf CapTrader-Architekturentscheidung"). Eine CAQ auf
    Basis von hvp (Näherung, keine echte IV) oder den KI-vorgeschlagenen
    Feldern (strikeSuggestion/dte/deltaTarget, s. KI_SENSITIVE_OPTIONS_LEGACY)
    wäre Scheingenauigkeit, keine Berechnung — bewusst unterlassen.

    Bewusst GEGENTEILIG zum bestehenden Premium-Score (score_options_csp())
    gewichtet: hohe historische Vola macht dort die Prämie attraktiver, macht
    hier aber die Aktie NICHT zu einem besseren Übernahme-Kandidaten.

    Ausschließlich Fundamental-/Bewertungs-/Regime-/Stabilitätsfelder, die
    bereits in UIQ vorhanden sind — keine IV/IV-Rank-Daten.
    """
    price = r.get("price", 0) or 0
    if not price or price <= 0:
        return 0

    pe_fwd    = r.get("peForward")
    pb        = r.get("pb")
    fcf_yield = r.get("fcfYield")
    roe       = r.get("roe")
    oe_yield  = r.get("ownerEarningsYield")
    d_eq      = r.get("debtToEquity")
    hvp       = r.get("hvp", 0) or 0

    # Gate: mindestens ein Bewertungs-/Qualitätsanker muss vorhanden sein
    if pe_fwd is None and pb is None and fcf_yield is None and oe_yield is None:
        return 0

    s = 0

    # ── Fundamentale Qualität ────────────────────────────────────────────────
    if fcf_yield is not None:
        if   fcf_yield >= 8: s += 20
        elif fcf_yield >= 5: s += 14
        elif fcf_yield >= 3: s += 8
        elif fcf_yield >= 0: s += 2
        else:                s -= 15   # Negativer FCF — kein Übernahme-Kandidat

    if roe is not None:
        if   roe >= 20: s += 15
        elif roe >= 12: s += 10
        elif roe >= 5:  s += 3
        elif roe <  0:  s -= 15

    if oe_yield is not None:
        if   oe_yield >= 8: s += 15
        elif oe_yield >= 5: s += 10
        elif oe_yield >= 3: s += 5

    # ── Bewertung (nicht überteuert übernehmen) ──────────────────────────────
    if pe_fwd is not None:
        if   pe_fwd <= 15: s += 15
        elif pe_fwd <= 20: s += 10
        elif pe_fwd <= 25: s += 3
        elif pe_fwd <= 35: s -= 5
        else:              s -= 15

    if pb is not None:
        if   pb <= 1.5: s += 10
        elif pb <= 2.5: s += 5
        elif pb <= 4.0: s += 0
        else:           s -= 8

    # ── Verschuldung ──────────────────────────────────────────────────────────
    if d_eq is not None:
        if   d_eq <= 0.5: s += 10
        elif d_eq <= 1.0: s += 5
        elif d_eq >  2.0: s -= 10

    # ── Stabilität (Gegenteil von score_options_csp(): niedrige Vola = gut) ───
    if hvp:
        if   hvp <= 25: s += 15
        elif hvp <= 40: s += 8
        elif hvp <= 60: s += 0
        else:           s -= 10   # Sehr volatil — Übernahme-Risiko hoch

    # ── Regime-Fit (dieselbe REGIME_FIT-Infrastruktur wie §1.1, neutral bis
    #    kalibriert — s. dortigen Kommentar; "csp_underlying" als neuer Key) ──
    regime_upper = (market_regime or "NEUTRAL").upper()
    s = round(s * regime_fit(regime_upper, "csp_underlying"))

    return max(0, min(100, s))


def score_vcp(r: dict) -> int:
    """VCP-Score 0-100 — Sprint 1+2 (22.07.2026, SUITE.md Backlog #18 erledigt).
    Sprint 1: Preis-Struktur (Contractions, Tightening).
    Sprint 2: Volumen-Bestätigung (vcpVolContraction, vcpBreakoutVol).

    Punkte-Struktur:
    - Basis (Muster erkannt):        +40
    - Contractions (Anzahl):         bis +30
    - Letzte Contraction (Enge):     bis +30
    - Volumen-Trockenlegung (NEU):   bis +15
    - Ausbruch-Volumen (NEU):        bis +15
    Maximal: 130 → auf 100 gekappt
    """
    if not r.get("vcpDetected"):
        return 0
    contractions = r.get("vcpContractions") or 0
    last_pct     = r.get("vcpLastPct")

    s = 40  # Basis: Muster erkannt + Trend-Gate bestanden

    # Struktur: Contractions (mehr = mehr Bestätigung, Cap bei +30)
    s += min(30, max(0, contractions - 2) * 10)

    # Struktur: Enge letzte Contraction (stärker gecoiled = näher am Breakout)
    if last_pct is not None:
        if   last_pct <= 5:  s += 30
        elif last_pct <= 8:  s += 20
        elif last_pct <= 12: s += 10

    # Volumen-Trockenlegung (NEU, Sprint 2): <0.6 = stark getrocknet = ideales VCP
    vol_contraction = r.get("vcpVolContraction")
    if vol_contraction is not None:
        if   vol_contraction < 0.6:  s += 15  # Stark getrocknet
        elif vol_contraction < 0.8:  s += 10  # Moderat getrocknet
        elif vol_contraction < 1.0:  s +=  5  # Leicht getrocknet
        # >1.0 = kein Bonus (Volumen nicht getrocknet = schwächeres VCP-Signal)

    # Ausbruch-Volumen (NEU, Sprint 2): >1.5 = Ausbruch bestätigt
    breakout_vol = r.get("vcpBreakoutVol")
    if breakout_vol is not None:
        if   breakout_vol >= 2.0: s += 15  # Starker Ausbruch
        elif breakout_vol >= 1.5: s += 10  # Bestätigter Ausbruch
        elif breakout_vol >= 1.2: s +=  5  # Schwacher Ausbruch

    return min(100, s)


def score_options_covered_call(r: dict) -> int:
    """
    Covered Call Score 0-100 — v2.0 (22.07.2026, KIMI-Analyse-Destillat).

    CC ist fundamental anders als CSP:
    - CSP will kaufen (Überverkauf, BBPos tief, RSI <45)
    - CC verwaltet Bestand (moderate Überhitzung OK, Seitwärts ideal)

    Kernunterschiede zu score_options_csp():
    - RSI-Optimum: 60-75 (CC toleriert Überhitzung, CSP will Überverkauf)
    - HVP Sweet Spot: 40-75 (CC = Prämieneinnahme, höhere IV OK)
    - Gate: Kurs 0.92-1.15 × EMA50 (kein Crash, kein Explosion)
    - Regime: Side +30 > Bull +20 (Seitwärts = Theta-Paradisziplin für CC)
    - Fib: RETRACEMENT bevorzugen (Bestandsmanagement), nicht EXTENSION (Einstieg)
    - kein overheat-Gate unter 85 (CC auf überhitzten Positionen ist gewollt)
    """
    comp_score = r.get("score", 50) or 50
    price      = r.get("price", 0) or 0
    ema50      = r.get("ema50")
    ema200     = r.get("ema200")
    hvp        = r.get("hvp", 0) or 0
    regime     = (r.get("regime") or "").lower()
    rsi        = r.get("rsi", 50) or 50
    overheat   = r.get("overheat", 0) or 0
    bbpos      = r.get("bbPos")

    # Gate 0: Earnings-Gate (v5.35) — CC bei Earnings riskant (Assignment bei Gap-Up)
    _eg_blocked, _eg_reason, _eg_sev = _earnings_gate(r, dte_window=14)
    if _eg_blocked: return 0

    # Gate 1: Mindestqualität
    if comp_score < 45: return 0

    # Gate 2: Kurs-EMA50-Band — CC braucht weder Crash noch Explosion
    # 0.92: unter diesem Level ist die Bestandsposition bereits im echten Drawdown
    # 1.20: über diesem Level ist Opportunity Cost der Ausübung zu hoch → Momentum statt CC
    if ema50:
        if price < ema50 * 0.92: return 0  # Falling Knife — kein CC
        if price > ema50 * 1.20: return 0  # Zu explosiv — Momentum bevorzugen

    # Gate 3: Mindest-Volatilität für attraktive Prämie
    if hvp < 25: return 0   # Unter 25 zu wenig Prämie für sinnvollen CC

    # Gate 4: Extreme Überhitzung verhindert (explosiver Trend, Ausübung sicher)
    if overheat > 85: return 0   # Lockerer als CSP (85 statt 75) — CC toleriert Überhitzung

    s = 0

    # RSI: CC liebt moderate Überhitzung — Call-Prämien teuer, Upside begrenzt
    if   60 <= rsi <= 75: s += 35   # Sweet Spot: leicht überhitzt, Prämie gut
    elif 75 < rsi <= 80:  s += 20   # Noch OK — hohe Prämie, erhöhtes Assignment-Risiko
    elif 55 <= rsi < 60:  s += 15   # Neutrale Zone — Prämie moderat
    elif 50 <= rsi < 55:  s +=  5   # Knapp unter Optimum

    # Regime: Seitwärts ist Paradedisziplin für CC (kein Wegrennen des Kurses)
    if   regime == "side": s += 30   # Optimal: Theta-Verfall, kein Directional Risk
    elif regime == "bull": s += 20   # Gut: Prämie OK, aber Ausübung wahrscheinlicher
    elif regime == "volatile": s += 5  # Grenzwertig: hohe Prämie, aber Kursrisiko

    # HVP: CC-Sweet-Spot höher als CSP (wir wollen Prämie, nicht Ausverkauf-Signal)
    if   40 <= hvp <= 65: s += 25   # Ideal: gute Prämie ohne extremes Event-Risiko
    elif 65 < hvp <= 80:  s += 15   # Hohe Prämie — erhöhtes Gap-Risiko beachten
    elif 25 <= hvp < 40:  s += 10   # Niedrige Prämie — grenzwertig

    # EMA200-Trend: CC funktioniert besser in stabilen Aufwärtstrends
    if ema200 and price > ema200: s += 10   # Über langfristigem Trend = stabiler Bestand

    # BBPos: CC liebt mittlere bis obere Bollinger-Zone (Kurs hat Spielraum nach unten)
    if bbpos is not None:
        if   0.50 <= bbpos <= 0.80: s += 15   # Idealzone: OTM-Strike gut platzierbar
        elif 0.80 < bbpos <= 0.92:  s +=  8   # Nah am oberen Band — enger Strike nötig
        elif bbpos < 0.30:          s -=  5   # Zu tief — CSP wäre besser

    # Fibonacci: RETRACEMENT bevorzugen (Kurs auf Unterstützung = guter CC-Entry auf Bestand)
    # EXTENSION-Setups werden hier NICHT belohnt (das ist CSP-Logik)
    if r.get("f_setup") == "RETRACEMENT":
        s += min(int((r.get("f_score", 0) or 0) * 0.15), 12)

    # Earnings-Malus (weich, 8-14T)
    if _eg_sev == "soft":
        s = max(0, s - 20)

    return max(0, min(100, s))


def score_options_credit_spread(r: dict) -> int:
    """
    Credit Spread Score 0-100 — Gemini v3.
    Bull Put Spread: direktionaler Edge an Bollinger-Unterband im Bull/Side-Regime.
    Bear Call Spread: Überdehnung an Bollinger-Oberband in Volatile/Bear-Regime.
    HVP-Gate 25 (gesenkt): Spreads sind risikobegrenzt, kein extremes HVP nötig.
    Präzises Bollinger-Pricing statt HVP als primäres Signal.
    """
    price  = r.get("price", 0) or 0
    ema50  = r.get("ema50")
    bbpos  = r.get("bbPos")
    hvp    = r.get("hvp", 0) or 0
    regime = (r.get("regime") or "").lower()

    # Gate 0: Earnings-Gate (v5.35) — Gap überschreitet typisch die Strike-Distanz
    _eg_blocked, _eg_reason, _eg_sev = _earnings_gate(r, dte_window=7)
    if _eg_blocked: return 0

    # Minimale Vola für überhaupt eine handelbare Prämie
    if hvp < 25:   return 0
    if not ema50:  return 0

    s = 0

    # ── BULL PUT SPREAD: Dip im Aufwärtstrend ──────────────────────────────
    if regime in ("bull", "side") and price > ema50:
        s += 25
        if bbpos is not None:
            if bbpos <= 0.20:   s += 40  # Perfekter Ausverkauf: Short-Put-Strike weit weg
            elif bbpos <= 0.35: s += 25  # Dip: gutes Chancen/Risiko-Verhältnis
        s += min(hvp // 4, 20)           # HVP-Bonus (moderat gewichtet)

    # ── BEAR CALL SPREAD: Überdehnung im schwachen Markt ───────────────────
    elif regime in ("volatile", "bear"):
        s += 20  # Gemini Fix: Basis-Punkte für korrektes Regime
        if bbpos is not None:
            if bbpos >= 0.80:   s += 30  # Überdehnt = Bear-Call ideal
            elif bbpos <= 0.20: s += 15  # Gemini Fix: Überverkauft = Bounce-Prämie                      # Aktie stößt an Oberkante — ideal für Bear Call
            s += min(hvp // 3, 25)       # Höhere HVP = teurere Calls zu verkaufen

    return max(0, min(100, s))


def score_options_collar(r: dict, market_regime: str = "NEUTRAL") -> int:
    """
    Collar / Protective Put Score 0-100.

    Konzept: KEIN Prämien-Trade — Absicherung einer bestehenden Long-Position.
    Ideales Umfeld: BULL_FRAGILE (Trend intakt, aber erhöhtes Air-Pocket-Risiko).
    Proxy-Modus: echte Strikes/Prämien nicht verfügbar — ATR/HVP-basierte Näherung,
    wie in ko-prompts.js / UIQ-Suite/docs/REGIME-COVERAGE-ANALYSE.md dokumentiert.

    Score-Logik:
    - Regime BULL_FRAGILE  → maximaler Bedarf (Priorität 1 laut Regime-Coverage)
    - Regime NEUTRAL       → moderat sinnvoll (optional)
    - Regime BULL_QUIET    → kein Collar-Edge (Absicherung zu teuer, kaum Risiko)
    - Regime STRESS_UNSTABLE → zu spät (Vola zu hoch, Put-Prämien explodiert)
    - RSI > 65             → Überdehnung = Absicherungsbedarf steigt
    - HVP 25–65            → Prämienband günstig (Put nicht zu teuer, Call kompensiert)
    - HVP > 70             → Put-Prämie zu teuer → Score-Malus
    - dist200 > 0          → Bestandsposition muss im Uptrend sein (sonst kein Sinn)
    - ATR/Preis < 4%       → günstiger Collar umsetzbar (enger Kurs = enger Strike-Abstand)
    """
    price  = r.get("price", 0) or 0
    ema200 = r.get("ema200")
    rsi    = r.get("rsi", 50) or 50
    hvp    = r.get("hvp", 0) or 0
    dist200 = r.get("dist200", 0) or 0
    atr    = r.get("atr")
    regime = (r.get("regime") or "").lower()

    # Gate 0: Earnings-Gate (v5.35) — Collar kann bei Earnings sinnvoll sein
    # (Put schützt vor Gap-Down), aber Score-Malus für Unsicherheit
    _eg_blocked, _eg_reason, _eg_sev = _earnings_gate(r, dte_window=21)
    if _eg_blocked: return 0  # Sehr kurzfristig (<7T): kein Collar mehr sinnvoll

    # Gate 1: Bestandsposition muss im Uptrend sein
    if not ema200 or price < ema200:
        return 0

    # Gate 2: Mindest-HVP für überhaupt handelbare Optionsprämien
    if hvp < 20:
        return 0

    s = 0

    # ── REGIME-KERN: MSE-Marktregime (nicht Ticker-Markov-Regime!) ────────
    # market_regime kommt aus dem Aggregator-Hauptlauf (VIX-Term-Structure).
    # r["regime"] ist Ticker-Markov ("bull"/"side"/"bear") — kennt BULL_FRAGILE nicht.
    mse = (market_regime or "NEUTRAL").upper()
    if   mse == "BULL_FRAGILE":       s += 50  # Priorität 1: genau die Regime-Lücke
    elif mse == "NEUTRAL":            s += 20  # Optional sinnvoll
    elif mse == "STRESS_UNSTABLE":    return 0  # Zu spät: Put-Prämie explodiert
    elif mse == "POST_PANIC_REVERSION": return 0  # Kein Collar-Setup in Panik-Reversion
    elif mse == "BULL_QUIET":         s += 5   # Kaum Edge — Prämie kaum wert
    # Ticker-Markov als Sekundär-Signal: Trend muss intakt sein
    if regime == "bear": return 0  # Kein Collar wenn Einzeltitel im Downtrend

    # ── RSI: Überdehnung erhöht Absicherungsbedarf ────────────────────────
    if   rsi > 75: s += 30  # Stark überdehnt — Absicherung dringend
    elif rsi > 65: s += 20  # Leicht überdehnt — Collar attraktiv
    elif rsi > 55: s += 10  # Neutral — Collar optional
    # rsi <= 55: kein Bedarf (Aktie nicht überdehnt)

    # ── HVP-FENSTER: zu hoch = Put-Prämie frisst Ertrag ──────────────────
    if   25 <= hvp <= 45: s += 20  # Ideal: Prämien vorhanden, nicht explodiert
    elif 45 <  hvp <= 65: s += 10  # Noch akzeptabel
    elif hvp > 65:        s -= 15  # Put-Prämie zu teuer → Collar unattraktiv

    # ── DIST200: Je weiter über EMA200, desto mehr zu schützen ────────────
    if   dist200 > 20: s += 10  # Viel Gewinn zu sichern
    elif dist200 > 10: s += 5

    # ── ATR-KOSTEN-PROXY: enge ATR = günstiger Strike-Abstand ─────────────
    if atr and price > 0:
        atr_pct = atr / price * 100
        if   atr_pct < 2.0: s += 10  # Sehr günstig umsetzbar
        elif atr_pct < 3.5: s += 5   # Akzeptabel
        elif atr_pct > 6.0: s -= 10  # Strike zu weit weg → teuer

    return max(0, min(100, s))


# ══════════════════════════════════════════════════════════════════════════
# MULTI-LEG-PREFILTER — Stufe 1 des zweistufigen Siebs (24.08.2026, Entwurf)
# ══════════════════════════════════════════════════════════════════════════
# Löst das "alle 700+ Ticker brauchen Volatilitätsdaten"-Problem aus der
# Übergabe vom 23.08. Zwei Ebenen, analog zur bestehenden MCM/CSP-Architektur:
#
#   Stufe 1a (marktweit, 1x/Lauf):  calc_multileg_season()
#     Bestimmt aus VIX-Terminstruktur + SKEW-Perzentil, welche der 5
#     Multi-Leg-Strategien aus multileg-strategien-konzept.md (Chen/
#     Sebastian Kap. 9) heute strukturell "in Season" sind.
#
#   Stufe 1b (pro Ticker, alle 700+):  score_multileg_prefilter()
#     Filtert pro Ticker anhand von hvp (Proxy für IV-Regime — s. Warnhinweis
#     unten), regime und dem Earnings-Gate (Wiederverwendung von
#     _earnings_gate(), bereits in market_aggregator.py vorhanden).
#
# NICHT enthalten (bewusst): Stufe 2 (echte Optionsketten-Daten: Delta/
# Strike, IV-Skew, Bid/Ask, OI). Das bleibt an die CapTrader-Architektur-
# entscheidung gebunden (s. Übergabe 23.08., Nachtrag), die noch offen ist.
#
# BEKANNTE, BEWUSSTE EINSCHRÄNKUNG (24.08.2026, mit Axel geklärt): Iron
# Condor und Iron Butterfly liefern in Stufe 1 IDENTISCHE Ranglisten. Das
# Konzeptdokument (§3) verlangt für Iron Butterfly eine stärkere Skew-
# Abhängigkeit (flache Put-Kurve). Recherche 24.08.: CBOE SKEW ist ein
# SPX-/marktweiter Index, es gibt KEINE CBOE-Version davon pro Einzelaktie
# — echte Put-vs-Call-IV pro Ticker gibt es nur aus echten Optionsketten-
# Daten (CBOE DataShop wäre die einzige CBOE-eigene Quelle dafür, kosten-
# pflichtiges Enterprise-Produkt, keine CDN-Gratis-Route wie VIX/VVIX/SKEW).
# Bewusste Entscheidung: KEINE Krücke/Zusatzquelle einbauen — die Trennung
# wartet auf Stufe 2 (CapTrader-Chain-Daten), die ohnehin geplant ist.
# ══════════════════════════════════════════════════════════════════════════
#
# WICHTIGER VORBEHALT (multileg-strategien-konzept.md, Abschnitt 0):
# hvp ist historische Vola (aus Kursverlauf), KEIN Implied-Vol-Rank. UIQ hat
# pro Ticker keine echte IV — das ist eine Näherung, wie bei collar/csp_wheel
# bereits dokumentiert. Die HVP-Bänder unten sind Claudes Interpretation der
# in multileg-strategien-konzept.md beschriebenen IV-Regime-Vorlieben, NICHT
# 1:1 von Axel vorgegebene Schwellenwerte — nach erster Live-Prüfung ggf.
# nachschärfen (so am 24.08. mit Axel besprochen).
# ══════════════════════════════════════════════════════════════════════════


def calc_multileg_season(vix_term: dict, zsc: dict) -> dict:
    """Stufe 1a: marktweite Vorabprüfung, welche Multi-Leg-Strategien heute
    strukturell infrage kommen.

    Nutzt ausschließlich bereits vorhandene Aggregator-Felder:
      - vix_term["ratio_3m_spot"]  (VIX3M/VIX; >1 Contango/gesund,
        <1 Backwardation — MSE-Konvention, s. fetch_vix_term()-Kommentar)
      - zsc["skew"]["percentile"]  (0-100, s. _MCM_SIGNAL_RULES["skew"])

    Rückgabe: {strategy_key: {"active": bool, "reasons": [str, ...]}}
    Fail-open bei fehlenden Daten (kein Datum -> kein Ausschlussgrund),
    analog zum bestehenden MCM-Muster (_add() in build_server_market_context).
    """
    ratio_3m_spot = vix_term.get("ratio_3m_spot") if vix_term else None
    skew_pct = (zsc.get("skew") or {}).get("percentile") if zsc else None

    season = {}

    # Iron Condor: braucht stabile/fallende Vola beim Einstieg (Konzept-
    # dokument §2). Backwardation = Vola zieht an = Ausschlussgrund.
    # Steile SKEW = Warnsignal für bevorstehenden Vola-Spike (§2).
    reasons = []
    active = True
    if ratio_3m_spot is not None and ratio_3m_spot < 1.0:
        active = False
        reasons.append(f"VIX-Term in Backwardation (ratio_3m_spot={ratio_3m_spot})")
    if skew_pct is not None and skew_pct >= 90:
        active = False
        reasons.append(f"SKEW-Perzentil extrem ({skew_pct}) — Vola-Spike-Warnsignal")
    season["iron_condor"] = {"active": active, "reasons": reasons}

    # Vertical Credit Spread: braucht "stabile oder fallende Volatilität"
    # (§1) — gleiche Bedingung wie Iron Condor, aber ohne SKEW-Anforderung.
    reasons = []
    active = True
    if ratio_3m_spot is not None and ratio_3m_spot < 1.0:
        active = False
        reasons.append(f"VIX-Term in Backwardation (ratio_3m_spot={ratio_3m_spot})")
    season["vertical_credit_spread"] = {"active": active, "reasons": reasons}

    # Iron Butterfly: wie Iron Condor (IV>ATR-Grundannahme, hier via HVP-
    # Band in Stufe 1b), aber Erfolg hängt STÄRKER von SKEW ab (§3) —
    # flache Put-Kurve gewünscht. Ohne echte Skew-Kurve (nur Gesamt-SKEW-
    # Perzentil vorhanden) können wir nur den groben Extremfall filtern.
    reasons = []
    active = True
    if skew_pct is not None and skew_pct >= 90:
        active = False
        reasons.append(f"SKEW-Perzentil extrem ({skew_pct}) — Konzept verlangt flache Put-Kurve")
    season["iron_butterfly"] = {"active": active, "reasons": reasons}

    # Calendar Long / Ratio Spread: keine marktweite Season-Bedingung im
    # Konzeptdokument über das HVP-Band hinaus (§4/§5 sind tickerspezifisch,
    # nicht marktweit) — bleiben in Stufe 1a standardmäßig aktiv.
    season["calendar_long"] = {"active": True, "reasons": []}
    season["ratio_spread"] = {"active": True, "reasons": []}

    return season


# Stufe 1b: pro Strategie (hvp_lo, hvp_hi, directional)
#   directional=True  -> braucht regime in ("bull","bear"), "side" wird 0
#   directional=False -> "side"/"volatile" werden bonifiziert (Theta-Play)
MULTILEG_PREFILTER_CONFIG = {
    # Iron Condor: IV muss nicht absolut hoch sein, nur > ATR — mittleres
    # HVP-Band als Näherung ("nicht extrem niedrig, nicht extrem hoch").
    "iron_condor":            {"hvp_band": (30, 70), "directional": False},
    # Vertical Credit Spread: braucht eine Richtungsmeinung (§1).
    "vertical_credit_spread": {"hvp_band": (0, 100), "directional": True},
    # Iron Butterfly: wie Iron Condor.
    "iron_butterfly":         {"hvp_band": (30, 70), "directional": False},
    # Calendar Long: unterdurchschnittliche IV, aber nicht unterste ~15%
    # (§4: "nicht die untersten ~15%, sonst zu anfällig für Vola-Spikes").
    "calendar_long":          {"hvp_band": (15, 40), "directional": False},
    # Ratio Spread: unteres 40%-Perzentil (§5, explizit genannt).
    "ratio_spread":           {"hvp_band": (0, 40),  "directional": False},
}


def score_multileg_prefilter(r: dict, season: dict) -> dict:
    """Stufe 1b: Vorfilter-Score (0-100) pro Ticker für jede der 5 Multi-
    Leg-Strategien. Reine Aggregator-Daten, keine Chain-Daten nötig.

    r: process_ticker()-Ergebnis-Dict (braucht hvp, regime, earningsDTE)
    season: Rückgabe von calc_multileg_season() (Stufe 1a, 1x/Lauf)

    Rückgabe: {strategy_key: score_0_100}
    Score 0 = kein Kandidat (Earnings-Gate, Season inaktiv, oder außerhalb
    des HVP-Bands / falsches Regime für gerichtete Strategien).
    """
    hvp = r.get("hvp", 0) or 0
    regime = (r.get("regime") or "").lower()

    # Earnings-Gate wiederverwenden (identisch zu score_options_csp()) —
    # Earnings im DTE-Fenster = negativer EV bei ALLEN Multi-Leg-Strategien
    # (IV-Crush/Gap-Risk betrifft nicht nur CSP, s. _earnings_gate()-Docstring).
    eg_blocked, _eg_reason, eg_sev = _earnings_gate(r, dte_window=14)
    if eg_blocked:
        return {k: 0 for k in MULTILEG_PREFILTER_CONFIG}

    scores = {}
    for strat, cfg in MULTILEG_PREFILTER_CONFIG.items():
        if not season.get(strat, {}).get("active", True):
            scores[strat] = 0
            continue

        lo, hi = cfg["hvp_band"]
        s = 0

        if lo <= hvp <= hi:
            s += 50
        else:
            # Außerhalb des Bands: kein Hard-Gate (anders als Earnings),
            # aber kein Basis-Score — Distanz zum Band leicht bestraft,
            # analog zum weichen Earnings-Malus-Muster im Codebase-Stil.
            dist = (lo - hvp) if hvp < lo else (hvp - hi)
            s += max(0, 30 - dist)  # sanfter Abfall statt Hard-Cut

        if cfg["directional"]:
            if regime == "side":
                s = 0  # Richtungsstrategie auf Seitwärtsmarkt: kein Kandidat
            elif regime in ("bull", "bear"):
                # ADX graduiert die Richtungsüberzeugung (s. Kommentar oben).
                # NEU (24.08.2026, Axel-Wunsch): zusätzliches Hard-Gate —
                # ADX<20 gilt als "kein bestätigter Trend" (Standard-
                # Interpretation der ADX-Schwelle), macht den Ticker für
                # Vertical Credit Spread trotz bull/bear-Regime-Label zum
                # Nicht-Kandidaten. Verengt den bisher breiten Kandidatenpool
                # (371 bei min_score=60 im Live-Test) gezielt auf Ticker mit
                # wirklich bestätigtem Trend statt jedem schwach gerichteten
                # Regime-Label.
                adx = r.get("adx")
                if adx is None or adx < 20:
                    s = 0
                else:
                    s += min(40, round(adx))
        else:
            if regime == "side":
                s += 30
            elif regime == "volatile":
                s += 15

        if eg_sev == "soft":
            s = max(0, s - 20)

        scores[strat] = max(0, min(100, s))

    return scores


def build_multileg_shortlist(results: list, season: dict,
                              min_score: int = 60, top_n: int = 20) -> dict:
    """Baut die Stufe-1-Shortlist je Strategie — Pendant zu top20() in
    build_leaderboards(), aber für die 5 Multi-Leg-Strategien.

    Nur diese Shortlist (max top_n Ticker je Strategie) sollte später an
    Stufe 2 (echte Chain-Daten) übergeben werden — nicht die vollen 700+.

    Rückgabe: {strategy_key: [{"sym", "score", "hvp", "regime", "price"}, ...]}
    """
    _core = ["sym", "price", "hvp", "regime", "score", "earningsDTE"]
    per_strategy = {k: [] for k in MULTILEG_PREFILTER_CONFIG}

    for r in results:
        if r.get("error") or not r.get("price"):
            continue
        prefilter_scores = score_multileg_prefilter(r, season)
        for strat, sc in prefilter_scores.items():
            if sc >= min_score:
                entry = {f: r.get(f) for f in _core}
                entry["prefilterScore"] = sc
                per_strategy[strat].append(entry)

    for strat in per_strategy:
        per_strategy[strat] = sorted(
            per_strategy[strat], key=lambda x: x["prefilterScore"], reverse=True
        )[:top_n]

    return per_strategy


def calc_markov(closes, lookback=60, stride=1):
    """Markov 2.0 Regime-Signal — stride=1 fuer korrekte Uebergangswahrscheinlichkeiten.
    Fix E: stride=7 erzeugte 85% Autokorrelation → p_bull2bear statistisch bedeutungslos.
    Mit stride=1 werden echte diskrete Tagesübergänge gemessen.
    Regime-Label basiert auf 5T-Return fuer Rauschen-Reduktion.
    """
    if len(closes) < lookback:
        return None, None, None, None
    recent = closes[-lookback:]
    # Regime-Labels: 5T-Return fuer Stabilität, aber 1T-Uebergaenge messen
    labels = []
    smooth_window = 5
    for i in range(smooth_window, len(recent)):
        ret = (recent[i] / recent[i-smooth_window]) - 1
        if   ret >  0.03: labels.append('bull')
        elif ret < -0.03: labels.append('bear')
        else:             labels.append('side')

    if len(labels) < 10:
        return None, None, None, None

    # Transitions in 1T-Schritten (keine Autokorrelation)
    bull_to_bear = 0
    bull_count   = 0
    bear_count   = 0
    for i in range(len(labels) - 1):
        if labels[i] == 'bull':
            bull_count += 1
            if labels[i+1] == 'bear':
                bull_to_bear += 1
        elif labels[i] == 'bear':
            bear_count += 1

    p_bull2bear = round(bull_to_bear / bull_count, 3) if bull_count > 0 else 0
    regime      = labels[-1]
    bull_pct    = round(labels.count('bull') / len(labels) * 100)

    # Markov v4: Warnstufe 1-3 (aus PINE-Script-Review 12.07.2026)
    # Bull-Stickiness: P(Bull→Bull) = bb / from_bull_total
    # Warn-Gap: Abstand zur Schwelle (60%) bestimmt Eskalationsstufe
    warn_level = 0
    if regime == 'bull' and bull_count > 0:
        bb = sum(1 for i in range(len(labels)-1)
                 if labels[i] == 'bull' and labels[i+1] == 'bull')
        bull_sticky = round(bb / bull_count * 100)
        warn_threshold = 60
        if bull_sticky < warn_threshold:
            warn_gap = warn_threshold - bull_sticky
            if   warn_gap > 15: warn_level = 3  # Kritisch
            elif warn_gap > 8:  warn_level = 2  # Mittel
            else:               warn_level = 1  # Leicht
    elif regime == 'bear' and bear_count > 0:
        # Bear-Stickiness: P(Bear→Bear) = cc / from_bear_total
        bear_to_bear = sum(1 for i in range(len(labels)-1)
                           if labels[i] == 'bear' and labels[i+1] == 'bear')
        bear_sticky = round(bear_to_bear / bear_count * 100)
        bear_threshold = 55
        if bear_sticky > bear_threshold:
            bear_gap = bear_sticky - bear_threshold
            if   bear_gap > 15: warn_level = 3
            elif bear_gap > 8:  warn_level = 2
            else:               warn_level = 1

    return regime, p_bull2bear, bull_pct, warn_level

def calc_ksi(closes, highs, lows, volumes, atr_len=14, vol_ema_len=20, sig_len=9):
    """Kinetic Slippage Index (HPotter v1.01).
    Misst Preis-Effizienz relativ zum Volumen:
      KSI = (TrueRange²) / (Volume × EMA(Volume, 20)) × 1_000_000
    Hoch: Kurs steigt auf niedrigem Volumen → leerer Markt, Umkehr möglich
    Nahe 0: Volumen bewegt Kurs kaum → Orderdichte, Akkumulation/Distribution
    Returns: (ksi, ksi_signal, ksi_spike_bool)
    """
    n = len(closes)
    if n < max(atr_len, vol_ema_len, sig_len) + 5 or len(highs) < n or len(lows) < n or len(volumes) < n:
        return None, None, None, None
    try:
        import math
        # True Range
        tr_list = []
        for i in range(1, n):
            hl   = highs[i] - lows[i]
            hpc  = abs(highs[i] - closes[i-1])
            lpc  = abs(lows[i]  - closes[i-1])
            tr_list.append(max(hl, hpc, lpc))
        if len(tr_list) < vol_ema_len + sig_len:
            return None, None, None, None
        # EMA Volumen (vol_ema_len)
        def _ema_list(arr, span):
            k = 2.0 / (span + 1)
            out = [arr[0]]
            for v in arr[1:]:
                out.append(v * k + out[-1] * (1 - k))
            return out
        vols = volumes[1:]  # aligned mit tr_list
        ema_vol = _ema_list(vols, vol_ema_len)
        # KSI-Rohwert
        ksi_raw = []
        for i in range(len(tr_list)):
            v   = vols[i]
            ev  = ema_vol[i]
            raw = (tr_list[i] ** 2 / (v * ev)) * 1_000_000 if (v > 0 and ev > 0) else 0.0
            ksi_raw.append(raw)
        # KSI-Signal (EMA sig_len)
        ksi_sig = _ema_list(ksi_raw, sig_len)
        # Bug-Fix v2 (12.07.2026, Run #94-Diagnose): Rundungsproblem, nicht Volumen-Lücke.
        # Bei liquiden Large Caps: raw ≈ 1e-8 → round(x,4) = 0.0.
        # Fix: 10 Dezimalstellen + ksiRatio als dimensionslose Vergleichsgröße.
        # Letzten non-zero Bar verwenden (max 5 zurück, für Volumen-Lücken).
        ksi_last = sig_last = 0.0
        _last_idx = None
        for _back in range(1, min(6, len(ksi_raw)+1)):
            if ksi_raw[-_back] > 0:
                ksi_last  = ksi_raw[-_back]
                sig_last  = ksi_sig[-_back]
                _last_idx = len(ksi_raw) - _back
                break
        ksi_now  = round(ksi_last, 10)
        sig_now  = round(sig_last, 10)
        # ksiRatio: KSI / Signal — dimensionslos, über alle Ticker vergleichbar
        # > 1.0 = KSI über Signal (Ineffizienz steigt), < 1.0 = darunter
        ksi_ratio = round(ksi_last / sig_last, 3) if sig_last > 0 else None
        # Spike: strikte Kreuzung am letzten non-zero Bar (kein Fenster-Scan)
        spike = False
        if _last_idx is not None and _last_idx >= 1:
            spike = bool(ksi_raw[_last_idx] > ksi_sig[_last_idx] and
                         ksi_raw[_last_idx - 1] <= ksi_sig[_last_idx - 1])
        return ksi_now, sig_now, spike, ksi_ratio
    except Exception:
        return None, None, None, None


def calc_yang_zhang_sigma(closes, highs, lows, opens, lookback=20):
    """Yang-Zhang (2000) Volatilitätsschätzer — drift-invariant.
    σ² = σ²_overnight + k·σ²_co + (1-k)·σ²_RS
    Identisch mit ST-EP06 Normierung (12.07.2026).
    """
    import math
    n = len(closes)
    if n < lookback + 2 or len(highs) < n or len(lows) < n or len(opens) < n:
        return None
    try:
        MIN_SIGMA = 1e-10
        # Serien für lookback-Fenster
        or_vals, co_vals, rs_vals = [], [], []
        for i in range(n - lookback, n):
            if i < 1: continue
            lnOR = math.log(opens[i] / closes[i-1])
            lnCO = math.log(closes[i] / opens[i])
            lnHO = math.log(highs[i] / opens[i])
            lnHC = math.log(highs[i] / closes[i])
            lnLO = math.log(lows[i]  / opens[i])
            lnLC = math.log(lows[i]  / closes[i])
            or_vals.append(lnOR); co_vals.append(lnCO)
            rs_vals.append(lnHO * lnHC + lnLO * lnLC)
        if len(or_vals) < 5: return None
        def _var(arr):
            m = sum(arr) / len(arr)
            return sum((x - m)**2 for x in arr) / (len(arr) - 1)
        sq_or = _var(or_vals)
        sq_co = _var(co_vals)
        sq_rs = sum(rs_vals) / len(rs_vals)
        k  = 0.34 / (1.34 + (lookback + 1.0) / max(lookback - 1.0, 1.0))
        sq = sq_or + k * sq_co + (1 - k) * sq_rs
        return max(math.sqrt(max(sq, 0.0)), MIN_SIGMA)
    except Exception:
        return None


def calc_ics_trend(closes, highs, lows, opens, period=19, groups=5, thresh=0.5, sigma_len=20):
    """ST-EP06 Isotropic Trend Lines — 6-Skalen-Konsens (12.07.2026).
    Normiert log(Preis) mit Yang-Zhang σ → ICS-Winkel vergleichbar über alle Märkte.
    Block-Pipeline: highest/lowest → Geo-Mean → monotone Sequenz → Kanal-Fitting.
    Returns dict mit icsDirection, icsAngle, icsConsensus, icsChUpper,
    icsChLower, icsBoState, icsChannelPos
    """
    import math
    n = len(closes)
    MIN_SIGMA = 1e-10
    PI = math.pi
    SCALES = [3, 7, 13, 19, 29, 47]

    # Yang-Zhang σ
    opens_use = opens if opens is not None and len(opens) == n else closes
    sigma = calc_yang_zhang_sigma(closes, highs, lows, opens_use, sigma_len)
    if sigma is None or sigma < MIN_SIGMA:
        return {}

    def ics_line(p1, x1, p2, x2, target_x):
        """Log-lineare Extrapolation in ICS."""
        if x1 == x2 or p1 <= 0 or p2 <= 0:
            return p1
        y1 = math.log(p1) / sigma
        y2 = math.log(p2) / sigma
        yt = y1 + (y2 - y1) * (target_x - x1) / (x2 - x1)
        return math.exp(yt * sigma)

    def ics_angle(p1, x1, p2, x2):
        if x1 == x2 or p1 <= 0 or p2 <= 0:
            return 0.0
        y1 = math.log(p1) / sigma
        y2 = math.log(p2) / sigma
        return math.atan((y2 - y1) / (x2 - x1)) * 180.0 / PI

    def analyze_scale(per):
        needed = groups * per + 2
        if n < needed:
            return None
        gm, bhi, blo, bcx = [], [], [], []
        for i in range(groups):
            offset = i * per
            window_h = highs[-(offset+1):-(offset+per+1):-1]
            window_l = lows[-(offset+1):-(offset+per+1):-1]
            if not window_h or not window_l:
                return None
            hi = max(window_h); lo = min(window_l)
            if hi <= 0 or lo <= 0: return None
            gm.append(math.exp((math.log(hi) + math.log(lo)) / 2))
            bhi.append(hi); blo.append(lo)
            bcx.append(n - offset - per // 2)

        if len(gm) < 2: return None
        # Richtung: längste monotone Sequenz
        pd_ = 1 if gm[0] > gm[1] else -1
        seg = 1
        for i in range(1, groups - 1):
            if i + 1 >= len(gm): break
            d = 1 if gm[i] > gm[i+1] else -1
            if d == pd_: seg += 1
            else: break

        # ICS-Winkel
        angle = 0.0
        if seg < len(gm):
            angle = ics_angle(gm[seg], bcx[seg], gm[0], bcx[0])
        direction = 0 if abs(angle) <= thresh else pd_

        # Kanal-Fitting: 4 Extrema über trendenden Segment
        fHH = fLH = fHL = fLL = None
        xHH = xLH = xHL = xLL = 0
        for i in range(seg + 1):
            h, l, x = bhi[i], blo[i], bcx[i]
            if fHH is None or h > fHH: fHH = h; xHH = x
            if fLH is None or h < fLH: fLH = h; xLH = x
            if fHL is None or l > fHL: fHL = l; xHL = x
            if fLL is None or l < fLL: fLL = l; xLL = x

        now = n  # aktueller Bar-Index (relativ)
        ch_up = ch_lo = None
        if direction == 1:
            ch_up = ics_line(fLH, xLH, fHH, xHH, now)
            ch_lo = ics_line(fLL, xLL, fHL, xHL, now)
        elif direction == -1:
            ch_up = ics_line(fHH, xHH, fLH, xLH, now)
            ch_lo = ics_line(fHL, xHL, fLL, xLL, now)
        else:
            ch_up = fHH; ch_lo = fLL

        return {'dir': direction, 'angle': angle, 'ch_up': ch_up, 'ch_lo': ch_lo}

    # 6 Skalen parallel
    results_scales = []
    primary = None
    for sc in SCALES:
        r = analyze_scale(sc)
        results_scales.append(r)
        if sc == 19:
            primary = r  # primäre Skala

    if primary is None:
        return {}

    # Konsens-Zählung
    c_up = sum(1 for r in results_scales if r and r['dir'] == 1)
    c_dn = sum(1 for r in results_scales if r and r['dir'] == -1)
    c_rng = sum(1 for r in results_scales if r and r['dir'] == 0)
    consensus = max(c_up, c_dn, c_rng)

    # Kurs-Position im Kanal (0-100%)
    ch_up = primary.get('ch_up')
    ch_lo = primary.get('ch_lo')
    price = closes[-1]
    channel_pos = None
    if ch_up and ch_lo and ch_up > ch_lo and price > 0 and sigma > MIN_SIGMA:
        try:
            y     = math.log(price) / sigma
            y_lo  = math.log(ch_lo) / sigma
            y_hi  = math.log(ch_up) / sigma
            pos   = (y - y_lo) / (y_hi - y_lo)
            channel_pos = round(max(0.0, min(1.0, pos)) * 100, 1)
        except Exception:
            pass

    # Breakout-Zustand (vereinfacht: INSIDE/BO_UP/BO_DN)
    bo_state = 'INSIDE'
    if ch_up and ch_lo:
        if price > ch_up: bo_state = 'BO_UP'
        elif price < ch_lo: bo_state = 'BO_DN'

    return {
        'icsDirection':  primary.get('dir'),        # -1/0/1
        'icsAngle':      round(primary.get('angle', 0.0), 2),  # Grad
        'icsConsensus':  consensus,                 # Wie viele der 6 Skalen einig
        'icsConsensusBull': c_up,                   # Bullische Skalen
        'icsConsensusBear': c_dn,
        'icsChUpper':    round(ch_up, 4) if ch_up else None,
        'icsChLower':    round(ch_lo, 4) if ch_lo else None,
        'icsBoState':    bo_state,                  # INSIDE/BO_UP/BO_DN
        'icsChannelPos': channel_pos,               # 0-100% (0=Boden, 100=Decke)
        'icsSigma':      round(sigma, 6),           # Yang-Zhang σ
    }


def calc_composite_score(close, ema50, ema200, macd_hist, obv_trend, overheat, p_bull2bear, rsi):
    """Composite Score 0-100 → Note A+ bis F."""
    score = 50  # Neutral-Basis

    # MA-Signal (20%)
    if ema50 and close > ema50:   score += 10
    if ema200 and close > ema200: score += 10

    # MACD (20%)
    if macd_hist is not None:
        if   macd_hist > 0:  score += 20
        elif macd_hist < 0:  score -= 10

    # OBV (15%)
    if obv_trend is not None:
        if obv_trend > 0: score += 15
        else:             score -= 5

    # Überhitzung (Abzug, 15%)
    score -= round(overheat * 0.15)

    # Markov (10%)
    if p_bull2bear is not None:
        if   p_bull2bear > 0.25: score -= 15
        elif p_bull2bear > 0.15: score -= 8
        elif p_bull2bear < 0.05: score += 10

    # RSI (10%)
    if rsi is not None:
        if   rsi < 30: score += 10  # Überverkauft = Mean Reversion Potential
        elif rsi > 75: score -= 10  # Überkauft

    score = max(0, min(100, score))

    if   score >= 85: grade = "A+"
    elif score >= 70: grade = "A"
    elif score >= 55: grade = "B"
    elif score >= 40: grade = "C"
    elif score >= 25: grade = "D"
    else:             grade = "F"

    return score, grade


# ══════════════════════════════════════════════════════════════════════════════
# STRATEGIE-SCORING ENGINE v1.0 — Multi-Strategy Leaderboards
# Implementiert nach Gemini-Blueprint (Strategie-Matrix)
# Jede Funktion gibt normalisierten Score 0-100 zurueck
# ══════════════════════════════════════════════════════════════════════════════

def score_long_minervini(r: dict) -> int:
    """
    Minervini SEPA: Stage 2 Uptrend + VCP (Volatility Contraction) + Volumen-Ausbruch.
    Gemini-Refactoring v2: HVP-Integration (niedrige Vola = VCP-Ideal), strikterer Dist200.
    Pareto-Erweiterung v3 (11.07.2026, Pine-Script-Review-Nachgang): SMA150 in Trend-Kette
    ergänzt (echte 50>150>200-Prüfung statt nur 50>200), 200er-Steigung (~1 Monat) geprüft,
    52-Wochen-Tief-Abstand (klassisches Minervini-Kriterium: ≥30% über Tief) ergänzt.
    Echtes RS-Rating (Stufe 1: perfRsRaw in process_ticker, Stufe 2: Perzentil-Ranking
    in main() nach Ticker-Schleife) eingebaut als Gate 6 (v5.0, 12.07.2026, SUITE.md #14).
    rsRating 0-99: >=85 SEPA-Ideal (+25), >=70 IBD-Minimum (+15), >=50 Median (+5), <50 (-10).
    """
    s = 0
    price    = r.get("price", 0)
    ema50    = r.get("ema50")
    ema200   = r.get("ema200")
    sma150   = r.get("sma150")
    ema200_slope_up = r.get("ema200SlopeUp")
    pct_high = r.get("pctFromHigh52")
    low52    = r.get("low52")
    dist200  = r.get("dist200")
    vol_ratio= r.get("volRatio", 1) or 1
    obv      = r.get("obvTrend", 0) or 0
    macd_h   = r.get("macdHist")
    p_b2b    = r.get("pBull2Bear", 0) or 0
    rsi      = r.get("rsi")
    hvp      = r.get("hvp")
    avg_vol  = r.get("avgVol20")  # NEU: Absolutvolumen-Filter

    # Liquiditäts-Soft-Gate (21.07.2026): Trendfolge braucht institutionelle Beteiligung.
    # Kein harter Ausschluss (UIQ scannt auch Mid-Caps), aber signifikanter Malus.
    # Schwelle 500k/Tag: unter dieser Marke können große Fonds keine Position aufbauen.
    if avg_vol is not None and avg_vol < 500_000:
        s -= 20
    elif avg_vol is not None and avg_vol < 250_000:
        s -= 35  # Sehr dünnes Volumen — Stage-2-Trends nicht verlässlich

    # Gate 1: Stage 2 Uptrend — Pflicht (jetzt mit echter 50>150>200-Kette wenn verfügbar)
    if not ema50 or not ema200: return 0
    if price < ema50 or price < ema200 or ema50 < ema200: return 0
    if sma150 is not None:
        if price < sma150 or ema50 < sma150 or sma150 < ema200: return 0
        s += 25
    else:
        s += 18  # Fallback ohne 150er (zu wenig Historie) — etwas weniger Vertrauen

    # Gate 1b: 200-Tage-MA seit ~1 Monat steigend (Minervini-Kriterium 3 — Steigung, nicht Snapshot)
    if ema200_slope_up is True:    s += 8
    elif ema200_slope_up is False: s -= 10  # flache/fallende 200er = kein echter Stage-2-Trend

    # Gate 2: Naehe zum 52W-Hoch
    if pct_high is not None:
        if pct_high >= -5:    s += 20
        elif pct_high >= -10: s += 12
        elif pct_high >= -15: s += 6

    # Gate 2b: Abstand vom 52W-Tief (Minervini-Kriterium 6: ≥30% über Tief)
    if low52 and price:
        pct_from_low52 = (price / low52 - 1) * 100
        if pct_from_low52 >= 30:  s += 10
        elif pct_from_low52 < 15: s -= 10  # zu nah am Tief — vermutlich noch Stage 1

    # Gate 3: Abstand EMA200 — Gemini: Obergrenze von 50 auf 40 gesenkt
    if dist200 is not None:
        if 10 <= dist200 <= 40:   s += 15
        elif 5 <= dist200 < 10:   s += 8
        elif dist200 > 50:         s -= 15  # Gemini: von -10 auf -15 verschaerft

    # Gate 4: Volumen-Akkumulation
    if vol_ratio > 1.5:   s += 15
    elif vol_ratio > 1.2: s += 8
    if obv > 0:           s += 10

    # Gate 5: Momentum
    if macd_h is not None and macd_h > 0: s += 10

    # Gate 6: RS-Rating (Hauptkriterium, ersetzt bisherigen Markov-Proxy hier)
    # rsRating ist ein Universum-Perzentil (0-99), wird von main() Stufe 2 befuellt.
    # In score_long_minervini() wird es direkt aus dem r-Dict gelesen.
    rs_rating = r.get("rsRating")
    if rs_rating is not None:
        if rs_rating >= 85:   s += 25   # SEPA-Idealzone: Top-15% des Universums
        elif rs_rating >= 70: s += 15   # IBD-Mindestschwelle (klassisch: RS >= 70)
        elif rs_rating >= 50: s +=  5   # Median-Bereich: schwaches positives Signal
        else:                 s -= 10   # schwaecherer als Haelfte des Universums
    # Gate 6b: Markov (bleibt als Makro-Kontext-Signal, aber reduziert gewichtet)
    if p_b2b > 0.25:   s -= 10   # war -15, jetzt -10 (RS-Rating traegt Hauptlast)
    elif p_b2b < 0.08: s +=  5

    # Gate 7: HVP + VCP (Gemini-Fix: Gate 25→40 — verhindert Verpassen von Ausbruchstagen)
    if hvp is not None:
        if hvp <= 40:   s += 10  # Kontraktion UND frühe Ausbrüche erfasst (war ≤25 — zu eng)
        elif hvp >= 75: s -= 15  # Zu erratisch fuer SEPA

    # bbPos VCP-Erkennung: Stage-2 Coiling nahe Hochs = klassisches SEPA-Setup
    bbpos = r.get('bbPos')
    if bbpos is not None:
        if 0.70 <= bbpos <= 0.92:  s += 10  # VCP: Kompression nahe Hochs
        elif bbpos > 0.95:         s -= 5   # Überschießen — zu spät für Einstieg

    # Gate 8: RSI — Gemini: Schwelle von 85 auf 80 gesenkt
    if rsi and rsi > 80: s -= 15

    # Gate 9: AVWAP-Support-Distanz (TVA f_buyProbability Faktor 5, Sprint A Aug 2026)
    # distToAvwapPct: positiv = über AVWAP (Stärke), nahe AVWAP = optimale Kaufzone
    dist_avwap = r.get("distToAvwapPct")
    avwap_above = r.get("avwapAbove")
    if dist_avwap is not None and avwap_above is not None:
        if avwap_above:
            if   dist_avwap <= 2:   s += 15   # Direkt an AVWAP: idealer Einstieg (TVA: +15)
            elif dist_avwap <= 5:   s += 8    # Nahe AVWAP: gutes Setup
            elif dist_avwap <= 10:  s += 3    # Etwas über AVWAP: OK
            # >10% über AVWAP: kein Bonus (überdehnt)
        # Unter AVWAP: kein Malus hier (Gate 1 hat bereits EMA-Struktur gesichert)

    # ── TVA Sigmoid-Glättung (August 2026, nach f_buyProbability-Konzept) ────
    # Rohscore wird durch Sigmoid geglättet: verhindert extreme Sprünge
    # durch einzelne starke Signale, belohnt konsistente Signalhäufung.
    # Formel: 100 / (1 + e^(-0.06 * (raw - 50)))
    # Kalibrierung: raw=50 → sigmoid=50, raw=80 → ~82, raw=20 → ~18
    # Faktor 0.06 (vs. TVA 0.08): etwas weicher für Daily-Zeitreihen.
    import math as _math
    s_sigmoid = round(100.0 / (1.0 + _math.exp(-0.06 * (s - 50))))
    return max(0, min(100, s_sigmoid))


def score_long_breakout(r: dict) -> int:
    """
    Breakout-Long: Ausbruch nahe 52W-Hoch mit Volumen- und OBV-Bestätigung.
    Konzept: Minervini Stage-2 + strengerer 52W-Hoch-Filter (≤5% Abstand)
    + erhöhtes Volumen als Pflicht-Gate.

    Kriterien (Maximal ~100 Punkte):
    - Stage-2-Grundvoraussetzung: Kurs > EMA50 > EMA200 (sonst 0)
    - 52W-Hoch-Nähe: ≤5% = 30 Pts, ≤10% = 18 Pts, ≤15% = 8 Pts, sonst 0
    - Volumen-Bestätigung: volRatio ≥ 1.5 = 25 Pts, ≥ 1.2 = 15 Pts (Kern-Signal)
    - OBV-Akkumulation: obv > 0 = 15 Pts
    - Momentum: macdHist > 0 = 10 Pts
    - RS-Rating: ≥85 = 20 Pts, ≥70 = 10 Pts (Breakouts aus starkem Universum bevorzugen)
    """
    s = 0
    price   = r.get("price")
    ema50   = r.get("ema50")
    ema200  = r.get("ema200")
    pct_high = r.get("pctFromHigh52")
    vol_ratio = r.get("volRatio", 1) or 1
    obv     = r.get("obvTrend", 0) or 0
    macd_h  = r.get("macdHist")
    rs_rating = r.get("rsRating")
    avg_vol = r.get("avgVol20")  # NEU: Absolutvolumen-Filter

    # Pflicht-Gate: Stage-2-Aufwärtstrend
    if not price or not ema50 or not ema200: return 0
    if price < ema50 or price < ema200 or ema50 < ema200: return 0

    # Liquiditäts-Soft-Gate: Breakouts ohne institutionelles Volumen sind False Breaks
    if avg_vol is not None and avg_vol < 500_000:
        s -= 15
    elif avg_vol is not None and avg_vol < 250_000:
        s -= 25

    # Gate 1: 52W-Hoch-Nähe (Kernkriterium Breakout)
    if pct_high is None: return 0  # ohne 52W-Daten kein Breakout-Score
    if pct_high >= -5:    s += 30
    elif pct_high >= -10: s += 18
    elif pct_high >= -15: s += 8
    else: return 0  # >15% vom Hoch = kein Breakout-Kandidat

    # Gate 2: Volumen-Bestätigung (Pflicht für echten Breakout)
    if vol_ratio >= 1.5:   s += 25
    elif vol_ratio >= 1.2: s += 15
    # Kein Malus bei niedrigem Volumen — Score bleibt niedrig genug für Ausschluss

    # Gate 3: OBV-Akkumulation (zeigt institutionelles Interesse)
    if obv > 0: s += 15

    # Gate 4: Momentum-Bestätigung
    if macd_h is not None and macd_h > 0: s += 10

    # Gate 5: RS-Rating (Breakouts aus Relative-Stärke-Titeln bevorzugen)
    if rs_rating is not None:
        if rs_rating >= 85:   s += 20
        elif rs_rating >= 70: s += 10
        elif rs_rating < 50:  s -= 5  # schwache RS = Breakout wahrscheinlich False Break

    return min(100, max(0, s))


def score_long_swing(r: dict) -> int:
    """
    Swing-Pullback: EMA50-Bounce im Aufwaertstrend.
    Gemini-Fix v2: Richtungskorrektur EMA50-Abstand (nur UEBER EMA50 belohnen),
    Basis auf 20 erhoehen, HVP-Integration (moderate Vola bevorzugt).
    """
    s = 0
    price   = r.get("price", 0)
    ema50   = r.get("ema50")
    ema200  = r.get("ema200")
    rsi     = r.get("rsi")
    macd_h  = r.get("macdHist")
    bbpos   = r.get("bbPos")
    obv     = r.get("obvTrend", 0) or 0
    p_b2b   = r.get("pBull2Bear", 0) or 0
    hvp     = r.get("hvp")

    # Gate 1: Uebergeordneter Uptrend
    if not ema200 or price < ema200: return 0
    s += 20  # Gemini: Basis von 15 auf 20 erhoehen

    # Gate 2: Pullback-Zone
    if rsi is not None:
        if 30 <= rsi <= 48:   s += 25   # Gemini: engere Pullback-Zone
        elif 25 <= rsi < 30:  s += 15
        elif 48 < rsi <= 58:  s += 10
        elif rsi > 70:         s -= 15  # Gemini: haertere Abstrafung

    # Gate 3: Gemini-Fix — nur belohnen wenn Kurs UEBER oder exakt AM EMA50
    if ema50:
        if price >= ema50:
            dist50 = ((price / ema50) - 1) * 100
            if dist50 <= 2.5:   s += 20   # Praziser Bounce-Bereich
            elif dist50 <= 5.0: s += 12
        else:
            s -= 10  # Gemini: Abzug wenn EMA50 unterschritten

    # Gate 4: Bollinger Band
    if bbpos is not None:
        if bbpos <= 0.25:   s += 15
        elif bbpos <= 0.40: s += 8

    # Gate 5: OBV
    if obv >= 0: s += 10

    # Gate 6: MACD
    if macd_h is not None and macd_h > 0: s += 10

    # Gate 7: Markov
    if p_b2b > 0.25: s -= 20

    # Gate 8: HVP — moderate Vola bevorzugt (Gemini-Integration)
    if hvp is not None:
        if 20 <= hvp <= 60: s += 5
        elif hvp > 80:      s -= 15

    return max(0, min(100, s))


def score_long_mean_reversion(r: dict) -> int:
    """
    Mean Reversion Long: Extreme Kapitulation, weit unter EMA200.
    Gemini-Fix v2: HVP-Integration (hohe Vola = echter Bounce-Kandidat,
    niedrige Vola = Value Trap), RSI-Extremwert verschaerft.
    """
    s = 0
    price   = r.get("price", 0)
    ema200  = r.get("ema200")
    atr     = r.get("atr")
    rsi     = r.get("rsi")
    bbpos   = r.get("bbPos")
    overheat= r.get("overheat", 0) or 0
    vol_ratio = r.get("volRatio", 1) or 1
    hvp     = r.get("hvp")

    if not ema200 or not atr or atr == 0: return 0
    dist_atr = (price - ema200) / atr

    if dist_atr >= 0: return 0

    dist_abs = abs(dist_atr)
    if   dist_abs >= 4.0: s += 40
    elif dist_abs >= 3.0: s += 28
    elif dist_abs >= 2.0: s += 15
    else: return 0

    # Gemini: RSI-Extremwert von 20 auf 18 verschaerft
    if rsi is not None:
        if   rsi <= 18: s += 30
        elif rsi <= 25: s += 20
        elif rsi <= 30: s += 12
        elif rsi <= 35: s += 5

    # Gemini: BBPos-Schwelle verschaerft (nur 2 Stufen)
    if bbpos is not None:
        if   bbpos <= 0.05: s += 20
        elif bbpos <= 0.15: s += 12

    if vol_ratio >= 2.0: s += 10
    if overheat > 30:    s -= 10

    # HVP-Integration (Gemini): Gummiband-Effekt nur bei hoher hist. Vola
    if hvp is not None:
        if hvp >= 80:  s += 10  # Echter Bounce-Kandidat mit hist. Vola-Hintergrund
        elif hvp < 40: s -= 20  # Value Trap — keine lahmenden Enten einsammeln

    return max(0, min(100, s))


def score_long_dividend(r: dict) -> int:
    """
    Dividend Income Score (0-100) — Backlog #13b, 28.07.2026.

    Ziel: Qualitäts-Dividendentitel für CSP/CC-Unterlegung und Income-Portfolio.
    Kein reiner Hochdividenden-Filter — Qualität vor Rendite.

    Felder (aus enrich_with_fundamentals, nur für Shortlist-Kandidaten verfügbar):
      divYield    — Dividendenrendite % (optimal: 2–6%)
      payoutRatio — Ausschüttungsquote % (nachhaltig: <75%)
      fcfYield    — FCF-Yield % (Qualitätsgate: >0)
      debtToEquity— Verschuldung (konservativ: <150)
      roe         — Return on Equity % (Qualität: >10%)

    Technische Basis (immer verfügbar):
      ema50/ema200 — Trend-Gate (kein Div-Catch in Downtrend)
      rsi          — kein überhitzter Einstieg
      regime       — Ticker-Markov (bull/side bevorzugt)
    """
    s = 0
    price     = r.get("price", 0)
    ema50     = r.get("ema50")
    ema200    = r.get("ema200")
    rsi       = r.get("rsi")
    regime    = (r.get("regime") or "").lower()

    # Fundamental-Felder (nur für Shortlist-Kandidaten nach Enrichment verfügbar)
    div_yield = r.get("divYield")       # %
    payout    = r.get("payoutRatio")    # %
    fcf_yield = r.get("fcfYield")       # %
    d_eq      = r.get("debtToEquity")
    roe       = r.get("roe")            # %

    if not price or price <= 0: return 0

    # ── Gate: Kein Dividendentitel ohne messbare Ausschüttung ────────────────
    if not div_yield or div_yield < 1.0: return 0

    # ── Gate: Technischer Trend — kein Div-Catch in echtem Downtrend ─────────
    if ema200 and price < ema200 * 0.92: return 0   # >8% unter EMA200 = Downtrend

    # ── Dividendenrendite (Kern-Score) ────────────────────────────────────────
    if   div_yield >= 5.0: s += 20   # Hochdividende — attraktiv, aber Qualität prüfen
    elif div_yield >= 3.0: s += 30   # Sweet Spot: gute Rendite + meist nachhaltig
    elif div_yield >= 2.0: s += 20   # Solide Basisrendite
    elif div_yield >= 1.0: s += 10   # Schwacher Starter — Wachstumsdividende möglich

    # Bonus: Hochdividende NUR wenn FCF-gedeckt (kein Div-Trap)
    if div_yield >= 5.0 and fcf_yield and fcf_yield > 0:
        s += 10   # FCF-gedeckte Hochdividende = echter Wert

    # ── Ausschüttungsquote — Nachhaltigkeit ──────────────────────────────────
    if payout is not None:
        if   payout <= 40:  s += 20  # Konservativ — viel Wachstumspuffer
        elif payout <= 60:  s += 15  # Gesund
        elif payout <= 75:  s += 8   # Akzeptabel
        elif payout <= 90:  s += 0   # Grenzwertig
        else:               s -= 15  # Nicht nachhaltig (>90%)

    # ── FCF-Yield — Qualitätsgate ────────────────────────────────────────────
    if fcf_yield is not None:
        if   fcf_yield >= 6: s += 15  # Exzellente Cash-Generierung
        elif fcf_yield >= 3: s += 10  # Solide
        elif fcf_yield >= 0: s += 3   # Neutral
        else:                s -= 20  # Cash-Burner — Dividende auf Pump

    # ── Return on Equity — Unternehmensqualität ───────────────────────────────
    if roe is not None:
        if   roe >= 20: s += 10
        elif roe >= 10: s += 5
        elif roe <  0:  s -= 10

    # ── Verschuldung ─────────────────────────────────────────────────────────
    if d_eq is not None:
        if   d_eq > 300: s -= 15
        elif d_eq > 150: s -= 8

    # ── Technisches Timing ────────────────────────────────────────────────────
    if ema50  and price > ema50:  s += 8   # Kurzfristiger Aufwärtstrend
    if ema200 and price > ema200: s += 7   # Langfristig gesund
    if rsi:
        if   rsi < 35: s += 10  # Günstiger Einstieg
        elif rsi > 70: s -= 8   # Überhitzt — warten

    # ── Regime-Bonus ─────────────────────────────────────────────────────────
    if regime in ("bull", "side"): s += 5

    return max(0, min(100, s))


def score_long_value(r: dict) -> int:
    """
    Value Score (0-100) — Backlog #13b, 28.07.2026.

    Ziel: Günstig bewertete Qualitätstitel mit positivem Catalyst-Potenzial.
    Kein reiner Graham-Screen — Kombination aus Bewertung + Qualität + Momentum.

    Felder (aus enrich_with_fundamentals):
      peForward   — Forward KGV (günstig: <20, sehr günstig: <15)
      pb          — Price/Book (günstig: <3, sehr günstig: <1.5)
      fcfYield    — FCF-Yield % (Qualitätsgate: >3%)
      roe         — Return on Equity % (Qualität: >10%)
      analystUpside — Konsens-Upside % (Catalyst: >10%)
      debtToEquity— Verschuldungsgate

    Technische Basis:
      ema50/ema200 — kein Kauf fallender Messer
      rsi          — moderate Bewertung bevorzugt
    """
    s = 0
    price     = r.get("price", 0)
    ema50     = r.get("ema50")
    ema200    = r.get("ema200")
    rsi       = r.get("rsi")
    regime    = (r.get("regime") or "").lower()

    pe_fwd    = r.get("peForward")
    pb        = r.get("pb")
    fcf_yield = r.get("fcfYield")
    roe       = r.get("roe")
    upside    = r.get("analystUpside")
    d_eq      = r.get("debtToEquity")

    if not price or price <= 0: return 0

    # ── Gate: Mindestens ein Bewertungsanker muss vorhanden sein ─────────────
    if pe_fwd is None and pb is None and fcf_yield is None: return 0

    # ── Gate: Kein fallender Messer — EMA200-Boden ───────────────────────────
    if ema200 and price < ema200 * 0.88: return 0   # >12% unter EMA200

    # ── Forward KGV ──────────────────────────────────────────────────────────
    if pe_fwd is not None:
        if   pe_fwd <= 10: s += 30   # Sehr günstig (Deep Value)
        elif pe_fwd <= 15: s += 25   # Günstig
        elif pe_fwd <= 20: s += 15   # Moderat bewertet
        elif pe_fwd <= 25: s += 5    # Fair
        elif pe_fwd <= 35: s -= 5    # Teuer
        else:              s -= 15   # Sehr teuer (>35x)

    # ── Price/Book ────────────────────────────────────────────────────────────
    if pb is not None:
        if   pb <= 1.0: s += 20   # Unter Buchwert — klassischer Value
        elif pb <= 1.5: s += 15
        elif pb <= 2.5: s += 8
        elif pb <= 4.0: s += 0
        else:           s -= 8    # Teures Wachstum (kein Value-Kandidat)

    # ── FCF-Yield — operativer Beweis ────────────────────────────────────────
    if fcf_yield is not None:
        if   fcf_yield >= 8: s += 25  # Exzellent
        elif fcf_yield >= 5: s += 18
        elif fcf_yield >= 3: s += 10
        elif fcf_yield >= 0: s += 3
        else:                s -= 15  # Negativer FCF = kein Value

    # ── ROE — Qualitätsfilter (Value Trap vermeiden) ──────────────────────────
    if roe is not None:
        if   roe >= 20: s += 15
        elif roe >= 12: s += 10
        elif roe >= 5:  s += 3
        elif roe <  0:  s -= 15   # Verlustbetrieb — Value Trap-Warnung

    # ── Analyst-Upside — externer Catalyst ───────────────────────────────────
    if upside is not None:
        if   upside >= 30: s += 15
        elif upside >= 15: s += 10
        elif upside >= 5:  s += 5
        elif upside <  0:  s -= 10  # Konsens sieht Downside

    # ── Verschuldung ─────────────────────────────────────────────────────────
    if d_eq is not None:
        if   d_eq > 300: s -= 20  # Hoch verschuldet = Value Trap-Risiko
        elif d_eq > 150: s -= 10

    # ── Technisches Timing ────────────────────────────────────────────────────
    if ema50  and price > ema50:  s += 5
    if ema200 and price > ema200: s += 5
    if rsi:
        if   rsi < 40:          s += 10  # Günstiges Einstiegsfenster
        elif 40 <= rsi <= 60:   s += 5   # Neutral — akzeptabel
        elif rsi > 70:          s -= 5   # Teures Momentum — Value-Timing ungünstig

    # ── Regime ───────────────────────────────────────────────────────────────
    if regime in ("bull", "side"): s += 5

    return max(0, min(100, s))


def score_short_breakdown(r: dict) -> int:
    """
    Short Breakdown: Death-Cross-Bereich, fallender OBV, Distribution.
    Gemini-Fix v2: RSI-Gate entschaerft (dynamische Breakdowns erhalten),
    Score-Werte entzerrt (Max war 140 → jetzt ~100), HVP-Integration.
    """
    s = 0
    price    = r.get("price", 0)
    ema50    = r.get("ema50")
    ema200   = r.get("ema200")
    atr      = r.get("atr")
    rsi      = r.get("rsi")
    macd_h   = r.get("macdHist")
    obv      = r.get("obvTrend", 0) or 0
    vol_ratio= r.get("volRatio", 1) or 1
    regime   = (r.get("regime") or "").lower()
    bbpos    = r.get("bbPos")
    hvp      = r.get("hvp")

    if not ema200 or price <= 0: return 0
    if ema50 and price > ema50 * 1.02: return 0
    if price > ema200 * 0.995: return 0
    if atr and atr > 0:
        if (price - ema200) / atr < -6.0: return 0  # Kapitulation → MR, kein Short
    s += 15  # Gemini: von 20 auf 15 gesenkt (Score-Entzerrung)

    if ema50 and ema50 < ema200: s += 10  # Gemini: von 15 auf 10
    if ema50 and price < ema50:  s += 10

    # Gemini-Fix: RSI-Gate entschaerft — dynamische Breakdowns nicht abschneiden
    if rsi is not None:
        if rsi < 20 or rsi > 65: return 0   # <20 = zu spaet, >65 = Bullen-Struktur
        if 30 <= rsi <= 45:   s += 15        # Gemini: von 20 auf 15
        elif 20 <= rsi < 30:  s += 8         # Dynamische Breakdowns erlaubt

    if obv is not None and obv < 0:  s += 10  # Gemini: von 15 auf 10
    if macd_h is not None and macd_h < 0: s += 10  # Gemini: von 15 auf 10

    if bbpos is not None and bbpos <= 0.25: s += 10  # Gemini: vereinfacht

    if "bear" in regime: s += 10
    if vol_ratio > 1.3:  s += 10  # Gemini: von 1.2 auf 1.3 (strenger)

    # HVP-Integration (Gemini): steigende Vola = Short-Dynamik
    if hvp is not None and hvp >= 65: s += 10

    # TVA f_sellProbability: Sigmoid-Glättung analog score_long_minervini (v5.25.0)
    # Verhindert extreme Sprünge, belohnt Signalhäufung — k=0.06 (Daily-Standard TVA)
    import math as _math
    s_sigmoid = round(100.0 / (1.0 + _math.exp(-0.06 * (s - 50))))
    return max(0, min(100, s_sigmoid))


def calc_squeeze_risk(r: dict) -> int:
    """
    Short-Squeeze-Risiko-Proxy (Gemini-Blueprint, 01.07.2026).
    Kein Short-Interest-API verfügbar — Proxy aus Volumen-/Vola-Struktur.
    Gibt Score 0-100 zurück: >=70 = hartes Gate für alle Short-Strategien.

    Kernlogik: Aktie im Keller (BB-Bottom) + plötzlicher Volumen-Spike an
    grünem Tag + historisch tiefes Volatilität-Percentil → elastische Feder,
    Squeeze-Wahrscheinlichkeit sehr hoch.
    """
    hvp      = r.get("hvp")
    rsi      = r.get("rsi")
    bbpos    = r.get("bbPos")
    vol_ratio= r.get("volRatio", 1) or 1
    price    = r.get("price", 0)
    open_    = r.get("open_last")   # Intraday-Open nicht immer verfügbar

    score = 0

    # Primärsignal: HVP extrem niedrig + RSI überverkauft → aufgebaute Spannung
    if hvp is not None and hvp < 15:
        score += 30
    elif hvp is not None and hvp < 25:
        score += 15

    if rsi is not None and rsi < 25:
        score += 25
    elif rsi is not None and rsi < 35:
        score += 12

    # BB-Position im Keller (aufgestaute Energie)
    if bbpos is not None and bbpos < 0.10:
        score += 20
    elif bbpos is not None and bbpos < 0.20:
        score += 10

    # Volumen-Spike (Proxy für institutionelles Eindecken)
    if vol_ratio >= 2.0:
        score += 20
    elif vol_ratio >= 1.5:
        score += 10

    return max(0, min(100, score))


def calc_ko_short_leverage(r: dict) -> int:
    """
    Dynamische KO-Short-Hebelempfehlung (Gemini-Blueprint, 01.07.2026).
    Formel: Hebel = clamp(1.5 / (ATR / Preis), 3, 8).
    Hohe ATR = niedriger Hebel (weiter KO-Strike-Abstand nötig) und umgekehrt.
    Gibt empfohlenen Hebel als Integer zurück (3-8).
    """
    price = r.get("price", 0)
    atr   = r.get("atr")
    if not price or not atr or atr <= 0:
        return 3   # konservativer Fallback
    atr_pct = atr / price
    if atr_pct <= 0:
        return 3
    leverage = 1.5 / atr_pct
    return max(3, min(8, round(leverage)))


def score_short_fading(r: dict) -> int:
    """
    Short Fading (FOMO-Climax): Extreme Ueberdehnung + Kauf-Erschoepfung.
    Gemini-Fix v2: BBPos-Schwelle 0.92->0.85, HVP Squeeze-Schutz.
    Gemini-Review 01.07.2026: Squeeze-Risk-Gate + Sektor-RS-Boost.
    """
    s = 0
    price    = r.get("price", 0)
    ema200   = r.get("ema200")
    atr      = r.get("atr")
    rsi      = r.get("rsi")
    bbpos    = r.get("bbPos")
    overheat = r.get("overheat", 0) or 0
    vol_ratio= r.get("volRatio", 1) or 1
    p_b2b    = r.get("pBull2Bear", 0) or 0
    obv      = r.get("obvTrend", 0) or 0
    hvp      = r.get("hvp")
    high52   = r.get("high52")

    if not ema200 or not atr or atr == 0: return 0

    # Hartes Gate (Gemini): Penny-Stock-Schutz
    if price < 15.0: return 0

    # Hartes Gate (Gemini): Niemals gegen säkulare Allzeithochs shorten
    if high52 and price >= high52 * 0.99: return 0

    # Hartes Gate (Gemini 01.07.2026): Squeeze-Risk aus process_ticker() lesen
    # (dort mit Zugriff auf hist_df/direktionalem Volumen-Check berechnet).
    squeeze_risk = r.get("squeezeRisk") or 0
    if squeeze_risk >= 70: return 0   # Zu gefährlich — kein Fading-Short

    dist_atr = (price - ema200) / atr

    if dist_atr < 2.5: return 0
    if   dist_atr >= 4.0: s += 30
    elif dist_atr >= 3.0: s += 20
    else:                  s += 15

    if rsi is None or rsi <= 68: return 0
    if   rsi >= 80: s += 25
    elif rsi >= 75: s += 18
    else:           s += 10

    # Gemini: BBPos-Schwelle von 0.92 auf 0.85 gesenkt
    if bbpos is not None and bbpos >= 0.85: s += 15

    if   overheat >= 75: s += 15
    elif overheat >= 55: s += 8

    # Gemini: Kauf-Erschoepfung
    if vol_ratio and vol_ratio < 0.80: s += 10
    if obv < 0:                         s += 7

    if p_b2b > 0.20: s += 10

    # HVP-Integration (Gemini): Squeeze-Schutz — KRITISCH
    if hvp is not None:
        if hvp >= 85:   s -= 20  # Short-Squeeze / Meme-Stock Gefahr
        elif hvp <= 40: s += 8   # Ruhiger Erschoepfungs-Peak

    # Sektor-RS-Boost (Gemini 01.07.2026): Schwacher Sektor verstärkt Fading-Signal.
    # Nutzt sektor_rs (relatives Momentum des Sektor-ETFs) falls in r vorhanden.
    # Wird in build_leaderboards() gesetzt wenn Sektor-Daten geladen wurden.
    sector_rs = r.get("_sector_rs5")
    if sector_rs is not None and sector_rs < -1.0:
        # Sektor underperformt SPY um >1% (5-Tage) → Tailwind für Short
        s += 15 if sector_rs < -2.0 else 8

    return max(0, min(100, s))


def calc_last_swing_high(highs: list, lookback: int = 20) -> float | None:
    """Berechnet das letzte signifikante Swing-Hoch (fuer Short Stop-Loss)."""
    if len(highs) < lookback + 2:
        return None
    window = highs[-(lookback+2):-1]   # ohne letzten Bar
    # Swing-Hoch = lokales Maximum (hoeher als n-1 und n+1)
    swing_highs = []
    for i in range(1, len(window)-1):
        if window[i] > window[i-1] and window[i] > window[i+1]:
            swing_highs.append(window[i])
    return round(max(swing_highs), 4) if swing_highs else round(max(window), 4)


def calc_last_swing_low(lows: list, lookback: int = 20) -> float | None:
    """Berechnet das letzte signifikante Swing-Tief (fuer Long Stop-Loss)."""
    if len(lows) < lookback + 2:
        return None
    window = lows[-(lookback+2):-1]
    swing_lows = []
    for i in range(1, len(window)-1):
        if window[i] < window[i-1] and window[i] < window[i+1]:
            swing_lows.append(window[i])
    return round(min(swing_lows), 4) if swing_lows else round(min(window), 4)




# ── RS-RANK SCORE (IOS Konzept-Integration, August 2026) ─────────────────────
# Misst Relative Stärke einer Aktie vs. SPY+IWM über 3M/6M-Zeithorizonte.
# 6 Bedingungen analog IOS Institutional Momentum Engine (rs001–rs006).
# Benchmark: Beide SPY (Large Cap) und IWM (Small/Mid Cap) parallel.
def compute_rs_rank_score(ticker_hist, spy_hist, iwm_hist) -> dict:
    """
    Berechnet RS-Rank Score (0-100) vs. SPY und IWM.
    ticker_hist, spy_hist, iwm_hist: yfinance DataFrames mit 'Close'-Spalte.
    Returns dict mit rs_score, rs_score_spy, rs_score_iwm, rs_new_high,
                    ret_3m, ret_6m, rs_grade.
    """
    try:
        close_t   = ticker_hist["Close"].dropna()
        close_spy = spy_hist["Close"].dropna()
        close_iwm = iwm_hist["Close"].dropna()
        if len(close_t) < 63 or len(close_spy) < 63 or len(close_iwm) < 63:
            return {"rs_score": None, "rs_grade": None}

        def _score_vs_bench(close_ticker, close_bench):
            rs_line = close_ticker / close_bench
            rs_ma20 = rs_line.rolling(20).mean()
            rs_ma50 = rs_line.rolling(50).mean()

            ret_3m_t = (close_ticker.iloc[-1] / close_ticker.iloc[-63]  - 1) * 100
            ret_3m_b = (close_bench.iloc[-1]  / close_bench.iloc[-63]   - 1) * 100
            ret_6m_t = ret_6m_b = None
            if len(close_ticker) >= 126 and len(close_bench) >= 126:
                ret_6m_t = (close_ticker.iloc[-1] / close_ticker.iloc[-126] - 1) * 100
                ret_6m_b = (close_bench.iloc[-1]  / close_bench.iloc[-126]  - 1) * 100

            rs001 = bool(rs_line.iloc[-1] > rs_ma20.iloc[-1])                        # RS > MA20
            rs002 = bool(rs_ma20.iloc[-1] > rs_ma50.iloc[-1])                        # MA20 > MA50
            rs003 = bool(rs_line.iloc[-1] > rs_line.iloc[-20])                       # RS steigt 20T
            rs004 = bool(ret_3m_t > ret_3m_b)                                        # 3M outperform
            rs005 = bool(ret_6m_t is not None and ret_6m_b is not None
                         and ret_6m_t > ret_6m_b)                                    # 6M outperform
            rs006 = bool(rs_line.iloc[-1] >= rs_line.iloc[-63:].max())               # RS 63T-Hoch

            score = min(
                (15 if rs001 else 0) + (15 if rs002 else 0) +
                (20 if rs003 else 0) + (20 if rs004 else 0) +
                (20 if rs005 else 0) + (10 if rs006 else 0),
                100
            )
            return score, rs006, ret_3m_t, ret_6m_t

        score_spy, rs_new_high_spy, ret_3m, ret_6m = _score_vs_bench(close_t, close_spy)
        score_iwm, rs_new_high_iwm, _,      _      = _score_vs_bench(close_t, close_iwm)

        # Kombinierter Score: Durchschnitt beider Benchmarks
        rs_score = round((score_spy + score_iwm) / 2)
        rs_new_high = rs_new_high_spy or rs_new_high_iwm

        grades = [(95,"A+"),(90,"A"),(85,"A-"),(80,"B+"),(75,"B"),
                  (70,"B-"),(65,"C+"),(60,"C"),(55,"C-"),(40,"D")]
        rs_grade = next((g for s, g in grades if rs_score >= s), "F")

        return {
            "rs_score":     rs_score,
            "rs_score_spy": score_spy,
            "rs_score_iwm": score_iwm,
            "rs_new_high":  rs_new_high,
            "ret_3m":       round(ret_3m, 1) if ret_3m is not None else None,
            "ret_6m":       round(ret_6m, 1) if ret_6m is not None else None,
            "rs_grade":     rs_grade,
        }
    except Exception as _e:
        log.debug(f"compute_rs_rank_score Fehler: {_e}")
        return {"rs_score": None, "rs_grade": None}


# ── DISTRIBUTION DAYS ZÄHLER (IOS Konzept-Integration, August 2026) ──────────
# O'Neil/IBD: Index fällt >0.2% bei höherem Volumen = institutionelles Verkaufen.
# 4–5 DD in 25 Tagen = Watch, ≥6 DD = Danger (Long-Positionen reduzieren).
def compute_distribution_days(spy_hist, qqq_hist, lookback: int = 25) -> dict:
    """
    Zählt Distribution Days für SPY und QQQ in den letzten `lookback` Handelstagen.
    Returns dict mit dd_spy, dd_qqq, dd_score (0-100), dd_alert, dd_severity.
    """
    try:
        def _count_dd(hist):
            close = hist["Close"].dropna()
            vol   = hist["Volume"].dropna()
            if len(close) < lookback + 2 or len(vol) < lookback + 2:
                return 0
            count = 0
            for i in range(1, lookback + 1):
                idx = -(i)
                try:
                    pct_chg   = (close.iloc[idx] / close.iloc[idx - 1] - 1) * 100
                    vol_ratio = vol.iloc[idx] / vol.iloc[idx - 1] if vol.iloc[idx - 1] > 0 else 0
                    if pct_chg <= -0.2 and vol_ratio > 1.0:
                        count += 1
                except (IndexError, ZeroDivisionError):
                    pass
            return count

        dd_spy = _count_dd(spy_hist)
        dd_qqq = _count_dd(qqq_hist)
        dd_max  = max(dd_spy, dd_qqq)

        # Score: 100 = keine DD, sinkt mit jedem DD (6 DD = 10 Punkte)
        # Score: erweiterte Skala (16.08.2026-Fix, Axel-Deep-Debug-Anfrage).
        # Vorher: dd_score = max(0, 100 - dd_max*15) — floorte bei JEDEM
        # dd_max>=7 (100-15*7=-5) hart auf 0. QQQ lag seit Wochen konstant bei
        # 7-9 DD, wodurch der Score wochenlang unveraendert bei 0 stand und
        # optisch wie "eingefroren" wirkte, obwohl dd_spy/dd_qqq selbst sich
        # taeglich aenderten (per Snapshot-Vergleich 04./07./13./16.08.
        # verifiziert: 2/7 -> 6/9 -> 5/8 -> 5/8 — Aenderung vorhanden, nur vom
        # gesaettigten Score nicht mehr sichtbar). Fix: lineare Skala bis
        # dd_max=12 (realistischer Rahmen fuer ein 25-Handelstage-Fenster),
        # dadurch bleibt der Score auch oberhalb der alten 6.67-DD-Schwelle
        # noch differenzierend. Severity-Schwellen (Watch>=4, Danger>=6)
        # unveraendert, nur der Score selbst betroffen.
        DD_SCORE_MAX_DD = 12
        dd_score = max(0, round(100 - dd_max * (100 / DD_SCORE_MAX_DD)))

        severity = ("Danger" if dd_max >= 6 else
                    "Watch"  if dd_max >= 4 else "None")

        return {
            "dd_spy":      dd_spy,
            "dd_qqq":      dd_qqq,
            "dd_max":      dd_max,
            "dd_score":    dd_score,
            "dd_alert":    dd_max >= 4,
            "dd_severity": severity,
            "dd_lookback": lookback,
        }
    except Exception as _e:
        log.warning(f"compute_distribution_days Fehler: {_e}")
        return {"dd_spy": None, "dd_qqq": None, "dd_max": None, "dd_score": None,
                "dd_alert": False, "dd_severity": "None"}


# ── ANCHORED VWAP (Zeiierman-Konzept, August 2026) ───────────────────────────
# EWMA-basierter VWAP verankert am letzten 52W-Tief des Tickers.
# Formel: alpha = 1 - exp(-ln(2) / apt)  →  EWMA auf kumuliertem PV/V
# Vorteil vs. klassischem VWAP: ältere Bars werden exponentiell weniger gewichtet.
# Ankerpunkt 52W-Tief: institutionell relevante Unterstützungszone.
def compute_anchored_vwap(hist, apt: int = 20) -> dict:
    """
    Berechnet Anchored VWAP (AVWAP) ab letztem 52W-Tief.
    hist: yfinance DataFrame mit Close/High/Low/Volume-Spalten.
    apt:  Adaptive Price Tracking (Half-Life in Bars, Default 20 = ~14 Tage).
    Returns dict: avwap, avwapAnchorDate, avwapAnchorPrice,
                  distToAvwapPct, avwapAbove, avwapSlope
    """
    try:
        import math as _math
        close  = hist["Close"].dropna()
        high   = hist["High"].dropna()
        low    = hist["Low"].dropna()
        volume = hist["Volume"].dropna()

        if len(close) < 20:
            return {"avwap": None, "avwapAnchorDate": None}

        # HLC3 als Typischer Preis (wie im Pine Script)
        hlc3 = (high + low + close) / 3.0

        # Lookback: maximal 252 Bars (1 Handelsjahr)
        lookback = min(252, len(close))
        close_lb  = close.iloc[-lookback:]
        low_lb    = low.iloc[-lookback:]
        high_lb   = high.iloc[-lookback:]
        hlc3_lb   = hlc3.iloc[-lookback:]
        vol_lb    = volume.iloc[-lookback:]

        # Ankerpunkt: Index des 52W-Tiefs im Lookback-Fenster
        anchor_idx_rel = int(low_lb.values.argmin())
        anchor_date    = low_lb.index[anchor_idx_rel]
        anchor_price   = float(low_lb.iloc[anchor_idx_rel])

        # EWMA-Alpha aus Half-Life (Zeiierman-Formel)
        alpha = 1.0 - _math.exp(-_math.log(2.0) / max(1.0, apt))

        # EWMA-VWAP ab Ankerpunkt
        seg_hlc3 = hlc3_lb.iloc[anchor_idx_rel:]
        seg_vol  = vol_lb.iloc[anchor_idx_rel:]

        if len(seg_hlc3) < 2:
            return {"avwap": None, "avwapAnchorDate": None}

        # Initialisierung am Ankerpunkt
        p_ewma   = float(seg_hlc3.iloc[0] * seg_vol.iloc[0])
        vol_ewma = float(seg_vol.iloc[0])

        avwap_series = []
        for i in range(1, len(seg_hlc3)):
            pxv      = float(seg_hlc3.iloc[i] * seg_vol.iloc[i])
            v_i      = float(seg_vol.iloc[i])
            p_ewma   = (1.0 - alpha) * p_ewma   + alpha * pxv
            vol_ewma = (1.0 - alpha) * vol_ewma + alpha * v_i
            vap      = p_ewma / vol_ewma if vol_ewma > 0 else None
            avwap_series.append(vap)

        if not avwap_series or avwap_series[-1] is None:
            return {"avwap": None, "avwapAnchorDate": None}

        avwap_now   = avwap_series[-1]
        price_now   = float(close.iloc[-1])

        # Distanz zum AVWAP
        dist_pct    = round((price_now - avwap_now) / avwap_now * 100, 2) \
                      if avwap_now > 0 else None

        # Slope: AVWAP-Änderung über letzte 5 Bars (positiv = steigend)
        avwap_slope = None
        if len(avwap_series) >= 6:
            avwap_slope = round(
                (avwap_series[-1] - avwap_series[-6]) / avwap_series[-6] * 100, 3
            ) if avwap_series[-6] > 0 else None

        return {
            "avwap":            round(avwap_now, 4),
            "avwapAnchorDate":  str(anchor_date.date()),
            "avwapAnchorPrice": round(anchor_price, 4),
            "distToAvwapPct":   dist_pct,
            "avwapAbove":       bool(price_now >= avwap_now),
            "avwapSlope":       avwap_slope,   # % Änderung über 5 Bars (positiv=steigend)
        }
    except Exception as _e:
        log.debug(f"compute_anchored_vwap Fehler: {_e}")
        return {"avwap": None, "avwapAnchorDate": None,
                "avwapAnchorPrice": None, "distToAvwapPct": None,
                "avwapAbove": None, "avwapSlope": None}


# ── ORDER BLOCK DETECTOR (Hybrid: Zeiierman + BigBeluga + Flux, August 2026) ─
# Detection:  Zeiierman Candle-Flip + ATR-Body-Filter
# Ranking:    qualityScore = size*100 + volScore*10 + trendScore*20
#                            - mitigation*50 - age*0.1
# Volumen:    BigBeluga: obVolPct = segmentVol/totalVol
# Strength:   Flux: bullVolPct vs bearVolPct innerhalb der OB-Zone
# Mitigation: fillDistance/zoneSize (0-100%)

# ── TVA INDICATORS: ADX + DI + Efficiency Ratio (August 2026) ─────────────────
# Basis für TVA Sprint A: f_marketRegime + f_chopIndex aus TVA MathLibrary.
# Alle vectorized via numpy — kein Overhead für 700 Ticker.
def compute_tva_indicators(hist, adx_len=14, er_len=10) -> dict:
    """
    Berechnet ADX, DI+, DI-, Efficiency Ratio und TVA-abgeleitete Regime/Chop-Scores.

    ADX/DI nach Wilder: identisch mit TVA f_htfBundle-Inputs.
    Efficiency Ratio (Perry Kaufman): ER = NetMove / SumMoves über er_len Bars.
      ER=1.0 = perfekter Trend, ER=0.0 = reines Rauschen.

    TVA f_marketRegime (portiert):
      composite = adxScore + erScore + volExpanding + bbExpanding
      8 Regime: Strong Trend Up/Down, Trend Up/Down, Choppy, Volatile, Range, Transitioning
      3-Bar-Hold: verhindert Regime-Flipping

    TVA f_chopIndex (portiert):
      chop = adxChop(30%) + diCancel(25%) + erChop(25%) + bbSqueeze(20%)
      0=kein Chop, 100=maximaler Chop

    Returns dict mit allen Feldern oder Null-Dict bei Fehler.
    """
    import numpy as _np
    _empty = {
        "adx": None, "diPlus": None, "diMinus": None,
        "efficiencyRatio": None, "tvaRegime": None,
        "tvaRegimeConf": None, "chopIndex": None, "chopLabel": None,
    }
    try:
        hi  = hist["High"].dropna().values
        lo  = hist["Low"].dropna().values
        cl  = hist["Close"].dropna().values
        n   = len(cl)
        if n < adx_len * 2 + 5:
            return _empty

        # ── True Range ──────────────────────────────────────────────────────
        tr = _np.maximum(
            hi[1:] - lo[1:],
            _np.maximum(
                _np.abs(hi[1:] - cl[:-1]),
                _np.abs(lo[1:] - cl[:-1])
            )
        )

        # ── Directional Movement ────────────────────────────────────────────
        up   = hi[1:] - hi[:-1]
        down = lo[:-1] - lo[1:]
        dm_plus  = _np.where((up > down) & (up > 0), up,   0.0)
        dm_minus = _np.where((down > up) & (down > 0), down, 0.0)

        # ── Wilder Smoothing (RMA) ──────────────────────────────────────────
        def _rma(arr, length):
            out = _np.zeros(len(arr))
            out[0] = _np.mean(arr[:length])
            alpha = 1.0 / length
            for i in range(1, len(arr)):
                out[i] = (1 - alpha) * out[i-1] + alpha * arr[i]
            return out

        atr_s  = _rma(tr,       adx_len)
        dmp_s  = _rma(dm_plus,  adx_len)
        dmm_s  = _rma(dm_minus, adx_len)

        di_plus  = _np.where(atr_s > 0, dmp_s / atr_s * 100, 0.0)
        di_minus = _np.where(atr_s > 0, dmm_s / atr_s * 100, 0.0)
        dx       = _np.where(
            (di_plus + di_minus) > 0,
            _np.abs(di_plus - di_minus) / (di_plus + di_minus) * 100,
            0.0
        )
        adx_arr  = _rma(dx, adx_len)

        # Aktuelle Werte (letzter Bar)
        adx_val    = round(float(adx_arr[-1]),  2)
        di_p_val   = round(float(di_plus[-1]),  2)
        di_m_val   = round(float(di_minus[-1]), 2)

        # ── Efficiency Ratio (Perry Kaufman) ───────────────────────────────
        if n >= er_len + 1:
            net_move  = _np.abs(cl[-1] - cl[-(er_len+1)])
            sum_moves = _np.sum(_np.abs(_np.diff(cl[-er_len:])))
            er = round(float(net_move / sum_moves), 4) if sum_moves > 0 else 0.0
        else:
            er = None

        # ── BB-Breite für Chop + Regime ────────────────────────────────────
        bb_len = 20
        if n >= bb_len:
            bb_mid  = _np.mean(cl[-bb_len:])
            bb_std  = _np.std(cl[-bb_len:])
            bb_w    = (4 * bb_std) / bb_mid if bb_mid > 0 else 0.0
            bb_w_ma = 0.0
            if n >= bb_len * 2:
                bb_w_ma = float(_np.mean([
                    (4 * _np.std(cl[i-bb_len:i])) / _np.mean(cl[i-bb_len:i])
                    for i in range(n - bb_len, n - bb_len + bb_len)
                    if _np.mean(cl[i-bb_len:i]) > 0
                ]))
        else:
            bb_w = bb_w_ma = 0.0

        # ATR-Ratio (Volatilitäts-Expansion)
        if n >= 50:
            atr_20 = float(_np.mean([
                max(hi[i]-lo[i], abs(hi[i]-cl[i-1]), abs(lo[i]-cl[i-1]))
                for i in range(-20, 0)
            ]))
            atr_50 = float(_np.mean([
                max(hi[i]-lo[i], abs(hi[i]-cl[i-1]), abs(lo[i]-cl[i-1]))
                for i in range(-50, 0)
            ]))
            vol_expanding = atr_20 / atr_50 > 1.5 if atr_50 > 0 else False
        else:
            vol_expanding = False

        # ── TVA f_chopIndex (portiert) ─────────────────────────────────────
        adx_chop  = max(0.0, 100.0 - min(adx_val, 50.0) * 2.0) * 0.30
        di_cancel = 100.0 - min(abs(di_p_val - di_m_val) * 2.5, 100.0)
        di_comp   = di_cancel * 0.25
        er_chop   = max(0.0, (1.0 - min(er or 0, 1.0)) * 100.0) * 0.25 if er is not None else 25.0
        bb_squeeze= max(0.0, (1.0 - bb_w / bb_w_ma) * 100.0) if bb_w_ma > 0.001 else 0.0
        bb_comp   = min(bb_squeeze, 100.0) * 0.20
        chop      = round(adx_chop + di_comp + er_chop + bb_comp, 1)
        chop_lbl  = ("Extreme" if chop >= 70 else "High" if chop >= 55
                     else "Moderate" if chop >= 40 else "Low" if chop >= 25 else "None")

        # ── TVA f_marketRegime (portiert, vereinfacht für Daily) ───────────
        adx_score = 3 if adx_val > 35 else 1 if adx_val >= 20 else 0
        er_score  = 2 if (er or 0) > 0.60 else 1 if (er or 0) >= 0.30 else 0
        bb_exp    = bb_w > bb_w_ma * 1.5 if bb_w_ma > 0.001 else False
        bb_squ    = bb_w < bb_w_ma * 0.7 if bb_w_ma > 0.001 else False
        composite = adx_score + er_score + (1 if vol_expanding else 0) + (1 if bb_exp else 0)
        trending_up = cl[-1] > cl[-6] if n >= 6 else True

        if composite >= 4:
            regime = "Strong Trend Up" if trending_up else "Strong Trend Down"
        elif composite == 3:
            regime = "Trend Up" if trending_up else "Trend Down"
        elif bb_squ:
            regime = "Choppy"
        elif vol_expanding and composite <= 1:
            regime = "Volatile"
        elif composite <= 1 and (er or 0) < 0.30:
            regime = "Range"
        else:
            regime = "Choppy"

        # Konfidenz: wie viele Signale zeigen in dieselbe Richtung
        conf = round(min(composite / 6.0 * 100.0, 100.0), 1)

        return {
            "adx":              adx_val,
            "diPlus":           di_p_val,
            "diMinus":          di_m_val,
            "efficiencyRatio":  er,
            "tvaRegime":        regime,
            "tvaRegimeConf":    conf,
            "chopIndex":        chop,
            "chopLabel":        chop_lbl,
        }
    except Exception as _e:
        log.debug(f"compute_tva_indicators Fehler: {_e}")
        return {
            "adx": None, "diPlus": None, "diMinus": None,
            "efficiencyRatio": None, "tvaRegime": None,
            "tvaRegimeConf": None, "chopIndex": None, "chopLabel": None,
        }


# ── TVA f_stdTrendScore (Sprint A, August 2026) ──────────────────────────────
# Portiert aus TVA MathLibrary. Einheitlich skalierter Trend-Score −100..+100.
# ADX als Konviktions-Multiplikator: schwacher ADX dämpft extremes Ergebnis.
def calc_std_trend_score(price, ema20, ema50, ema200, rsi, adx) -> float | None:
    """
    TVA f_stdTrendScore: Trend Score −100..+100.
    Formel: (emaPart*0.6 + rsiPart*0.4) * (0.5 + 0.5*adxWeight)
    ema20  = EMA20 (kurzfristiger Trend-Proxy)
    ema50  = EMA50
    ema200 = EMA200
    rsi    = RSI14
    adx    = ADX14 (aus compute_tva_indicators)
    """
    if any(v is None for v in (price, ema50, ema200, rsi, adx)):
        return None
    ema20_v = ema20 if ema20 is not None else ema50  # Fallback: EMA50 wenn EMA20 fehlt
    ema_dir = (
        (1 if price   > ema20_v else -1) +
        (1 if price   > ema50   else -1) +
        (1 if ema20_v > ema50   else -1) +
        (1 if price   > ema200  else -1)
    )
    ema_part   = ema_dir / 4.0 * 50.0
    rsi_part   = max(-50.0, min(50.0, float(rsi) - 50.0))
    adx_weight = min(float(adx), 50.0) / 50.0
    raw        = (ema_part * 0.6 + rsi_part * 0.4) * (0.5 + 0.5 * adx_weight)
    return round(max(-100.0, min(100.0, raw)), 1)


# ── TVA f_confluenceScore (Sprint A, August 2026) ────────────────────────────
# 5-Faktor Confluence Score 0–100. Misst Überlagerung von Trend-, Momentum-,
# Volumen-, Struktur- und AVWAP-Support-Signalen.
def calc_confluence_score(r: dict) -> int | None:
    """
    TVA f_confluenceScore: Confluence Score 0–100 (5 Faktoren à max. 20 Punkte).
    Faktoren:
      1. Trend-Struktur    (EMA-Stack + trendScore)
      2. Momentum          (RSI + MACD)
      3. Volumen           (volRatio + OBV-Trend)
      4. AVWAP-Support     (distToAvwapPct — neu aus Sprint v5.22.0)
      5. Order Block Zone  (obBullDistPct — neu aus Sprint v5.24.0)
    Returns int 0-100 oder None bei fehlenden Daten.
    """
    import math as _m
    price      = r.get("price", 0) or 0
    ema50      = r.get("ema50")
    ema200     = r.get("ema200")
    rsi        = r.get("rsi")
    macd_h     = r.get("macdHist")
    obv        = r.get("obvTrend")
    vol_ratio  = r.get("volRatio") or 1.0
    trend_score= r.get("trendScore")  # aus calc_std_trend_score (gerade berechnet)
    dist_avwap = r.get("distToAvwapPct")   # % Abstand AVWAP (positiv = über AVWAP)
    avwap_above= r.get("avwapAbove")
    ob_dist    = r.get("obBullDistPct")    # % Abstand nächster Bull-OB (negativ = OB unter Kurs)

    if not price or not ema50 or not ema200:
        return None

    score = 0

    # ── Faktor 1: Trend-Struktur (0–20 Punkte) ─────────────────────────────
    f1 = 0
    if price > ema50:                   f1 += 8
    if price > ema200:                  f1 += 7
    if ema50 > ema200:                  f1 += 5
    if trend_score is not None:
        if   trend_score >= 50:         f1 = min(20, f1 + 5)
        elif trend_score >= 20:         f1 = min(20, f1 + 2)
        elif trend_score <= -20:        f1 = max(0, f1 - 5)

    # ── Faktor 2: Momentum (0–20 Punkte) ───────────────────────────────────
    f2 = 0
    if rsi is not None:
        if   50 <= rsi <= 70:           f2 += 12   # Bullischer Sweet-Spot
        elif 40 <= rsi <  50:           f2 += 6    # Neutral-Bullisch
        elif rsi > 70:                  f2 += 6    # Überhitzt (weniger ideal)
    if macd_h is not None and macd_h > 0: f2 += 8

    # ── Faktor 3: Volumen (0–20 Punkte) ────────────────────────────────────
    f3 = 0
    if   vol_ratio >= 2.0:             f3 += 12
    elif vol_ratio >= 1.5:             f3 += 8
    elif vol_ratio >= 1.2:             f3 += 4
    if obv is not None and obv > 0:    f3 += 8

    # ── Faktor 4: AVWAP-Support (0–20 Punkte) ──────────────────────────────
    f4 = 0
    if dist_avwap is not None and avwap_above is not None:
        if avwap_above:
            # Über AVWAP: Nähe zur AVWAP = beste Kaufzone
            if   0 <= dist_avwap <= 2:   f4 += 20   # Direkt an AVWAP (optimale Zone)
            elif 0 <= dist_avwap <= 5:   f4 += 14
            elif 0 <= dist_avwap <= 10:  f4 += 8
            else:                         f4 += 3   # Weit über AVWAP
        # Unter AVWAP: kein Bonus (schwache Struktur)

    # ── Faktor 5: Order Block Zone (0–20 Punkte) ────────────────────────────
    f5 = 0
    if ob_dist is not None:
        # ob_dist ist % Abstand zum Bull-OB (negativ = OB unter Kurs = Unterstützung)
        if   -3  <= ob_dist <= 0:       f5 += 20   # Im OB oder direkt darüber
        elif -8  <= ob_dist < -3:       f5 += 12
        elif -15 <= ob_dist < -8:       f5 += 6
        elif ob_dist > 0:               f5 += 2    # Über dem OB (Momentum ohne Basis)

    score = f1 + f2 + f3 + f4 + f5
    return max(0, min(100, score))


def compute_orderblocks(hist, lookback=252, min_body_atr=0.3,
                        trend_ema_len=50, vol_ma_len=20, top_n=3):
    import numpy as _np
    _empty = {"obBull": [], "obBear": [], "obBullBest": None,
              "obBearBest": None, "obBullCount": 0, "obBearCount": 0}
    try:
        op  = hist["Open"].dropna()
        hi  = hist["High"].dropna()
        lo  = hist["Low"].dropna()
        cl  = hist["Close"].dropna()
        vol = hist["Volume"].dropna()
        n   = len(cl)
        if n < 30:
            return _empty
        start = max(0, n - lookback)
        op  = op.iloc[start:]; hi = hi.iloc[start:]
        lo  = lo.iloc[start:]; cl = cl.iloc[start:]
        vol = vol.iloc[start:]; n = len(cl)

        # ATR-14 vectorized
        tr1  = hi.values - lo.values
        tr2  = _np.abs(hi.values - _np.roll(cl.values, 1))
        tr3  = _np.abs(lo.values - _np.roll(cl.values, 1))
        tr   = _np.maximum(tr1, _np.maximum(tr2, tr3)); tr[0] = tr1[0]
        atr_arr = _np.convolve(tr, _np.ones(14)/14, mode='full')[:n]
        atr_arr[:13] = atr_arr[13]

        # EMA für Trend-Score
        ema = float(cl.iloc[0]); alpha = 2.0 / (trend_ema_len + 1)
        ema_arr = []
        for c in cl.values:
            ema = alpha * c + (1 - alpha) * ema; ema_arr.append(ema)
        ema_arr = _np.array(ema_arr)

        # Volumen-MA
        vol_ma = _np.convolve(vol.values, _np.ones(vol_ma_len)/vol_ma_len,
                              mode='full')[:n]
        vol_ma[:vol_ma_len-1] = vol_ma[vol_ma_len-1]

        price_now = float(cl.iloc[-1])
        dates     = cl.index
        bull_obs  = []
        bear_obs  = []

        for i in range(1, n):
            body_i  = abs(cl.iloc[i]   - op.iloc[i])
            atr_i   = atr_arr[i]
            if atr_i <= 0 or body_i < atr_i * min_body_atr:
                continue

            ob_h = float(hi.iloc[i-1])
            ob_l = float(lo.iloc[i-1])
            sz   = ob_h - ob_l
            vs   = float(vol.iloc[i-1]) / float(vol_ma[i-1]) if vol_ma[i-1] > 0 else 1.0
            age  = n - 1 - i

            # ── BULLISH OB: bärische Vorkerze vor bullischer Flip-Kerze ──────
            if cl.iloc[i-1] < op.iloc[i-1] and cl.iloc[i] > op.iloc[i]:
                ts = 1.0 if float(cl.iloc[i]) > ema_arr[i] else 0.0
                lows_s   = lo.iloc[i:].values
                fill_d   = ob_h - float(_np.min(lows_s)) if len(lows_s) else 0
                mit_pct  = round(min(max(fill_d / max(sz, 1e-8) * 100, 0), 100), 1)
                bvol     = float(vol.iloc[i]);   svol = float(vol.iloc[i-1])
                tvol     = bvol + svol
                q = sz*100 + vs*10 + ts*20 - (mit_pct/100)*50 - age*0.1
                d = round((price_now - ob_h) / ob_h * 100, 2) if ob_h > 0 else None
                bull_obs.append({
                    "high": round(ob_h, 4), "low": round(ob_l, 4),
                    "date": str(dates[i-1].date()),
                    "qualityScore": round(q, 2), "mitPct": mit_pct,
                    "volPct": round(vs * 50, 1),
                    "bullVolPct": round(bvol/tvol*100, 1) if tvol > 0 else 50.0,
                    "bearVolPct": round(svol/tvol*100, 1) if tvol > 0 else 50.0,
                    "distPct": d, "ageBars": age,
                    "mitigated": mit_pct >= 100,
                })

            # ── BEARISH OB: bullische Vorkerze vor bärischer Flip-Kerze ──────
            elif cl.iloc[i-1] > op.iloc[i-1] and cl.iloc[i] < op.iloc[i]:
                ts = 1.0 if float(cl.iloc[i]) < ema_arr[i] else 0.0
                highs_s  = hi.iloc[i:].values
                fill_d   = float(_np.max(highs_s)) - ob_l if len(highs_s) else 0
                mit_pct  = round(min(max(fill_d / max(sz, 1e-8) * 100, 0), 100), 1)
                bvol     = float(vol.iloc[i-1]); svol = float(vol.iloc[i])
                tvol     = bvol + svol
                q = sz*100 + vs*10 + ts*20 - (mit_pct/100)*50 - age*0.1
                d = round((ob_l - price_now) / price_now * 100, 2) if price_now > 0 else None
                bear_obs.append({
                    "high": round(ob_h, 4), "low": round(ob_l, 4),
                    "date": str(dates[i-1].date()),
                    "qualityScore": round(q, 2), "mitPct": mit_pct,
                    "volPct": round(vs * 50, 1),
                    "bullVolPct": round(bvol/tvol*100, 1) if tvol > 0 else 50.0,
                    "bearVolPct": round(svol/tvol*100, 1) if tvol > 0 else 50.0,
                    "distPct": d, "ageBars": age,
                    "mitigated": mit_pct >= 100,
                })

        bull_active = sorted([o for o in bull_obs if not o["mitigated"]],
                             key=lambda x: x["qualityScore"], reverse=True)
        bear_active = sorted([o for o in bear_obs if not o["mitigated"]],
                             key=lambda x: x["qualityScore"], reverse=True)
        top_bull = bull_active[:top_n]
        top_bear = bear_active[:top_n]

        # Nächster aktiver Bullish OB unter aktuellem Kurs
        ob_bull_best = None
        cands = [o for o in top_bull if o.get("distPct") is not None and o["distPct"] <= 0]
        ob_bull_best = min(cands, key=lambda x: abs(x["distPct"])) if cands else (top_bull[0] if top_bull else None)

        ob_bear_best = None
        cands = [o for o in top_bear if o.get("distPct") is not None and o["distPct"] >= 0]
        ob_bear_best = min(cands, key=lambda x: x["distPct"]) if cands else (top_bear[0] if top_bear else None)

        return {"obBull": top_bull, "obBear": top_bear,
                "obBullBest": ob_bull_best, "obBearBest": ob_bear_best,
                "obBullCount": len(bull_active), "obBearCount": len(bear_active)}
    except Exception as _e:
        log.debug(f"compute_orderblocks Fehler: {_e}")
        return _empty



# ── EARNINGS CALENDAR (August 2026) ───────────────────────────────────────────
# Robust via yfinance .info['earningsTimestamp'] — stabiler als .calendar
# (Yahoo Finance hat /v7/finance/calendar Endpoint mehrfach geändert)
def compute_earnings_calendar(sym: str) -> dict:
    """
    Holt Earnings-Datum via yfinance.Ticker.info (earningsTimestamp).
    Fallback: get_earnings_dates() für nächste 90 Tage.
    """
    _empty = {"earningsDate": None, "earningsDTE": None,
              "earningsEPS": None, "earningsRevEst": None,
              "earningsLookup": "NO_DATE"}  # v5.47.0: additiv; Quelle lieferte kein Datum
    try:
        from datetime import date as _date, datetime as _dt, timezone as _tz
        import yfinance as _yf

        ticker_obj = _yf.Ticker(sym)

        # Methode 1: earningsTimestamp aus .info (stabiler Endpoint)
        info = ticker_obj.info
        ts = info.get("earningsTimestamp") or info.get("earningsTimestampStart")
        earnings_dt = None

        if ts:
            earnings_dt = _dt.fromtimestamp(ts, tz=_tz.utc).date()

        # Methode 2: get_earnings_dates() als Fallback
        if earnings_dt is None:
            try:
                dates_df = ticker_obj.get_earnings_dates(limit=4)
                if dates_df is not None and not dates_df.empty:
                    today = _date.today()
                    for idx in dates_df.index:
                        d = idx.date() if hasattr(idx, 'date') else None
                        if d and d >= today:
                            earnings_dt = d
                            break
            except Exception:
                pass

        if earnings_dt is None:
            return _empty

        today = _date.today()
        dte   = (earnings_dt - today).days

        # EPS-Schätzung aus .info
        eps_est = info.get("epsForward") or info.get("epsCurrentYear")
        eps_est = round(float(eps_est), 2) if eps_est else None

        return {
            "earningsDate":   str(earnings_dt),
            "earningsDTE":    dte,
            "earningsEPS":    eps_est,
            "earningsRevEst": None,  # nicht zuverlässig via .info
            "earningsLookup": "OK",  # v5.47.0
        }
    except Exception as _e:
        log.debug(f"compute_earnings_calendar({sym}) Fehler: {_e}")
        return {"earningsDate": None, "earningsDTE": None,
                "earningsEPS": None, "earningsRevEst": None,
                "earningsLookup": "ERROR"}  # v5.47.0: Ausnahme, nicht "kein Datum"


def calc_ios_market_score(hist_data: dict, vix_term: dict = None) -> dict:
    """
    IOS Market Score v1.0 — Python-Port für UnderlyingIQ Aggregator.
    Bewertet das Marktumfeld für neue Long-Käufe (0-100).
    Quelle: IOS_Market_Score_v1_0 Pine Script (Club-Kolleg:in).

    Module: Trend(35) + Breadth(25) + Risk(20) + Momentum(10) + Rotation(10)
    Knock-out: SPY<SMA200 → cap65 | Risk≤6 → cap70 | Breadth≤8 → cap72
    Decision (17.08.2026, Axel-Entscheidung — Imperativ-Verbot fuer BaFin-
    Konformitaet, s. UEBERGABE-Protokoll: keine Handlungsaufforderungen wie
    "KAUFEN", ausschliesslich deskriptive Zustandsbeschreibungen gebunden an
    Strategie-Klassen, konsistent mit dem parallelen "mode"-Feld):
    OFFENSIV — Trendfolge & Breakouts begünstigt /
    SELEKTIV — Qualitäts-Setups begünstigt /
    NEUTRAL — nur Top-Setups vertretbar /
    DEFENSIV — neue Breakouts zurückhaltend /
    KAPITALSCHUTZ — Absicherung im Fokus
    """
    def get_closes(sym):
        df = hist_data.get(sym)
        if df is None or len(df) < 10: return []
        try:
            col = 'Close' if 'Close' in df.columns else df.columns[0]
            return [float(x) for x in df[col].dropna().tolist()]
        except Exception:
            return []

    def sma(closes, n):
        if len(closes) < n: return None
        return sum(closes[-n:]) / n

    def sma_n_ago(closes, n, ago=20):
        if len(closes) < n + ago: return None
        return sum(closes[-(n+ago):-ago]) / n

    def ratio_ma(a_closes, b_closes, ma_len=50):
        """Verhältnis zweier Serien — synchronisiert via min-Länge (Gemini Fix 2)."""
        # Gemini Fix: Längen synchronisieren verhindert Indexverschiebung bei Datalücken
        min_len = min(len(a_closes), len(b_closes))
        if min_len < ma_len + 5: return None, None  # +5 Sicherheitspuffer
        # Beide auf gleiche Länge kürzen (neueste Daten behalten)
        a = a_closes[-min_len:]
        b = b_closes[-min_len:]
        ratios = [a[i] / b[i] for i in range(min_len) if b[i] != 0]
        if len(ratios) < ma_len: return None, None
        current = ratios[-1]
        ma      = sum(ratios[-ma_len:]) / ma_len
        return current, ma

    def rsi(closes, period=14):
        if len(closes) < period + 1: return None
        gains = [max(closes[i]-closes[i-1], 0) for i in range(1, len(closes))]
        losses= [max(closes[i-1]-closes[i], 0) for i in range(1, len(closes))]
        ag = sum(gains[-period:]) / period
        al = sum(losses[-period:]) / period
        if al == 0: return 100.0
        return round(100 - 100 / (1 + ag/al), 1)

    def macd_bull(closes):
        if len(closes) < 35: return False
        def ema_last(s, p):
            k = 2/(p+1); v = s[0]
            for x in s[1:]: v = x*k + v*(1-k)
            return v
        fast = ema_last(closes[-34:], 12)
        slow = ema_last(closes[-34:], 26)
        return fast > slow

    # Daten laden
    spy = get_closes('SPY');  qqq = get_closes('QQQ')
    iwm = get_closes('IWM');  rsp = get_closes('RSP')
    smh = get_closes('SMH');  hyg = get_closes('HYG')
    tlt = get_closes('TLT')

    vix_val = (vix_term or {}).get('vix', 20)

    # SMAs
    spy50  = sma(spy, 50);  spy200  = sma(spy, 200)
    spy200_ago20 = sma_n_ago(spy, 200, 20)
    qqq200 = sma(qqq, 200); qqq200_ago20 = sma_n_ago(qqq, 200, 20)
    smh200 = sma(smh, 200)
    rsp50  = sma(rsp, 50);  rsp200  = sma(rsp, 200)
    iwm50  = sma(iwm, 50);  iwm200  = sma(iwm, 200)
    hyg50  = sma(hyg, 50)

    spy_last = spy[-1] if spy else None
    qqq_last = qqq[-1] if qqq else None
    smh_last = smh[-1] if smh else None
    rsp_last = rsp[-1] if rsp else None
    iwm_last = iwm[-1] if iwm else None

    # Ratios
    rspSpy, rspSpyMa = ratio_ma(rsp, spy, 50)
    iwmSpy, iwmSpyMa = ratio_ma(iwm, spy, 50)
    qqqSpy, qqqSpyMa = ratio_ma(qqq, spy, 50)
    smhSpy, smhSpyMa = ratio_ma(smh, spy, 50)
    hygTlt, hygTltMa = ratio_ma(hyg, tlt, 50)
    hygSpy, hygSpyMa = ratio_ma(hyg, spy, 50)

    # RSP/SPY Trend (10 Bars)
    min_rsp_spy = min(len(rsp), len(spy))
    rspSpy_10ago = (rsp[-11]/spy[-11]) if min_rsp_spy >= 11 else None

    # ── MODULE 1: MARKET TREND /35 ────────────────────────────────────────────
    trend1 = bool(spy_last and spy200 and spy_last > spy200)
    trend2 = bool(spy200 and spy200_ago20 and spy200 > spy200_ago20)
    trend3 = bool(spy_last and spy50 and spy_last > spy50)
    trend4 = bool(qqq_last and qqq200 and qqq_last > qqq200)
    trend5 = bool(qqq200 and qqq200_ago20 and qqq200 > qqq200_ago20)
    trend6 = bool(smh_last and smh200 and smh_last > smh200)
    trend7 = bool(rsp_last and rsp200 and rsp_last > rsp200)
    trend_score = sum([trend1,trend2,trend3,trend4,trend5,trend6,trend7]) * 5

    # ── MODULE 2: BREADTH PROXY /25 ───────────────────────────────────────────
    breadth1 = bool(rsp_last and rsp50  and rsp_last > rsp50)
    breadth2 = bool(rsp_last and rsp200 and rsp_last > rsp200)
    breadth3 = bool(rspSpy and rspSpyMa and rspSpy > rspSpyMa)
    breadth4 = bool(rspSpy and rspSpy_10ago and rspSpy > rspSpy_10ago)
    breadth5 = bool(iwmSpy and iwmSpyMa and iwmSpy > iwmSpyMa)
    breadth_score = sum([breadth1,breadth2,breadth3,breadth4,breadth5]) * 5

    # ── MODULE 3: RISK /20 ────────────────────────────────────────────────────
    vix_ma20 = None  # Proxy: wir nutzen vix_term Daten
    vix_calm   = 20.0
    vix_stress = 25.0
    risk1 = bool(vix_val and vix_val < vix_calm)
    risk2 = bool(vix_val and vix_val < vix_stress)  # vereinfacht (kein vixMa20)
    risk3 = bool(vix_val and vix_val < 22)           # VIX MA-Proxy
    risk4 = bool(hygTlt and hygTltMa and hygTlt > hygTltMa)
    risk5 = bool(hyg and hyg[-1] and hyg50 and hyg[-1] > hyg50)
    risk_score = ((5 if risk1 else 0) + (4 if risk2 else 0) +
                  (4 if risk3 else 0) + (4 if risk4 else 0) + (3 if risk5 else 0))

    # ── MODULE 4: MARKET MOMENTUM /10 ─────────────────────────────────────────
    spy_rsi = rsi(spy, 14)
    mom1 = bool(spy_rsi and 50 <= spy_rsi <= 75)
    mom2 = macd_bull(spy)
    mom3 = bool(spy_rsi and spy_rsi > 50)  # ADX-Proxy: Trend stark wenn RSI>50
    mom_score = (4 if mom1 else 0) + (3 if mom2 else 0) + (3 if mom3 else 0)

    # ── MODULE 5: ROTATION /10 ────────────────────────────────────────────────
    rot1 = bool(qqqSpy and qqqSpyMa and qqqSpy > qqqSpyMa)
    rot2 = bool(smhSpy and smhSpyMa and smhSpy > smhSpyMa)
    rot3 = bool(hygSpy and hygSpyMa and hygSpy > hygSpyMa)
    rotation_score = (4 if rot1 else 0) + (3 if rot2 else 0) + (3 if rot3 else 0)

    # ── KNOCK-OUT CAPS ────────────────────────────────────────────────────────
    raw = trend_score + breadth_score + risk_score + mom_score + rotation_score
    capped = raw
    if not trend1:      capped = min(capped, 65)   # SPY unter SMA200
    if risk_score <= 6: capped = min(capped, 70)   # Risikoumfeld kritisch
    if breadth_score <= 8: capped = min(capped, 72) # Marktbreite schwach
    overall = max(0, min(100, capped))

    # ── RATING & DECISION ─────────────────────────────────────────────────────
    def rating(s):
        if s >= 95: return "AAA"
        if s >= 90: return "AA+"
        if s >= 85: return "AA"
        if s >= 80: return "A"
        if s >= 75: return "BBB+"
        if s >= 70: return "BBB"
        if s >= 65: return "BB"
        if s >= 50: return "B"
        return "NO"

    if overall >= 85 and trend_score >= 28 and breadth_score >= 18 and risk_score >= 14:
        decision = "OFFENSIV — Trendfolge & Breakouts begünstigt"
    elif overall >= 75:
        decision = "SELEKTIV — Qualitäts-Setups begünstigt"
    elif overall >= 60:
        decision = "NEUTRAL — nur Top-Setups vertretbar"
    elif overall >= 45:
        decision = "DEFENSIV — neue Breakouts zurückhaltend"
    else:
        decision = "KAPITALSCHUTZ — Absicherung im Fokus"

    if overall >= 85 and risk_score >= 14:
        mode = "OFFENSIV"
    elif overall >= 75:
        mode = "SELEKTIV"
    elif overall >= 60:
        mode = "NEUTRAL"
    elif overall >= 45:
        mode = "DEFENSIV"
    else:
        mode = "KAPITAL SCHUETZEN"

    # Diagnose
    diag_trend    = "Markttrend stark" if trend_score >= 30 else "Trend intakt" if trend_score >= 22 else "Trend fragil" if trend_score >= 15 else "Trend schwach"
    diag_breadth  = "Breite Teilnahme" if breadth_score >= 20 else "Breadth okay" if breadth_score >= 15 else "Breadth schmal" if breadth_score >= 10 else "Interne Schwaeche"
    diag_risk     = "Risiko ruhig"     if risk_score >= 16 else "Risiko normal" if risk_score >= 11 else "Risiko erhoeht" if risk_score >= 7 else "Risiko kritisch"
    diag_rotation = "Risk-on Rotation" if rotation_score >= 8 else "Rotation neutral" if rotation_score >= 5 else "Defensive Rotation"

    log.info(f"  [IOS-Market] Score={overall} ({rating(overall)}) | {decision}")
    log.info(f"  [IOS-Market] Trend={trend_score}/35 Breadth={breadth_score}/25 Risk={risk_score}/20 Mom={mom_score}/10 Rot={rotation_score}/10")

    return {
        "iosMarketScore":    overall,
        "iosMarketRating":   rating(overall),
        "iosMarketDecision": decision,
        "iosMarketMode":     mode,
        "iosMarketTrend":    trend_score,
        "iosMarketBreadth":  breadth_score,
        "iosMarketRisk":     risk_score,
        "iosMarketMom":      mom_score,
        "iosMarketRotation": rotation_score,
        "iosMarketDiags": {
            "trend":    diag_trend,
            "breadth":  diag_breadth,
            "risk":     diag_risk,
            "rotation": diag_rotation,
        },
        "details": {
            "spy_above_sma200":  trend1,
            "spy_sma200_rising": trend2,
            "qqq_above_sma200":  trend4,
            "smh_above_sma200":  trend6,
            "rsp_above_sma200":  trend7,
            "breadth_rsp_spy":   breadth3,
            "risk_vix_calm":     risk1,
            "risk_hyg_tlt":      risk4,
            "rotation_qqq_spy":  rot1,
            "rotation_smh_spy":  rot2,
        }
    }

def calc_ios_score(r: dict) -> dict:
    """
    IOS Foundation v1.2 — Python-Port für UnderlyingIQ (Club-Integration).
    Neu in v1.2: Quality/Entry-Trennung, Leader-Wait-Pullback-Logik.

    overallScore = qualityPct×0.70 + entryPct×0.30
    → Leader im Pullback bekommt jetzt "LEADER WAIT PULLBACK" statt "NO BUY"
    → Entry-Score bleibt separat sichtbar

    Rating-Skala: AAA(95+) AA+(90) AA(85) A(80) BBB+(75) BBB(70) BB(65) B(50) NO
    Decision: BUY FIRST TRANCHE / LEADER WAIT PULLBACK / SELECTIVE ENTRY / WATCHLIST / NO BUY
    """
    price    = r.get("price", 0) or 0
    ema50    = r.get("ema50")
    ema200   = r.get("ema200")
    rsi      = r.get("rsi", 50) or 50
    macd_h   = r.get("macdHist")
    vol_r    = r.get("volRatio", 1) or 1
    atr      = r.get("atr")
    dist50   = r.get("dist50", 0) or 0
    dist200  = r.get("dist200", 0) or 0
    overheat = r.get("overheat", 0) or 0
    pct_high = r.get("pctFromHigh52", 0) or 0
    bbpos    = r.get("bbPos")
    regime   = (r.get("regime") or "").lower()
    score_c  = r.get("score", 50) or 50
    s_min    = r.get("sMinervini", 0) or 0

    # ── TREND SCORE /35 ───────────────────────────────────────────────────────
    trend_score = 0
    if ema200 and price > ema200:   trend_score += 5
    if dist200 > 0:                 trend_score += 5
    if ema50 and price > ema50:     trend_score += 5
    if dist50 > 0:                  trend_score += 5
    if ema50 and ema200 and ema50 > ema200: trend_score += 5
    if regime in ("bull", "side"):  trend_score += 5
    if bbpos is not None and bbpos > 0.5:   trend_score += 5

    # ── RS SCORE /20 ──────────────────────────────────────────────────────────
    rs_score = 0
    if s_min >= 50:   rs_score += 5
    if s_min >= 65:   rs_score += 5
    if score_c >= 60: rs_score += 5
    if dist200 > 5 and dist200 < 40: rs_score += 5

    # ── MOMENTUM SCORE /10 ────────────────────────────────────────────────────
    mom_score = 0
    if rsi >= 55 and rsi <= 75:         mom_score += 4
    if macd_h is not None and macd_h > 0: mom_score += 3
    if regime == "bull":                mom_score += 3

    # ── VOLUME SCORE /15 ──────────────────────────────────────────────────────
    vol_score = 0
    if vol_r >= 1.0: vol_score += 5
    if vol_r >= 1.2: vol_score += 5
    if vol_r >= 1.2 and macd_h and macd_h > 0: vol_score += 5

    # ── QUALITY (Trend + RS + Mom + Vol, max 80) ──────────────────────────────
    quality_raw = trend_score + rs_score + mom_score + vol_score  # max 80
    quality_pct = round(quality_raw / 80 * 100)

    # ── ENTRY SCORE /20 ───────────────────────────────────────────────────────
    atr_pct = (atr / price * 100) if atr and price > 0 else 0
    entry1 = -2 <= dist50 <= 8
    entry2 = -3 <= dist50 <= 15
    entry3 = atr_pct <= 7
    entry4 = pct_high >= -15 and dist50 <= 15

    entry_base = sum([entry1, entry2, entry3, entry4]) * 5

    # v1.2 FIX #3: rvol aus Penalty entfernt (Doppelzählung mit vol_score)
    # Nur noch 3 reine Geometrie-Penalties
    penalty = ((3 if rsi > 80 else 0) +
               (3 if dist50 > 8 + 5  else 0) +   # distEma21 Proxy
               (4 if dist50 > 15 + 5 else 0))     # distSma50 Proxy

    entry_score = max(0, min(20, entry_base - penalty))
    entry_pct   = round(entry_score / 20 * 100)

    # ── OVERALL = Quality×0.70 + Entry×0.30 (v1.2 Kernformel) ───────────────
    overall = max(0, min(100, round(quality_pct * 0.70 + entry_pct * 0.30)))

    def rating(s):
        if s >= 95: return "AAA"
        if s >= 90: return "AA+"
        if s >= 85: return "AA"
        if s >= 80: return "A"
        if s >= 75: return "BBB+"
        if s >= 70: return "BBB"
        if s >= 65: return "BB"
        if s >= 50: return "B"
        return "NO"

    # ── v1.2 DECISION LOGIC ───────────────────────────────────────────────────
    is_leader   = quality_pct >= 85
    is_tradable = quality_pct >= 70
    entry_good  = entry_pct   >= 75
    strong_ovx  = dist50 > 20 or rsi > 80  # strongOverextension Proxy

    if is_leader and entry_good:
        decision = "BUY FIRST TRANCHE"
    elif is_leader and not entry_good:
        decision = "LEADER WAIT PULLBACK"   # NEU in v1.2
    elif is_tradable and entry_good:
        decision = "SELECTIVE ENTRY"        # NEU in v1.2
    elif is_tradable:
        decision = "WATCHLIST"
    else:
        decision = "NO BUY"

    # ── DIAGNOSE ──────────────────────────────────────────────────────────────
    diag_trend  = ("Trend sehr stark" if trend_score >= 30 else
                   "Trend intakt"     if trend_score >= 20 else "Trend schwach")
    diag_rs     = "Leader vs Benchmark" if rs_score >= 15 else "RS nicht führend"
    diag_entry  = ("Einstieg attraktiv"  if entry_pct >= 75 else
                   "Entry nur selektiv"  if entry_pct >= 55 else "Pullback abwarten")
    diag_risk   = "Überdehnung" if strong_ovx else "Keine Überdehnung"
    summary     = ("Top-Aktie mit kaufbarem Setup"  if is_leader and entry_good     else
                   "Top-Aktie, kein idealer Einstieg" if is_leader                  else
                   "Watchlist, nur selektiv"         if is_tradable                 else
                   "Keine Kaufqualität")

    return {
        "iosScore":      overall,
        "iosRating":     rating(overall),
        "iosDecision":   decision,
        # v1.2 neu: Quality/Entry getrennt
        "iosQuality":    quality_pct,
        "iosQualityRating": rating(quality_pct),
        "iosEntry":      entry_pct,
        "iosEntryRating": rating(entry_pct),
        "iosIsLeader":   is_leader,
        "iosTrend":      trend_score,
        "iosRS":         rs_score,
        "iosMom":        mom_score,
        "iosVol":        vol_score,
        "iosPenalty":    penalty,
        "iosSummary":    summary,
        "iosDiagTrend":  diag_trend,
        "iosDiagRS":     diag_rs,
        "iosDiagEntry":  diag_entry,
        "iosDiagWarn":   diag_risk,
    }


def apply_macro_risk_overlay(options_candidates: list, dix_gex: dict, pcr_data: dict) -> list:
    """
    Macro Risk Overlay — Gemini-Blueprint.
    Skaliert Options-Scores dynamisch anhand von GEX (institutionelles Gamma)
    und PCR (Put/Call-Ratio). Wenn Gamma-Flip oder Panik erkannt → aggressive
    nackte Strategien (ATM-CSP) abwerten, risikobegrenzte Spreads aufwerten.
    """
    gex = (dix_gex or {}).get("gex", 0)   # in Mrd USD (kann negativ sein)
    pcr = (pcr_data or {}).get("pcr", 0.9)

    for r in options_candidates:
        # ── GEX negativ: Gamma-Flip-Zone → Gap-Risiko für nackte Puts ────────────
        if gex < 0:
            # ATM-CSPs abwerten (Slippage-Risiko bei unkontrollierten Gaps)
            if r.get("scoreCsp", 0) > 0:
                r["scoreCsp"] = max(0, int(r["scoreCsp"] * 0.55))
                r["_macroNote"] = "GEX negativ — CSP abgewertet (Gap-Risiko)"
            # Risikobegrenzte Spreads bevorzugen
            if r.get("scoreSpread", 0) > 0:
                r["scoreSpread"] = min(100, int(r["scoreSpread"] * 1.20))
            # Collar aufwerten: Absicherung bei Gamma-Flip besonders sinnvoll
            if r.get("scoreCollar", 0) > 0:
                r["scoreCollar"] = min(100, int(r["scoreCollar"] * 1.20))
                r["_macroNote"] = r.get("_macroNote", "") + " | Collar aufgewertet (GEX-Flip)"

        # ── PCR < 0.75: Extremes Bull-Sentiment → CCs gefährdet (Rallye-Kapper) ──
        if pcr < 0.75:
            if r.get("scoreCc", 0) > 0:
                r["scoreCc"] = max(0, int(r["scoreCc"] * 0.60))
                r["_macroNote"] = r.get("_macroNote", "") + " | PCR<0.75 — CC abgewertet"

        # ── PCR > 1.10: Panik-Modus → CSPs riskant, Spreads attraktiv ────────────
        if pcr > 1.10:
            if r.get("scoreCsp", 0) > 0:
                r["scoreCsp"] = max(0, int(r["scoreCsp"] * 0.70))
            if r.get("scoreSpread", 0) > 0:
                r["scoreSpread"] = min(100, int(r["scoreSpread"] * 1.15))
                r["_macroNote"] = r.get("_macroNote", "") + " | PCR>1.10 — Spread bevorzugt"

        # Gesamtscore nach Overlay neu berechnen
        r["optsScore"] = max(r.get("scoreCsp", 0), r.get("scoreCc", 0), r.get("scoreSpread", 0), r.get("scoreCollar", 0))

    return options_candidates


def apply_ios_market_overlay(options_candidates: list, ios_market: dict) -> list:
    """
    IOS Market Score Overlay auf Options-Kandidaten.
    Bei "KAPITALSCHUTZ — ..." → CSP/CC stark gedämpft (Kapitalschutz).
    Bei "OFFENSIV — ..."      → leichter Bonus für Confidence.
    (17.08.2026: decision-Strings auf imperativfreie Formulierungen
    umgestellt, s. calc_ios_market_score() — String-Vergleiche hier
    entsprechend mitgezogen.)
    """
    if not ios_market:
        return options_candidates
    ims = ios_market.get("iosMarketScore", 60)
    decision = ios_market.get("iosMarketDecision", "")

    for r in options_candidates:
        if decision == "KAPITALSCHUTZ — Absicherung im Fokus":
            # Kapitalschutz: alle Long-Options-Strategien stark dämpfen
            r["scoreCsp"] = max(0, int(r.get("scoreCsp", 0) * 0.30))
            r["scoreCc"]  = max(0, int(r.get("scoreCc",  0) * 0.30))
            # Collar bewusst NICHT gedämpft — Absicherung bei Kapitalschutz sinnvoll
            r["_macroNote"] = r.get("_macroNote","") + " | IOS: KAPITALSCHUTZ"
        elif decision == "DEFENSIV — neue Breakouts zurückhaltend":
            r["scoreCsp"] = max(0, int(r.get("scoreCsp", 0) * 0.55))
            r["_macroNote"] = r.get("_macroNote","") + " | IOS: DEFENSIV"
        elif decision == "NEUTRAL — nur Top-Setups vertretbar":
            r["scoreCsp"] = max(0, int(r.get("scoreCsp", 0) * 0.75))
        elif decision == "OFFENSIV — Trendfolge & Breakouts begünstigt":
            # Leichter Confidence-Bonus
            r["scoreCsp"] = min(100, int(r.get("scoreCsp", 0) * 1.10))
            r["scoreCc"]  = min(100, int(r.get("scoreCc",  0) * 1.10))
        # optsScore neu
        r["optsScore"] = max(r.get("scoreCsp",0), r.get("scoreCc",0), r.get("scoreSpread",0), r.get("scoreCollar",0))
    return options_candidates


def enrich_with_fundamentals(sym: str, price: float, sector: str = None) -> dict:
    """
    Fundamentaldaten — bewusst auf 3 Kernfelder reduziert (01.07.2026).
    Jedes Feld hat direkten kausalen Einfluss auf Handelsentscheidungen:

    - analystUpside: Sentiment-Filter — tradest du mit oder gegen den Konsens?
    - fcfYield:      CSP/Wheel-Schutz — kein Put auf Cash-Burner schreiben.
    - debtToEquity:  Short-Gate — hohes D/E stützt Breakdown, ABER:
                     Versorger/REITs ausgenommen (strukturell hohes D/E = normal).

    Alle anderen Felder (P/E, PEG, ROE, EV/EBITDA etc.) haben keinen
    ausreichenden kausalen Einfluss auf 2-30-Tage-Setups und wurden
    bewusst entfernt (80/20-Entscheidung, Gemini + Claude Review 01.07.2026).
    Bei Bedarf: on-demand im DeepDive-Button laden, nicht im Nachtlauf.

    ERGÄNZT (09.09.2026, Axel-Anfrage — Owner-Earnings-Konzept, Buffett
    Berkshire-Aktionärsbrief 1986): zusätzlicher Fetch von .cashflow und
    .financials (schwerer als .info, gegen Stichprobe verifiziert — MSFT,
    HRB, UAN, SAP.DE liefern alle sauber Capital Expenditure, Depreciation
    And Amortization, Net Income; ca. 0.53s/Ticker fuer beide zusammen,
    ca. 6.5min fuer das volle ~735-Ticker-Universum unparallelisiert).
    Erhaltungs-Capex ist kein Bilanzposten, sondern eine Schaetzung — hier
    ueber min(D&A, Total-Capex) angenaehert: liegt der tatsaechliche Capex
    UNTER den Abschreibungen, gilt er komplett als Erhaltungsinvestition;
    liegt er DARUEBER, wird der Abzug auf die Abschreibungshoehe gedeckelt
    (der Ueberschuss gilt als Wachstumsinvestition, wird NICHT von Owner
    Earnings abgezogen). Das ist eine gaengige, aber explizit ANGENAEHERTE
    Vereinfachung, keine exakte Erhaltungs-/Wachstums-Trennung.
    """
    _STRUCTURAL_HIGH_DEBT_SECTORS = {"utilities", "real estate", "reits"}
    try:
        info     = yf.Ticker(sym).info
        target   = info.get("targetMeanPrice")
        upside   = round((target - price) / price * 100, 1) if target and price else None
        fcf      = info.get("freeCashflow")
        mcap     = info.get("marketCap")
        fcf_yield= round(fcf / mcap * 100, 2) if fcf and mcap and mcap > 0 else None
        # D/E nur für Nicht-Versorger/REIT aussagekräftig
        det_sector = (sector or info.get("sector") or "").lower()
        is_structural_debt = any(s in det_sector for s in _STRUCTURAL_HIGH_DEBT_SECTORS)
        de_raw   = info.get("debtToEquity")
        d_eq     = round(de_raw, 1) if de_raw and not is_structural_debt else None
        # Dividend-Felder (28.07.2026, Backlog #13b)
        div_raw  = info.get("dividendYield")        # yfinance: meist 0.032 = 3.2%, selten 3.2 direkt
        # Normalisierung: Werte > 0.25 sind bereits in % (z.B. 3.2 statt 0.032)
        if div_raw and div_raw > 0.25:
            div_yield = round(div_raw, 2)            # schon in %, z.B. 3.2
        elif div_raw:
            div_yield = round(div_raw * 100, 2)      # Dezimal → %, z.B. 0.032 → 3.2
        else:
            div_yield = None
        # Sanity-Gate: >25% ist praktisch nie real — Datenfehler abfangen
        if div_yield and div_yield > 25:
            div_yield = None
            log.debug(f"  divYield {sym}: Wert >25% verworfen (Datenfehler yfinance)")
        pr_raw   = info.get("payoutRatio")           # yfinance: meist 0.45 = 45%, selten 45 direkt
        if pr_raw and pr_raw > 1.5:
            payout = round(pr_raw, 1)                # schon in %, z.B. 45.0
        elif pr_raw:
            payout = round(pr_raw * 100, 1)          # Dezimal → %
        else:
            payout = None
        if payout and payout > 200:
            payout = None                             # >200% Payout = Datenfehler
        # Value-Felder (28.07.2026, Backlog #13b)
        pe_fwd   = info.get("forwardPE")
        pe_fwd   = round(pe_fwd, 1) if pe_fwd and pe_fwd > 0 else None
        pb_raw   = info.get("priceToBook")
        pb       = round(pb_raw, 2) if pb_raw and pb_raw > 0 else None
        roe_raw  = info.get("returnOnEquity")        # z.B. 0.18 = 18%
        roe      = round(roe_raw * 100, 1) if roe_raw else None

        # Owner-Earnings-Yield (ERGÄNZT 09.09.2026) — separater try-Block,
        # damit ein Fehlschlag hier NICHT die restlichen (bereits
        # etablierten) Fundamentalfelder gefährdet.
        oe_yield = None
        try:
            t_full = yf.Ticker(sym)
            cf  = t_full.cashflow
            fin = t_full.financials
            if cf is not None and not cf.empty and fin is not None and not fin.empty and mcap and mcap > 0:
                capex_raw = cf.loc["Capital Expenditure"].iloc[0] if "Capital Expenditure" in cf.index else None
                da_raw    = cf.loc["Depreciation And Amortization"].iloc[0] if "Depreciation And Amortization" in cf.index else None
                ni_raw    = fin.loc["Net Income"].iloc[0] if "Net Income" in fin.index else None
                if capex_raw is not None and da_raw is not None and ni_raw is not None:
                    total_capex = abs(capex_raw)   # yfinance weist Capex negativ aus
                    maint_capex = min(da_raw, total_capex)  # Naeherung, s. Docstring
                    owner_earnings = ni_raw + da_raw - maint_capex
                    oe_yield = round(owner_earnings / mcap * 100, 2)
        except Exception as e:
            log.debug(f"  Owner-Earnings-Fetch {sym}: {e}")
            oe_yield = None

        return {
            "analystUpside":     upside,
            "fcfYield":          fcf_yield,
            "debtToEquity":      d_eq,
            "divYield":          div_yield,   # % (z.B. 3.2)
            "payoutRatio":       payout,      # % (z.B. 45.0)
            "peForward":         pe_fwd,      # z.B. 18.5
            "pb":                pb,          # Price/Book z.B. 2.1
            "roe":               roe,         # % (z.B. 18.0)
            "ownerEarningsYield": oe_yield,   # % (ERGÄNZT 09.09.2026, kann None sein)
        }
    except Exception as e:
        log.warning(f"  Fundamental-Fetch {sym}: {e}")
        return {}


# ── FAIR-VALUE-ENGINE V2 — MECHANIK, KEINE KALIBRIERUNG (18.09.2026) ──────
# Spec: docs/FAIR-VALUE-ENGINE-V2-SPEC-2026-09-17.md, UIQ-Suite (eingefroren,
# 17.09.2026). Diese Spec verbietet Produktionscode/Parameter-Kalibrierung,
# solange r30/r90-Historie und ownerEarningsYield-Historie (Feld existiert
# erst seit 09.09.2026) zu duenn sind — beides Stand 18.09.2026 weiterhin
# der Fall. Reviewer-Praezisierung (18.09.2026, von Axel geteilt), die
# diesen Block trotzdem erlaubt: die Sperre gilt fuer die EMPIRISCHE
# KALIBRIERUNG (welche Multiples/Gewichte/Schwellen tatsaechlich stimmen),
# NICHT fuer die MECHANIK (Berechnungslogik/Datenmodell) selbst, solange
# keine empirisch behaupteten Parameter festgezurrt werden. Axel-Entscheidung
# (18.09.2026): "Go fuer die technische Implementierung ... No-Go fuer
# Kalibrierung, Optimierung und produktive Verwendung des Fair-Value-Signals."
#
# ISOLATIONS-GARANTIE (wichtigster Punkt, s. Reviewer-Punkt "eigene, saubere
# Trennung"): das Ergebnis landet NICHT in results[]/scored[]/den
# Leaderboards (anders als alle anderen Fundamentalfelder oben) — dadurch
# gilt die SIEBEN-STELLEN-CHECKLISTE am Dateikopf HIER NICHT, und es ist
# strukturell ausgeschlossen, dass ein Score, ein Leaderboard, ein KI-Prompt
# (ko-prompts.js) oder der Public Digest (generate_public_recommendations.js)
# versehentlich mitliest — keiner dieser Konsumenten kennt den Schluessel
# "fairValueV2", er muesste explizit neu angebunden werden. Stattdessen ein
# EIGENER, separater Top-Level-Key in master_market_data.json
# (master["fairValueV2"], s. Aufrufstelle nach dem Fundamental-Enrichment-
# Block weiter unten in main()) — exakt die im Reviewer-Vorschlag geforderte
# Trennung von "Mechanik bauen" und "produktiv verwenden".
#
# calibration_status ist ein PFLICHTFELD auf jedem einzelnen Ergebnis (nicht
# nur einmal global dokumentiert) — damit bleibt die Provisorik auch dann
# sichtbar, wenn jemand (Mensch oder KI) in drei Monaten nur einen einzelnen
# Datensatz isoliert betrachtet, ohne diesen Kommentarblock zu lesen.
FAIR_VALUE_V2_CALIBRATION_STATUS = "PROVISIONAL_NOT_CALIBRATED"
FAIR_VALUE_V2_MODEL_NAME    = "yield_reframing_v2"
FAIR_VALUE_V2_MODEL_VERSION = "2.0"

# UMBENANNT (18.09.2026, Reviewer-Feedback): "Benchmark" suggeriert bereits
# sprachlich, diese Werte seien empirisch validiert — sind sie ausdruecklich
# NICHT. Jetzt "PROVISIONAL_REFERENCE_YIELDS" genannt (grobe, oeffentlich
# gaengige Value-Investing-Faustregeln, damit die Mechanik ueberhaupt einen
# Bezugspunkt hat, KEINE UIQ-eigene empirische Kalibrierung):
#   - oe/fcf: 5.0% entspricht einem impliziten Multiple von 20x auf Owner
#     Earnings bzw. Free Cashflow — haeufig zitierte "fair bewertet"-
#     Schwelle in Value-Screening-Literatur, keine UIQ-Herleitung.
#   - pe: 1/18 ≈ 5,56% entspricht einem Forward-KGV von ca. 18 (grober,
#     langjaehriger Marktdurchschnitt), ebenfalls keine UIQ-Herleitung.
# ABSICHTLICH extern/zentral als Konstanten gehalten (Reviewer-Vorschlag:
# "alle spaeter kalibrierbaren Parameter extern konfigurierbar"), damit die
# spaetere Kalibrierungsphase (Spec Phase D) NUR diese Werte ersetzen muss,
# nicht die Berechnungslogik selbst.
FAIR_VALUE_V2_PROVISIONAL_REFERENCE_YIELDS_PCT = {
    "oe":  5.0,
    "fcf": 5.0,
    "pe":  round(100.0 / 18.0, 2),
}

# Dispersion-Schwellen fuer fair_value_agreement (ebenfalls PROVISORISCH,
# reine deskriptive Bucketing-Grenzen, keine empirische Kalibrierung — s.
# Reviewer-Beispiel: OE=$180/FCF=$190/PE=$410 -> Dispersion=121% -> klar
# "nicht einig", auch bei data_completeness=A).
FAIR_VALUE_V2_AGREEMENT_THRESHOLDS_PCT = {"high_max": 15.0, "medium_max": 40.0}


def compute_fair_value_v2(sym: str, price: float, fund_data: dict) -> dict:
    """
    Fair-Value-Engine V2 — MECHANIK (18.09.2026). Reine Berechnungslogik,
    KEINE empirisch behaupteten Parameter (s. Modul-Kommentar oben).

    Reframing aus der Spec: alle drei Anker werden als Renditegroessen
    behandelt (Owner-Earnings-Yield, FCF-Yield, Forward-Earnings-Yield =
    100/peForward), nicht als drei getrennte Bewertungsformeln — mathema-
    tisch aequivalent, s. Spec-Abschnitt "Reframing". Je Anker:
        fair_value_anchor = price * (yield_actual / referenz_yield)
    Diese Form ist fuer alle drei Anker identisch (kein Anker bekommt eine
    strukturell andere Formel), nur die drei Eingaben (yield_actual,
    referenz_yield aus FAIR_VALUE_V2_PROVISIONAL_REFERENCE_YIELDS_PCT)
    unterscheiden sich. "Referenz", NICHT "Benchmark" — s. Konstanten-
    Kommentar oben, bewusste Terminologie-Korrektur (18.09.2026, Reviewer).

    fair_value_model/-_model_version (18.09.2026, Reviewer-Ergaenzung):
    macht spaeter, wenn Referenzwerte/Methodik sich aendern, nachvollzieh-
    bar, mit welcher Engine-Version ein historischer Fair Value erzeugt
    wurde — wichtig fuer Track-Record-Vergleichbarkeit ueber Zeit.

    fair_value/-_low/-_high: NICHT gewichtet, NICHT optimiert (Spec-
    Grundsatz "kein Optimieren auf ρ") — schlicht Median/Min/Max der
    verfuegbaren Anker-Werte. Bei nur einem verfuegbaren Anker ist
    fair_value_dispersion_pct/fair_value_agreement bewusst None/"N/A"
    (Dispersion braucht mindestens zwei Werte).

    Rueckgabe ist bewusst REIN DESKRIPTIV — kein Ranking-Score, kein Gate,
    keine BUY/HOLD/SELL-Ableitung (Spec-Verbot). `fair_value_upside_pct`
    ist Metadatum, kein Handelssignal.
    """
    anchors = {}  # anchor_name -> (yield_actual_pct, fair_value)

    oe_yield = fund_data.get("ownerEarningsYield")
    if oe_yield is not None and price:
        anchors["oe"] = (oe_yield, price * (oe_yield / FAIR_VALUE_V2_PROVISIONAL_REFERENCE_YIELDS_PCT["oe"]))

    fcf_yield = fund_data.get("fcfYield")
    if fcf_yield is not None and price:
        anchors["fcf"] = (fcf_yield, price * (fcf_yield / FAIR_VALUE_V2_PROVISIONAL_REFERENCE_YIELDS_PCT["fcf"]))

    pe_fwd = fund_data.get("peForward")
    if pe_fwd is not None and pe_fwd > 0 and price:
        pe_yield = round(100.0 / pe_fwd, 3)
        anchors["pe"] = (pe_yield, price * (pe_yield / FAIR_VALUE_V2_PROVISIONAL_REFERENCE_YIELDS_PCT["pe"]))

    n = len(anchors)
    completeness = {0: "N/A", 1: "C", 2: "B", 3: "A"}[n]

    if n == 0:
        return {
            "sym": sym,
            "fair_value": None, "fair_value_low": None, "fair_value_high": None,
            "fair_value_upside_pct": None,
            "fair_value_dispersion_pct": None,
            "fair_value_data_completeness": completeness,
            "fair_value_agreement": "N/A",
            "valuation_method": [],
            "valuation_inputs": {},
            "fair_value_model": FAIR_VALUE_V2_MODEL_NAME,
            "fair_value_model_version": FAIR_VALUE_V2_MODEL_VERSION,
            "calibration_status": FAIR_VALUE_V2_CALIBRATION_STATUS,
            "valuation_timestamp": datetime.now(timezone.utc).isoformat(),
        }

    values = sorted(v for (_y, v) in anchors.values())
    fv_low, fv_high = values[0], values[-1]
    # Median statt gewichtetem Mittel — s. Docstring, kein implizites Gewicht.
    if n % 2 == 1:
        fv = values[n // 2]
    else:
        fv = (values[n // 2 - 1] + values[n // 2]) / 2.0

    if n >= 2 and fv != 0:
        dispersion_pct = round((fv_high - fv_low) / abs(fv) * 100.0, 1)
        thr = FAIR_VALUE_V2_AGREEMENT_THRESHOLDS_PCT
        if dispersion_pct <= thr["high_max"]:
            agreement = "HIGH"
        elif dispersion_pct <= thr["medium_max"]:
            agreement = "MEDIUM"
        else:
            agreement = "LOW"
    else:
        dispersion_pct = None
        agreement = "N/A"

    upside_pct = round((fv / price - 1) * 100.0, 1) if price else None

    return {
        "sym": sym,
        "fair_value": round(fv, 2),
        "fair_value_low": round(fv_low, 2),
        "fair_value_high": round(fv_high, 2),
        "fair_value_upside_pct": upside_pct,
        "fair_value_dispersion_pct": dispersion_pct,
        "fair_value_data_completeness": completeness,
        "fair_value_agreement": agreement,
        "valuation_method": sorted(anchors.keys()),
        "valuation_inputs": {
            k: {"yield_pct": y, "fair_value_anchor": round(v, 2)}
            for k, (y, v) in anchors.items()
        },
        "fair_value_model": FAIR_VALUE_V2_MODEL_NAME,
        "fair_value_model_version": FAIR_VALUE_V2_MODEL_VERSION,
        "calibration_status": FAIR_VALUE_V2_CALIBRATION_STATUS,
        "valuation_timestamp": datetime.now(timezone.utc).isoformat(),
    }


def compute_fair_value_v2_for_universe(fund_cache: dict, results: list) -> dict:
    """
    Treiber ueber alle Kandidaten, fuer die Fundamentaldaten vorliegen
    (dieselbe Menge wie das bestehende Fundamental-Enrichment, s.
    Aufrufstelle in main()). Preis kommt aus results[] (einzige
    Kursquelle, konsistent mit dem Rest des Aggregators).
    """
    price_by_sym = {r["sym"]: r.get("price") for r in results if r.get("sym")}
    out = {}
    for sym, fund_data in fund_cache.items():
        price = price_by_sym.get(sym)
        if not price:
            continue
        out[sym] = compute_fair_value_v2(sym, price, fund_data)
    return out


# ── REGIME-FIT-FAKTOR (UIQ Spec v1.2, §1.1, 14.09.2026, Claude+Axel) ───────
# Multiplikativer statt exklusiver Regime-Einfluss auf die Master-Shortlist:
# MasterScore = BaseScore * RegimeFit, statt einer harten Ausschlussregel
# ("BULL_FRAGILE -> High Beta raus"). Grund: ein hoher Beta-Wert kann bei
# aussergewoehnlich starkem Earnings-Momentum/relativer Staerke trotzdem
# gerechtfertigt sein -- eine feste Ausschlussregel wuerde solche Faelle
# fälschlich aussortieren.
#
# WICHTIG: Alle Werte hier sind bewusst NEUTRAL (1.0) belassen. Diese
# Tabelle ist die STRUKTUR fuer eine spaetere Kalibrierung, keine fertige
# Kalibrierung selbst -- welche Strategie in welchem Regime tatsaechlich
# ueber-/unterperformt, ist eine Backtest-Frage (ahsub/regime-test,
# Walk-Forward/DSR/Persistenz-Baseline-Methodik dort), keine Annahme, die
# ohne empirische Grundlage in einer einzelnen Coding-Session gesetzt
# werden sollte. Bis zur Kalibrierung aendert diese Aenderung also NICHTS
# am tatsaechlichen Verhalten (Multiplikation mit 1.0) -- nur die
# bisher fehlende Unterscheidung BULL_QUIET/BULL_FRAGILE (vorher per
# Substring-Match "is_bull" identisch behandelt, s. Fund 13./14.09.2026)
# wird strukturell moeglich.
REGIME_FIT = {
    ("BULL_QUIET",   "long_minervini"): 1.0,
    ("BULL_FRAGILE", "long_minervini"): 1.0,  # TODO: kalibrieren, s. ahsub/regime-test
    ("BULL_QUIET",   "long_swing"):     1.0,
    ("BULL_FRAGILE", "long_swing"):     1.0,  # TODO: kalibrieren
    ("BULL_QUIET",   "short_fading"):   1.0,
    ("BULL_FRAGILE", "short_fading"):   1.0,  # TODO: kalibrieren
    # NEU (14.09.2026, UIQ Spec v1.2 §2.1): Underlying Assignment Quality
    ("BULL_QUIET",   "csp_underlying"): 1.0,
    ("BULL_FRAGILE", "csp_underlying"): 1.0,  # TODO: kalibrieren
}


def regime_fit(regime: str, strategy: str) -> float:
    """Liefert den RegimeFit-Multiplikator fuer (Regime, Strategie), s.
    REGIME_FIT-Kommentar oben. Faellt auf 1.0 (neutral, keine Wirkung)
    zurueck, wenn keine spezifische Kalibrierung vorliegt -- z.B. bei
    Regimes ausserhalb BULL_QUIET/BULL_FRAGILE (NEUTRAL, STRESS_UNSTABLE,
    POST_PANIC_REVERSION etc.), die diese Tabelle bewusst nicht abdeckt."""
    return REGIME_FIT.get((regime, strategy), 1.0)


def build_leaderboards(results: list, market_regime: str = "NEUTRAL") -> dict:
    """
    Berechnet alle 5 Strategie-Scores und erstellt sortierte Leaderboards.
    Gibt auch Master-Shortlist (Top 15 regime-adaptiv) zurueck.
    """
    log.info("  Berechne Multi-Strategie Leaderboards...")
    scored = []

    for r in results:
        if r.get("error") or not r.get("price"):
            continue

        sym = r["sym"]
        s_minervini = score_long_minervini(r)
        s_swing     = score_long_swing(r)
        s_mr_long   = score_long_mean_reversion(r)
        s_breakout  = score_long_breakout(r)   # NEU (21.07.2026)
        s_breakdown = score_short_breakdown(r)
        s_fading    = score_short_fading(r)
        s_csp       = score_options_csp(r)
        # NEU (16.09.2026, Backlog #64, Ontologie-Review-Entscheidung): eigener
        # ATM/NA-Score statt Wiederverwendung von s_csp — s. Docstring bei
        # score_options_atmna(). Titelauswahl-Basis bleibt identisch (Weg 1,
        # 09.09.2026), nur die Ranking-Logik unterscheidet sich jetzt.
        s_atmna     = score_options_atmna(r)
        # NEU (14.09.2026, UIQ Spec v1.2 §2.1): Underlying Assignment Quality —
        # separat vom Premium-Score, s. Docstring bei score_underlying_
        # assignment_quality(). market_regime ist hier bereits als Parameter
        # von build_leaderboards() verfuegbar.
        s_uaq       = score_underlying_assignment_quality(r, market_regime)
        s_cc        = score_options_covered_call(r)
        s_vcp       = score_vcp(r)
        s_dividend  = score_long_dividend(r)   # Backlog #13b, 28.07.2026
        s_value     = score_long_value(r)      # Backlog #13b, 28.07.2026
        # KO-Long: Momentum-Setup (Minervini-Basis) + KO-handelbare Preisspanne
        s_ko_long   = s_minervini if (r.get("price") or 0) <= 500 else int(s_minervini * 0.7)

        # IOS Foundation v1.2 — NEU (30.06.2026, Batch-2-Punkt aus Übergabeprotokoll):
        # vorher liefen IOS-Score und Minervini-Score komplett unabhängig
        # nebeneinander her, obwohl iosIsLeader (Quality >= 85%) inhaltlich ein
        # starkes Bestätigungssignal für SEPA-Stage-2-Setups ist. Boost nur wenn
        # Gate 1 (Stage-2-Uptrend) in score_long_minervini() bereits bestanden
        # wurde (s_minervini > 0) — Leader-Status soll kein totes Setup retten.
        ios_data = calc_ios_score(r)
        if ios_data.get("iosIsLeader") and s_minervini > 0:
            s_minervini = min(100, s_minervini + 10)

        # Squeeze-Risiko bereits in process_ticker() mit hist_df berechnet (Gemini v2)
        squeeze_risk = r.get("squeezeRisk") or 0
        # KO-Short-Hebelempfehlung (dynamisch aus ATR/Preis)
        ko_short_lev = calc_ko_short_leverage(r) if s_fading >= 35 else None

        # Best Long / Short Score
        best_long  = max(s_minervini, s_swing, s_mr_long)
        best_short = max(s_breakdown, s_fading)

        # Short-Richtung
        short_dir = None
        if best_short >= 30:
            short_dir = "BREAKDOWN" if s_breakdown >= s_fading else "FADING"

        # Kompaktes Scoring-Objekt (inkl. Chart-Felder fuer Alpha Desk Parität)
        scored.append({
            "sym":           sym,
            "price":         r.get("price"),
            "score":         r.get("score"),        # Composite (bestehend)
            "grade":         r.get("grade"),
            "rsi":           r.get("rsi"),
            "atr":           r.get("atr"),
            "regime":        r.get("regime"),
            "overheat":      r.get("overheat"),
            "pBull2Bear":    r.get("pBull2Bear"),
            # Chart-Metriken fuer Alpha Desk / Scanner-Parität
            "ema50":         r.get("ema50"),
            "ema200":        r.get("ema200"),
            "macdHist":      r.get("macdHist"),
            "obvTrend":      r.get("obvTrend"),
            "bbPos":         r.get("bbPos"),
            "volRatio":      r.get("volRatio"),
            "avgVol20":      r.get("avgVol20"),   # NEU (21.07.2026): Absolutvolumen
            "hvp":           r.get("hvp"),
            "hv10":          r.get("hv10"),
            "pctFromHigh52": r.get("pctFromHigh52"),
            "dist200":       r.get("dist200"),
            "dist50":        r.get("dist50"),
            "high52":        r.get("high52"),
            "low52":         r.get("low52"),
            "bullSignals":   r.get("bullSignals"),
            # Strategie-Scores
            "sMinervini":    s_minervini,
            "sSwing":        s_swing,
            "sMrLong":       s_mr_long,
            "sBreakout":     s_breakout,   # NEU (21.07.2026)
            "sBreakdown":    s_breakdown,
            "sFading":       s_fading,
            "sCsp":          s_csp,
            "sAtmna":        s_atmna,   # NEU (16.09.2026, Backlog #64)
            "sCc":           s_cc,
            "sVcp":          s_vcp,
            # GEFUNDEN (07.09.2026, Axel-Fund — VCP zeigte trotz ALLER bisherigen
            # Fixes an masterShortlist/ko-kv-state.js/index.html weiterhin "0x,
            # kein vollst. VCP"): vcpDetected selbst fehlte HIER, in scored.append()
            # — der eigentlichen Quelle fuer shortlist_dict/master_shortlist. Nur
            # vcpContractions/vcpLastPct waren (aus unbekanntem Grund, vermutlich
            # ein frueherer Teil-Fix) bereits vorhanden, vcpDetected selbst nie.
            # process_ticker()s eigenes Rueckgabe-Dict (r, spaeter results[]) hatte
            # vcpDetected schon immer korrekt (bestaetigt per GHA-Log-Diagnose) —
            # deshalb funktionierte Alpha Desk (liest direkt aus results[] via
            # top20()) die ganze Zeit ueber korrekt, nur der scored/masterShortlist/
            # Scanner-Tab-Pfad nicht. Jetzt ergaenzt, inkl. der zwei bisher auch
            # fehlenden Rest-Felder (vcpAvgPrevPct, vcpVolContraction, vcpBreakoutVol).
            "vcpDetected":     r.get("vcpDetected"),
            "vcpContractions": r.get("vcpContractions"),
            "vcpLastPct":      r.get("vcpLastPct"),
            "vcpAvgPrevPct":   r.get("vcpAvgPrevPct"),
            "vcpVolContraction": r.get("vcpVolContraction"),
            "vcpBreakoutVol":    r.get("vcpBreakoutVol"),
            "sKoLong":       s_ko_long,
            "sDividend":     s_dividend,   # Backlog #13b, 28.07.2026
            "sValue":        s_value,      # Backlog #13b, 28.07.2026
            # Fundamental-Felder (aus enrich_with_fundamentals, nur Shortlist-Kandidaten)
            "divYield":      r.get("divYield"),
            "payoutRatio":   r.get("payoutRatio"),
            "peForward":     r.get("peForward"),
            "pb":            r.get("pb"),
            "roe":           r.get("roe"),
            "bestLong":      best_long,
            "bestShort":     best_short,
            "shortDir":      short_dir,
            # Short-spezifische Felder (Gemini 01.07.2026)
            "squeezeRisk":   squeeze_risk,      # 0-100, >=70 = Fading-Gate geschlossen
            "koShortLev":    ko_short_lev,      # Empfohlener Hebel (3-8) oder None
            # IOS Foundation Rating (Club-Integration)
            **ios_data,
            # TVA Sprint A (August 2026) — für masterShortlist Alpha Desk
            "trendScore":     r.get("trendScore"),
            "confluenceScore": r.get("confluenceScore"),
            "adx":            r.get("adx"),
            "tvaRegime":      r.get("tvaRegime"),
            "chopIndex":      r.get("chopIndex"),
            "chopLabel":      r.get("chopLabel"),
            "distToAvwapPct": r.get("distToAvwapPct"),
            "avwapAbove":     r.get("avwapAbove"),
            "obBullDistPct":  r.get("obBullDistPct"),
            "rsScore":        r.get("rsScore"),
            "rsGrade":        r.get("rsGrade"),
            "rsNewHigh":      r.get("rsNewHigh"),
            # NACHGETRAGEN (06.09.2026, Axel-Fund — homeMarket/tightnessPct-
            # Lücke aus dem index.html-v491-Umbau): beide Felder liegen in
            # process_ticker()s Rueckgabe-Dict r bereits vor, wurden aber nie
            # in dieses handverlesene scored-Dict aufgenommen — top20()s
            # _core-Liste referenzierte sie zwar (Zeile ~5230), bekam damit
            # aber immer None. homeMarket faehrt KO-Longs Gap-/Overnight-
            # Risiko-Guardrail (ko-prompts.js REASONING-GUARDRAILS/KO-5);
            # tightnessPct wird von breakout/vcp benoetigt (Minervini-
            # "Tight"-Kriterium).
            "homeMarket":     r.get("homeMarket"),
            "tightnessPct":   r.get("tightnessPct"),
            # NACHGETRAGEN (06.09.2026, beim Beheben des homeMarket/tightnessPct-
            # Funds zusätzlich entdeckt — dieselbe Kategorie Lücke): sma150 und
            # rsRating wurden von _core (Zeile ~5232) ebenfalls seit jeher
            # referenziert, aber nie in dieses Dict aufgenommen.
            "sma150":         r.get("sma150"),
            "rsRating":       r.get("rsRating"),
            # NEU (07.09.2026): echte IV-Perzentil-Daten (s. fetch_iv_percentile_data()
            # weiter unten in dieser Datei) — Ergaenzung zu hvp (historische statt
            # implizite Volatilitaet), None fuer Ticker ausserhalb der externen Quelle.
            "ivpPercentile":  r.get("ivpPercentile"),
            "ivpDays":        r.get("ivpDays"),
            "ivpCurIv":       r.get("ivpCurIv"),
            "ivpHv20":        r.get("ivpHv20"),
            "ivpHv50":        r.get("ivpHv50"),
            "ivpHv100":       r.get("ivpHv100"),
            # NEU (14.09.2026, UIQ Spec v1.2 §3 — dieselbe Kategorie Luecke wie
            # bei homeMarket/tightnessPct/sma150/rsRating: process_ticker()s
            # Rueckgabe-Dict r hatte "sectors"/"sectorTagVersion" schon immer,
            # dieses handverlesene scored-Dict nahm sie aber nie auf, obwohl
            # top20()s _core-Liste (unten, ebenfalls heute ergaenzt) sie
            # verwenden soll.
            "sectors":        r.get("sectors"),
            "sectorTagVersion": r.get("sectorTagVersion"),
            # NEU (14.09.2026, UIQ Spec v1.2 §2.1): eigenstaendiges Feld, NICHT
            # in sCsp gemischt — s. Docstring bei score_underlying_assignment_
            # quality() fuer die bewusste Trennung Premium vs. Underlying-Qualitaet.
            "sUaq":           s_uaq,
        })

    # ── LEADERBOARDS (Top 20 je Strategie) ───────────────────────────────────
    _lb_meta = {}

    def _record_tie_meta(name, key, min_score):
        # v5.45.0: Gleichstandsgroesse VOR der 20er-Kuerzung (s. Changelog).
        qualified = [x[key] for x in scored if x[key] >= min_score]
        top = max(qualified) if qualified else None
        _lb_meta[name] = {
            "rankField": key,
            "minScore": min_score,
            "candidatesAtOrAboveMin": len(qualified),
            "topScore": top,
            "topTieCount": sum(1 for v in qualified if v == top) if qualified else 0,
        }

    def top20(key, min_score=35, extra_fields=None, meta_name=None):
        if meta_name:
            _record_tie_meta(meta_name, key, min_score)
        # Kern-Felder: für alle Strategien relevant für KI-Analyse
        # (v5.18.0, 22.07.2026): MACD, OBV, volRatio, HVP, EMA50/200, pctFromHigh52
        # ergänzt — waren bisher nicht im LB-Eintrag, KI-Prompt sagte "Daten fehlen"
        # NACHGETRAGEN (06.09.2026): homeMarket, tightnessPct — s. Kommentar bei
        # scored.append() oben.
        # NACHGETRAGEN (07.09.2026): ivpPercentile/ivpDays/ivpCurIv/ivpHv20/50/100 —
        # echte IV-Perzentil-Daten, s. fetch_iv_percentile_data().
        # ERGAENZT (uiq_field_audit.py-Fund): VCP-Detailfelder und alle zehn
        # Strategie-Scores fehlten hier komplett, obwohl top20()/_rebuild_
        # fundamental_lb() dieselbe _core-Liste teilen (bewusste Kopie, kein
        # gemeinsamer Konstante — Option B/strukturelle Vereinheitlichung ist
        # zurueckgestellt). Betraf insbesondere das vcp_setups-Leaderboard,
        # das VCP-Detailfelder ohne diese Ergaenzung nie erhalten haette.
        # Axel-Entscheidung: nicht beabsichtigt, ergaenzen.
        _core = ["sym", "score", "price", "grade", "rsi", "atr",
                 "macdHist", "obvTrend", "volRatio", "hvp",
                 "ema50", "ema200", "pctFromHigh52", "dist200",
                 "bbPos", "sma150", "rsRating", "avgVol20",
                 "high52", "low52", "overheat",
                 "homeMarket", "tightnessPct",
                 "ivpPercentile", "ivpDays", "ivpCurIv", "ivpHv20", "ivpHv50", "ivpHv100",
                 "vcpDetected", "vcpContractions", "vcpLastPct", "vcpAvgPrevPct",
                 "vcpVolContraction", "vcpBreakoutVol",
                 "sMinervini", "sSwing", "sMrLong", "sBreakout", "sBreakdown",
                 "sFading", "sVcp", "sKoLong", "sDividend", "sValue",
                 # NEU (14.09.2026, UIQ Spec v1.2 §3): sectors/sectorTagVersion
                 # fehlten hier trotz Vorhandensein in scored[] (Luecke heute
                 # zusammen mit scored.append() geschlossen).
                 "sectors", "sectorTagVersion",
                 # NEU (14.09.2026, UIQ Spec v1.2 §2.1): Underlying Assignment
                 # Quality — s. Docstring bei score_underlying_assignment_quality().
                 "sUaq"]
        return [
            {**{f: x.get(f) for f in _core},
             **({f: x.get(f) for f in extra_fields} if extra_fields else {})}
            for x in sorted(scored, key=lambda x: x[key], reverse=True)
            if x[key] >= min_score
        ][:20]

    # NEU (01.07.2026): Strategie-Scores + Short-Felder (squeezeRisk, koShortLev)
    # aus dem scored-Pass zurück in results mergen, damit sie auch im
    # "tickers"-Output sichtbar sind (tickers=results, nicht tickers=scored).
    # Vorher: squeezeRisk/koShortLev == None in tickers weil Felder nur in
    # scored[] standen, das ausschliesslich für Leaderboards/masterShortlist
    # genutzt wurde.
    scored_by_sym = {x["sym"]: x for x in scored}
    for r in results:
        s = scored_by_sym.get(r.get("sym"))
        if not s:
            continue
        r["sMinervini"]    = s.get("sMinervini",    0)
        r["sSwing"]        = s.get("sSwing",         0)
        r["sMrLong"]       = s.get("sMrLong",        0)
        r["sBreakout"]     = s.get("sBreakout",      0)  # NEU (21.07.2026)
        r["sBreakdown"]    = s.get("sBreakdown",     0)
        r["sFading"]       = s.get("sFading",        0)
        r["bestLong"]      = s.get("bestLong",       0)
        r["bestShort"]     = s.get("bestShort",      0)
        r["shortDir"]      = s.get("shortDir")
        r["squeezeRisk"]   = s.get("squeezeRisk")   # 0-100, >=70 = Fading-Gate zu
        r["koShortLev"]    = s.get("koShortLev")    # Empfohlener Hebel (3-8) oder None
        r["sVcp"]          = s.get("sVcp", 0)
        r["scoreCsp"]      = s.get("sCsp", 0)   # Fix 23.07.2026: fehlte im Merge-Block
        r["scoreCc"]       = s.get("sCc",  0)   # Fix 23.07.2026: fehlte im Merge-Block
        r["tightnessPct"]  = r.get("tightnessPct")  # 5T-Range% aus calc_vcp()

    leaderboards = {
        "long_minervini": top20("sMinervini", 40),
        "long_swing":     top20("sSwing",     35),
        "long_mr":        top20("sMrLong",    30),
        "long_breakout":  top20("sBreakout",  40),   # NEU (21.07.2026)
        "short_breakdown":top20("sBreakdown", 35),
        "short_fading":   top20("sFading",    35),
        "ko_long":        top20("sKoLong",    50),
        "options_csp":    top20("sCsp",       50, extra_fields=["sCsp"], meta_name="options_csp"),   # v5.44.1: Sortierfeld mitfuehren
        # ERGÄNZT (09.09.2026, Axel-Entscheidung "Weg 1" statt Frontend-
        # Workaround, nach Fading-Short-lbKey-Debugging vom selben Tag):
        # atmna/weekly_income/collar teilen sich dieselbe CSP-taugliche
        # Kandidatenmenge wie csp_wheel (identische Screening-Kriterien:
        # HVP, Kurs, Liquidität — die Strategien unterscheiden sich in der
        # Strukturierung, nicht in der Titelauswahl). Bewusst als eigene,
        # echte Leaderboard-Eintraege angelegt statt als Frontend-Alias,
        # damit KoPrompts.stratFromLb() weiterhin eine echte 1:1-Aufloesung
        # bleibt — WICHTIG als Vorbild fuer die geplanten Spread-Strategien
        # (Bull Put Spread, Iron Condor, Calendar Spread), die eine eigene
        # Scoring-Logik (OPTIONS_VOL_CONTEXT) brauchen werden und deshalb
        # ohnehin echte, eigene Leaderboard-Eintraege benoetigen — dieselbe
        # Grundstruktur, hier nur mit identischem statt neuem Score-Feld.
        #
        # PRAEZISIERT (16.09.2026, Backlog #64, Ontologie-Review): Die
        # Kandidatenbasis-Entscheidung von oben gilt weiterhin — ABER
        # gleiche Kandidatenbasis heisst nicht zwingend gleicher Ranking-
        # Score. atmna nutzt jetzt score_options_atmna() (eigene Ranking-
        # Logik: Neutralitaets-/Stabilitaetsbonus statt Oversold-Bonus, s.
        # dortiger Docstring).
        #
        # weekly_income bleibt bewusst bei sCsp — kurzfristige CSP-Variante,
        # dieselbe Positionslogik (Short Put) wie csp_wheel, nur kuerzere
        # DTE. Kein konkreter strategischer Grund fuer eine eigene Ranking-
        # Logik.
        #
        # collar bleibt vorerst EBENFALLS bei sCsp — aber das ist eine
        # bewusst dokumentierte Wissensluecke, kein "genauso okay wie
        # weekly_income"-Fall (Axel-Einwand 16.09.2026): Ein Collar ist
        # strukturell Long Stock + Protective Put + Covered Call, keine
        # Short-Put-Position — die Frage "eignet sich dieser Titel fuer
        # einen OTM-CSP-Entry" (was sCsp beantwortet) ist fuer einen Collar
        # nicht die richtige Frage. sCsp ist hier moeglicherweise semantisch
        # unpassend, nicht nur "ausreichend generisch" wie bei weekly_income.
        # BACKLOG (kein neuer Ticket-Bezeichner vergeben, s. UEBERGABE-
        # 2026-09-16.md): collar shares the generic options candidate score
        # pending a dedicated collar suitability model — bewusst NICHT jetzt
        # gebaut (Scope-Disziplin, kein drittes Score-Modell ohne konkrete
        # Positionsstruktur-Analyse fuer Collar aus dem Boden stampfen).
        "options_atmna":  top20("sAtmna",     50, extra_fields=["sAtmna"], meta_name="options_atmna"), # v5.44.1
        "options_weekly": top20("sCsp",       50, extra_fields=["sCsp"], meta_name="options_weekly"),   # v5.44.1
        "options_collar": top20("sCsp",       50, extra_fields=["sCsp"], meta_name="options_collar"),   # s. Backlog-Kommentar oben; v5.44.1
        "options_cc":     top20("sCc",        30, extra_fields=["sCc"], meta_name="options_cc"),    # v5.44.1
        "vcp_setups":     top20("sVcp",       40, extra_fields=["vcpContractions", "vcpLastPct", "vcpVolContraction", "vcpBreakoutVol"]),
        "long_dividend":  top20("sDividend",  35, extra_fields=["divYield", "payoutRatio", "fcfYield", "roe", "ownerEarningsYield"]),   # Backlog #13b, ownerEarningsYield ERGAENZT 09.09.2026
        "long_value":     top20("sValue",     35, extra_fields=["peForward", "pb", "fcfYield", "roe", "analystUpside", "ownerEarningsYield"]),  # Backlog #13b, ownerEarningsYield ERGAENZT 09.09.2026
    }

    # ── REGIME-ADAPTIVER MASTER-SHORTLIST ALGORITHMUS v2 (Gemini-Review Fix C+F) ──
    regime_upper = market_regime.upper() if market_regime else "NEUTRAL"
    is_bear = any(x in regime_upper for x in ["STRESS", "BEAR", "PANIC"])
    is_bull = any(x in regime_upper for x in ["BULL", "POST_PANIC"])

    shortlist_dict = {}   # Fix F: Dict verhindert Duplikate, Dict-Key = Ticker-Symbol

    if is_bear:
        # Bärenmarkt: MR Long zuerst (Kapitulation = Priorität 1), dann Breakdown-Shorts
        for x in scored:
            if x["sMrLong"] >= 45:
                shortlist_dict[x["sym"]] = {**x,
                    "masterScore": min(100, x["sMrLong"] * 1.2),
                    "masterStrategy": "long_mr"}
        for x in scored:
            if x["bestShort"] >= 55 and x["sym"] not in shortlist_dict:
                shortlist_dict[x["sym"]] = {**x,
                    "masterScore": min(100, x["bestShort"]),
                    "masterStrategy": "short_" + (x["shortDir"] or "breakdown").lower()}

    elif is_bull:
        # Bullenmarkt: Minervini + Swing primär, Fading-Shorts selektiv
        # REGIME-FIT (Spec v1.2 §1.1, 14.09.2026): BULL_QUIET/BULL_FRAGILE
        # waren hier bisher identisch behandelt (beide matchen "is_bull"
        # oben) -- jetzt ueber regime_fit() multiplikativ unterschieden,
        # aktuell noch neutral (1.0), s. REGIME_FIT-Kommentar oben.
        for x in scored:
            if x["sMinervini"] >= 75:
                shortlist_dict[x["sym"]] = {**x,
                    "masterScore": min(100, x["sMinervini"] * regime_fit(regime_upper, "long_minervini")),
                    "masterStrategy": "long_minervini"}
            elif x["sSwing"] >= 70 and x["sym"] not in shortlist_dict:
                shortlist_dict[x["sym"]] = {**x,
                    "masterScore": min(100, x["sSwing"] * regime_fit(regime_upper, "long_swing")),
                    "masterStrategy": "long_swing"}
            elif x["sFading"] >= 70 and x["sym"] not in shortlist_dict:
                shortlist_dict[x["sym"]] = {**x,
                    "masterScore": min(100, x["sFading"] * regime_fit(regime_upper, "short_fading")),
                    "masterStrategy": "short_fading"}

    else:
        # Fix C: NEUTRAL Fallback — Top 5 aus JEDER Strategie, kein leeres Ergebnis mehr
        strat_map = [
            ("sMinervini",  "long_minervini",  50),
            ("sSwing",      "long_swing",      50),
            ("sMrLong",     "long_mr",         45),
            ("sBreakdown",  "short_breakdown", 50),
            ("sFading",     "short_fading",    50),
        ]
        for key, label, min_score in strat_map:
            top5 = sorted(scored, key=lambda x: x.get(key, 0), reverse=True)[:5]
            for x in top5:
                if x.get(key, 0) >= min_score and x["sym"] not in shortlist_dict:
                    shortlist_dict[x["sym"]] = {**x,
                        "masterScore": x[key],
                        "masterStrategy": label}

    # Fix F: Sortierung nach masterScore — knallhart, keine Alphabetik-Artefakte
    master_shortlist_raw = sorted(shortlist_dict.values(),
                                   key=lambda x: x["masterScore"], reverse=True)

    master_shortlist_raw = master_shortlist_raw[:20]

    # Kompaktes Format fuer JSON (erweitertes Payload fuer Alpha Desk Scanner-Paritaet)
    master_shortlist = [
        {
            "sym":           c["sym"],
            "price":         c["price"],
            "strategy":      c["masterStrategy"],
            "score":         round(c["masterScore"]),
            "grade":         c["grade"],
            "rsi":           c["rsi"],
            "atr":           c["atr"],
            "shortDir":      c.get("shortDir"),
            "overheat":      c.get("overheat"),
            # Chart-Metriken fuer Alpha Desk (MACD, OBV, 52W, EMA, Bollinger)
            "ema50":         c.get("ema50"),
            "ema200":        c.get("ema200"),
            "macdHist":      c.get("macdHist"),
            "obvTrend":      c.get("obvTrend"),
            "bbPos":         c.get("bbPos"),
            "volRatio":      c.get("volRatio"),
            "hvp":           c.get("hvp"),
            "hv10":          c.get("hv10"),
            "pctFromHigh52": c.get("pctFromHigh52"),
            "dist200":       c.get("dist200"),
            "dist50":        c.get("dist50"),
            "high52":        c.get("high52"),
            "low52":         c.get("low52"),
            "bullSignals":   c.get("bullSignals"),
            # Alle Strategie-Scores fuer Frontend-Kontext
            "sMinervini":    c.get("sMinervini"),
            "sSwing":        c.get("sSwing"),
            "sMrLong":       c.get("sMrLong"),
            "sBreakdown":    c.get("sBreakdown"),
            "sFading":       c.get("sFading"),
            # IOS Foundation
            "iosScore":      c.get("iosScore"),
            "iosRating":     c.get("iosRating"),
            "iosDecision":   c.get("iosDecision"),
            "iosDiagTrend":  c.get("iosDiagTrend"),
            "iosDiagEntry":  c.get("iosDiagEntry"),
            "iosDiagWarn":   c.get("iosDiagWarn"),
            "iosQuality":    c.get("iosQuality"),
            "iosEntry":      c.get("iosEntry"),
            "iosIsLeader":   c.get("iosIsLeader"),
            "iosSummary":    c.get("iosSummary"),
            # TVA Sprint A (August 2026)
            "trendScore":    c.get("trendScore"),
            "confluenceScore": c.get("confluenceScore"),
            "adx":           c.get("adx"),
            "tvaRegime":     c.get("tvaRegime"),
            "chopIndex":     c.get("chopIndex"),
            "chopLabel":     c.get("chopLabel"),
            "distToAvwapPct": c.get("distToAvwapPct"),
            "avwapAbove":    c.get("avwapAbove"),
            "obBullDistPct": c.get("obBullDistPct"),
            "rsScore":       c.get("rsScore"),
            "rsGrade":       c.get("rsGrade"),
            "rsNewHigh":     c.get("rsNewHigh"),
            # Fibonacci-Screening-Modul v1.0
            "f_setup":       c.get("f_setup"),
            "f_score":       c.get("f_score"),
            "f_next_name":   c.get("f_next_name"),
            "f_next_p":      c.get("f_next_p"),
            "f_dist_atr":    c.get("f_dist_atr"),
            "f_strike":      c.get("f_strike"),
            "f_lvls":        c.get("f_lvls"),
            # NACHGETRAGEN (07.09.2026, Axel-Fund — VCP-Live-Test zeigte trotz
            # ALLER bisherigen Fixes weiterhin "0x, kein vollst. VCP"): masterShortlist
            # ist eine NEUNTE unabhaengige, handgepflegte Feldliste — komplett getrennt
            # von master["tickers"]=results (das volle Universum, dort bereits korrekt).
            # loadScannerFromKV() (Scanner-Tab) laedt tatsaechlich AUS masterShortlist,
            # nicht aus dem vollen Ticker-Array — deshalb griffen alle bisherigen Fixes
            # an topResults.push()/kvDataToTickerData()/buildParameterPool()/tickerList
            # nicht, wenn der Scanner-Tab ueber DIESEN Pfad laedt.
            "homeMarket":       c.get("homeMarket"),
            "tightnessPct":     c.get("tightnessPct"),
            "sma150":           c.get("sma150"),
            "rsRating":         c.get("rsRating"),
            "vcpDetected":      c.get("vcpDetected"),
            "vcpContractions":  c.get("vcpContractions"),
            "vcpLastPct":       c.get("vcpLastPct"),
            "vcpAvgPrevPct":    c.get("vcpAvgPrevPct"),
            "vcpVolContraction":c.get("vcpVolContraction"),
            "vcpBreakoutVol":   c.get("vcpBreakoutVol"),
            "ivpPercentile":    c.get("ivpPercentile"),
            "ivpDays":          c.get("ivpDays"),
            "ivpCurIv":         c.get("ivpCurIv"),
            "ivpHv20":          c.get("ivpHv20"),
            "ivpHv50":          c.get("ivpHv50"),
            "ivpHv100":         c.get("ivpHv100"),
            "sBreakout":        c.get("sBreakout"),
            "sVcp":             c.get("sVcp"),
            "sKoLong":          c.get("sKoLong"),
            "sDividend":        c.get("sDividend"),
            "sValue":           c.get("sValue"),
        }
        for c in master_shortlist_raw
    ]

    log.info(f"  Leaderboards: Minervini={len(leaderboards['long_minervini'])} | "
             f"Swing={len(leaderboards['long_swing'])} | MR={len(leaderboards['long_mr'])} | "
             f"Breakout={len(leaderboards['long_breakout'])} | "
             f"Breakdown={len(leaderboards['short_breakdown'])} | Fading={len(leaderboards['short_fading'])} | "
             f"KO-Long={len(leaderboards['ko_long'])} | CSP={len(leaderboards['options_csp'])} | CC={len(leaderboards['options_cc'])} | VCP={len(leaderboards['vcp_setups'])}")

    # Strategie-Scores in die originalen results schreiben (fuer Ticker-Export)
    scored_map = {x["sym"]: x for x in scored}
    for r in results:
        s = scored_map.get(r.get("sym"), {})
        if s:
            r["sMinervini"] = s.get("sMinervini", 0)
            r["sSwing"]     = s.get("sSwing", 0)
            r["sMrLong"]    = s.get("sMrLong", 0)
            r["sBreakdown"] = s.get("sBreakdown", 0)
            r["sFading"]    = s.get("sFading", 0)
            r["bestLong"]   = s.get("bestLong", 0)
            r["bestShort"]  = s.get("bestShort", 0)
            r["shortDir"]   = s.get("shortDir")
    log.info(f"  Master Shortlist: {len(master_shortlist)} Kandidaten | Regime: {regime_upper}")

    return {
        "leaderboards":   leaderboards,
        "leaderboardMeta": _lb_meta,   # v5.45.0
        "masterShortlist": master_shortlist,
        "regimeUsed":     regime_upper,
        "timestamp":      datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _fit_label(score: int) -> str:
    if score >= 75: return "HIGH FIT"
    if score >= 45: return "MODERATE FIT"
    return "AVOID"


def _fit_conclusion(score: int) -> str:
    if score >= 75: return "FAVOURABLE"
    if score >= 45: return "MODERATE"
    return "AVOID"


def _get_atmna_flag(regime: str) -> str:
    """Liest den bestehenden regime-weiten ATM/NA-Ampel-Wert aus _MCM_REGIME_GATES
    (Zeile ~74ff). Einzige Quelle der Wahrheit bleibt dort; hier nur Lookup."""
    table = _MCM_REGIME_GATES.get(regime, {})
    return table.get("strategies", {}).get("atmna", "amber")


def _extract_json_object(raw: str) -> str:
    """Extrahiert das erste vollstaendige, klammerbalancierte JSON-Objekt
    aus einem Text — unabhaengig davon, ob davor/danach Erklaertext,
    Markdown-Ueberschriften oder Code-Fences stehen.

    Modulebene seit 15.09.2026 (zuvor lokal verschachtelt in
    enrich_options_watchlist_with_ai()) — wird jetzt von ZWEI KI-Enrichment-
    Funktionen genutzt (Options-Watchlist UND Master-Shortlist, beide mit
    demselben alten, fragilen Fence-Stripping-Bug); auf Modulebene gehoben,
    um genau die Art von Kopie-Drift zu vermeiden, die in diesem Projekt
    bereits mehrfach dokumentiert Probleme verursacht hat (s. z.B. die
    "5 unabhaengige Feldlisten"-Historie vom 07.09.2026).

    ZWEITE Iteration, 15.09.2026 (die erste Fassung — reine Fence-
    Entfernung, s. AGGREGATOR_VERSION-Changelog — ging von einer falschen
    Hypothese aus: nur eine ueberschuessige Fence-ZEILE, kein Erklaertext
    drumherum). Echter Rohtext (Diagnose-Log derselben Version, direkt
    live geprueft) zeigt zwei tatsaechliche Muster, beide vom
    strike_prompt-Call (EIC-Layer), der anders als der erste Options-KI-
    Prompt KEINE "kein Markdown/keine Erlaeuterung"-Anweisung hatte:
    (a) valides JSON, gefolgt von einer Fence-Zeile UND anschliessender
    mehrzeiliger Herleitung/Tabelle (z.B. PYPL/SHW/MFG/TRP/ACAD) —
    "Extra data" bei der alten Logik, da die Fence nicht am Textende
    stand; (b) das Modell beginnt mit ausfuehrlicher Herleitung VOR dem
    JSON, das knappe max_tokens=150-Budget des zweiten Calls ist dann
    oft aufgebraucht, bevor ueberhaupt JSON generiert wird (z.B. UNP/
    NSC/PLD/ADBE/ODFL/ENGIY/XLRE) — "Expecting value" bei der alten
    Logik. Primaerer Fix dafuer ist eine verschaerfte Prompt-Anweisung
    im strike_prompt (s. dort); diese Funktion ist die zusaetzliche,
    Prompt-unabhaengige Absicherung fuer Fall (a) und alle Ticker, bei
    denen die Klammer trotzdem vorhanden ist. LIVE VERIFIZIERT (15.09.2026,
    18:11-18:14 Uhr Lauf): Options-Watchlist-Fehlerquote 0/15.
    """
    start = raw.find('{')
    if start == -1:
        return raw.strip()  # kein JSON auffindbar — json.loads() soll den echten Fehler werfen
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_string:
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return raw[start:i + 1]
    return raw[start:].strip()  # unvollstaendig (echte Trunkierung) — json.loads() soll failen


async def enrich_options_watchlist_with_ai(watchlist: list, market_data: dict,
                                             api_key: str | None = None) -> list:
    """
    KI-Enrichment fuer die Options-Watchlist — v2.0 (28.08.2026, Legal-Briefing-
    Audit Backlog #62-Vorarbeit): Ersetzt die bisherige "Trade-Generator"-Logik
    (Strike/DTE/Delta/Praemie als direkte Handlungsempfehlung) durch eine
    "Decision-Support"-Struktur: Setup-Fit-Score + Faktoren + Parameterbereiche,
    KEIN imperativer Kauf-/Eroeffnungs-Schritt. Konkrete Zahlen (Strike/Delta/
    Praemie) wandern in einen separaten EIC-Only-Layer (ki_eic-Feld),
    serverseitig gefiltert in ko-sync-worker.js (v2.2, stripKiEic()).

    Strategiewahl weiterhin KI-delegiert aus 4 Optionen (csp/csp_atm_na/
    covered_call/credit_spread), NICHT algorithmisch vorentschieden — csp_atm_na
    nutzt vorerst denselben Score wie csp (Backlog #64: eigener Score aussteht),
    ergaenzt um den bereits vorhandenen regime-weiten ATM/NA-Ampel-Hinweis aus
    _MCM_REGIME_GATES.
    """
    if not api_key or not watchlist:
        log.warning("  Options-KI-Enrichment: kein API-Key oder leere Watchlist — uebersprungen")
        return watchlist

    import json as json_mod, urllib.request, urllib.error

    enriched = []
    top15 = watchlist[:15]

    vix_term  = market_data.get("vixTerm") or {}
    vix_val   = vix_term.get("vix", "?")
    vix3m_val = vix_term.get("vix3m", "?")
    regime    = market_data.get("regimeUsed", "NEUTRAL")
    atmna_flag = _get_atmna_flag(regime)

    for c in top15:
        sym      = c["sym"]
        price    = c.get("price")
        hvp      = c.get("hvp", 0)
        s_csp    = c.get("scoreCsp", 0)
        s_cc     = c.get("scoreCc", 0)
        s_spread = c.get("scoreSpread", 0)
        rsi      = c.get("rsi")
        dist200  = c.get("dist200")
        macro_note = c.get("_macroNote") or "keine besonderen Auffälligkeiten"

        prompt = f"""Du bist die quantitative Options-Analyse-Engine von UnderlyingIQ.
Du interpretierst ausschließlich die unten bereitgestellten Daten und Regeln.
Du darfst KEINE zusätzlichen Handelsregeln, Schwellenwerte oder Marktdaten erfinden.
Du sprichst NIE eine Kauf-/Verkaufs- oder Eröffnungsempfehlung aus — deine Aufgabe
ist die Erklärung der Modell-Kompatibilität, nicht die Transaktionsentscheidung.
Antworte NUR mit dem JSON-Objekt — kein Markdown, kein Präambel.

MARKTKONTEXT:
- Regime: {regime}
- VIX: {vix_val} (VIX3M: {vix3m_val})
- Makro-Hinweis: {macro_note}
- Regime-Ampel CSP(ATM/NA): {atmna_flag} (grün=günstig, gelb=neutral, rot=ungünstig)
- Fiktives Modell-Depot: 100.000 EUR (BaFin-konforme Deskription gemäß §1 WpHG)

KANDIDAT:
- Ticker: {sym}
- Kurs: {price} USD
- Scores je Options-Strategie (0-100): CSP={s_csp} | Covered-Call={s_cc} | Credit-Spread={s_spread}
- HVP: {hvp}% | RSI(14): {round(rsi, 1) if rsi else 'n/v'} | Abstand 200-Tage-Linie: {dist200}%

Bestimme zuerst, welche Options-Strategie für diesen Titel am besten passt — wähle aus
genau diesen 4 Optionen: "csp" (klassischer OTM-CSP), "csp_atm_na" (CSP am Geld, höherer
Zeitwert, höhere Assignment-Wahrscheinlichkeit — bevorzugt bei günstiger ATM/NA-Ampel),
"covered_call", "credit_spread". Nutze die Scores als Hauptkriterium; die ATM/NA-Ampel
beeinflusst nur die Wahl zwischen "csp" und "csp_atm_na" bei ausreichendem CSP-Score.

Gib zurück:
{{
  "sym": "{sym}",
  "strategy": <"csp"|"csp_atm_na"|"covered_call"|"credit_spread">,
  "fitScore": <0-100, der Score der gewählten Strategie (CSP-Varianten nutzen den CSP-Score)>,
  "positiveFactors": [<max. 4 kurze, faktenbasierte Stichpunkte NUR aus obigen Daten>],
  "riskFactors": [<max. 3 Stichpunkte; bei "csp"/"csp_atm_na" IMMER: "bleibt ein
                    Long-Equity-Risiko bei Assignment"; bei "csp_atm_na" ZUSÄTZLICH:
                    "ATM-Strikes besitzen eine höhere Assignment-Wahrscheinlichkeit als
                    OTM-Strikes"; bei "covered_call" IMMER: Opportunity-Cost bei starkem
                    Aufwärtstrend>],
  "requiredChecks": [<max. 3 Stichpunkte, IMMER inkl. "Earnings-Termin vor
                       Positionseröffnung prüfen">],
  "modelParamRange": {{"dte": "21-35 Tage",
                        "strikeGuideline": <je Strategie: "unterhalb des aktuellen Kurses"
                          | "am oder nahe dem aktuellen Kurs" | "oberhalb des aktuellen
                          Kurses" je nach gewählter Strategie>}},
  "conclusion": <"FAVOURABLE"|"MODERATE"|"AVOID" passend zu fitScore>,
  "note": "Deskriptive Modellauswertung gemäß §1 WpHG, keine individuelle Anlageempfehlung."
}}"""

        try:
            req_body = json_mod.dumps({
                "model": "claude-sonnet-4-6",
                # ERHOEHT 15.09.2026 (Bugfix, Live-Log-Fund): war 500, zu knapp fuer
                # das volle Antwort-Schema (bis zu 4 positiveFactors + 3 riskFactors +
                # 3 requiredChecks + modelParamRange + note, auf Deutsch mit
                # Finanzfachsprache) — 24% der Kandidaten (12/50) brachen im echten
                # Lauf mitten im JSON ab ("Unterminated string"/"Extra data"/
                # "Expecting value" beim json_mod.loads() unten), Kandidat blieb dann
                # komplett ohne ki/ki_eic-Feld im Output. max_tokens ist eine
                # Obergrenze, kein Zielwert — Kosten steigen nur fuer die zuvor
                # abgeschnittenen Faelle, nicht fuer die ohnehin schon darunter
                # fertigen ~76%. Analog zur bereits behobenen ANTHROPIC_MAX_TOKENS-
                # Truncation in generate_public_recommendations.js (09.09.2026).
                "max_tokens": 1000,
                "messages": [{"role": "user", "content": prompt}]
            }).encode()
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=req_body,
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = json_mod.loads(resp.read().decode())
                text = resp_data.get("content", [{}])[0].get("text", "")
                text = _extract_json_object(text)
                try:
                    ki_params = json_mod.loads(text)
                except json_mod.JSONDecodeError:
                    # Diagnose-Log 15.09.2026: der bisherige Fence-Fix ist eine
                    # anhand des Fehlerbilds rekonstruierte Hypothese, nicht
                    # gegen den rohen Response-Text verifiziert. Falls trotzdem
                    # noch etwas durchrutscht, hier der echte Text (bis 500
                    # Zeichen, reicht i.d.R. um die Struktur zu sehen) statt
                    # erneut zu raten.
                    log.warning(f"    Options-KI {sym} RAW-Response nach Parse-Fehler: {text[:500]!r}")
                    raise

                # fitLabel/conclusion serverseitig aus fitScore ableiten statt der KI zu
                # überlassen (Konsistenz-Garantie, vgl. Bucketing-Vorgabe).
                fit_score = ki_params.get("fitScore", 0)
                ki_params["fitLabel"]  = _fit_label(fit_score)
                ki_params["conclusion"] = _fit_conclusion(fit_score)

                # EIC-Only-Layer: konkrete Zahlen weiterhin berechnen, aber getrennt
                # vom Public-sichtbaren Analyseblock halten (ko-sync-worker.js filtert
                # "ki_eic" komplett für Nicht-Owner).
                strike_prompt = f"""Berechne NUR folgende konkrete Werte für {sym} als JSON,
basierend auf Strategie "{ki_params.get('strategy')}", Kurs {price} USD, HVP {hvp}%:
{{"strikeSuggestion": <Strike in USD>, "dte": <Tage>, "deltaTarget": <Float>,
"premiumEstimate": <% des Strikes>}}
Antworte AUSSCHLIESSLICH mit dem JSON-Objekt selbst. Keine Herleitung, keine
Erläuterung, kein Markdown, keine Code-Fence, kein Text davor oder danach."""
                req2_body = json_mod.dumps({
                    "model": "claude-sonnet-4-6", "max_tokens": 150,
                    "messages": [{"role": "user", "content": strike_prompt}]
                }).encode()
                req2 = urllib.request.Request(
                    "https://api.anthropic.com/v1/messages", data=req2_body,
                    headers={"Content-Type": "application/json", "x-api-key": api_key,
                             "anthropic-version": "2023-06-01"}, method="POST")
                with urllib.request.urlopen(req2, timeout=15) as resp2:
                    resp2_data = json_mod.loads(resp2.read().decode())
                    text2 = resp2_data.get("content", [{}])[0].get("text", "")
                    text2 = _extract_json_object(text2)
                    try:
                        ki_eic = json_mod.loads(text2)
                    except json_mod.JSONDecodeError:
                        log.warning(f"    Options-KI {sym} (EIC-Layer) RAW-Response nach Parse-Fehler: {text2[:500]!r}")
                        raise

                enriched.append({**c, "ki": ki_params, "ki_eic": ki_eic})
                log.info(f"    Options-KI {sym}: Strategie={ki_params.get('strategy')} | "
                         f"Fit={fit_score} ({ki_params.get('conclusion')})")
        except Exception as e:
            log.warning(f"    Options-KI {sym} Fehler: {e}")
            enriched.append(c)

    enriched_syms = {x["sym"] for x in enriched}
    for c in watchlist[15:]:
        if c["sym"] not in enriched_syms:
            enriched.append(c)

    return enriched


async def enrich_shortlist_with_ai(shortlist: list, market_data: dict,
                                    api_key: str | None = None) -> list:
    """
    KI-Enrichment: Claude Sonnet analysiert Top-15 Shortlist-Kandidaten
    und generiert strukturierte Trading-Parameter als JSON.
    """
    if not api_key or not shortlist:
        log.warning("  KI-Enrichment: kein API-Key oder leere Shortlist — uebersprungen")
        return shortlist

    import json as json_mod, urllib.request, urllib.error

    enriched = []
    top15 = shortlist[:15]

    # Fix Gemini Review 1: dual-regime — VIX-Struktur vs. Leaderboard-Regime
    vix_term     = market_data.get("vixTerm") or {}
    vix_signal   = market_data.get("vixRegime", vix_term.get("signal", "?"))
    vix_val      = market_data.get("vixActual", vix_term.get("vix", "?"))
    vix3m_val    = market_data.get("vix3mActual", vix_term.get("vix3m", "?"))
    ratio_val    = market_data.get("ratioActual", vix_term.get("ratio", "?"))
    lb_regime    = market_data.get("regimeUsed", "NEUTRAL")   # Leaderboard-Regime (Strategie-Filter)
    # Für KI-Prompt: echtes VIX-Termstruktur-Regime verwenden
    regime = f"{lb_regime} | VIX-Struktur: {vix_signal} (VIX:{vix_val} / VIX3M:{vix3m_val} = {ratio_val})" 

    for c in top15:
        sym      = c["sym"]
        strategy = c["strategy"]
        price    = c["price"]
        atr      = c["atr"] or 0
        rsi      = c["rsi"]
        overheat = c["overheat"]
        is_short = strategy.startswith("short")

        strat_labels = {
            "long_minervini":  "Minervini SEPA (Stage 2 Ausbruch)",
            "long_swing":      "Swing-Pullback (EMA-Bounce)",
            "long_mr":         "Mean Reversion Long (Kapitulations-Bounce)",
            "short_breakdown": "Short Breakdown (Trendfolge abwaerts)",
            "short_fading":    "Short Fading (FOMO-Top Mean Reversion)",
        }
        strat_label = strat_labels.get(strategy, strategy)

        prompt = f"""Du bist die quantitative Analyse-Engine von UnderlyingIQ.
Erstelle fuer diesen Kandidaten ein praezises Setup-JSON.
Antworte NUR mit dem JSON-Objekt — kein Markdown, kein Praeambel.

MARKTKONTEXT:
- Regime: {regime}
- VIX: {vix_val}
- Fiktives Modell-Depot: 100.000 EUR (BaFin-konforme Deskription gemaess §1 WpHG)

KANDIDAT:
- Ticker: {sym}
- Kurs: {price} USD
- Strategie: {strat_label}
- Score: {c['score']}/100
- ATR(14): {round(atr, 2) if atr else 'n/v'}
- RSI(14): {round(rsi, 1) if rsi else 'n/v'}
- Ueberhitzung: {overheat}/100
- Richtung: {"SHORT" if is_short else "LONG"}

Berechne mathematisch praezise (alle Werte auf 2 Dezimalstellen):
{{
  "sym": "{sym}",
  "strategy": "{strategy}",
  "direction": "<SHORT oder LONG>",
  "trigger": <Einstiegsniveau: {"Short-Trigger unter" if is_short else "Buy Stop ueber"} dem {"Swing-Hoch" if is_short else "Tageshoch"} in USD>,
  "stopLoss": <Stop-Loss in USD: {"Swing-Hoch + 0.5×ATR" if is_short else "letztes Swing-Tief - 0.3×ATR"}>,
  "target": <Take-Profit in USD: CRV min. 2:1 zum Stop-Abstand>,
  "crv": <Chance-Risiko-Verhaeltnis als Float>,
  "holdingDays": <Haltedauer in Tagen: Short-Swing 3-7, Position-Trade 10-30>,
  "positionPct": <Depotanteil in %: max 2% bei Long, max 1% bei Short>,
  "leverageRec": <"Konservativ: Aktie/ETF" oder "Moderat: KO-Zertifikat Hebel 2-3" oder "Aggressiv: KO Hebel 4-6">,
  "riskClass": <"LOW"|"MEDIUM"|"HIGH">,
  "keyRisk": <1 Satz: Hauptrisiko dieses Setups>,
  "note": <1 Satz: Wichtigste deskriptive Beobachtung, §1 WpHG-konform>
}}"""

        try:
            req_body = json_mod.dumps({
                "model": "claude-sonnet-4-6",
                "max_tokens": 400,
                "messages": [{"role": "user", "content": prompt}]
            }).encode()
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=req_body,
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = json_mod.loads(resp.read().decode())
                text = resp_data.get("content", [{}])[0].get("text", "")
                text = _extract_json_object(text)
                try:
                    ki_params = json_mod.loads(text)
                except json_mod.JSONDecodeError:
                    # Diagnose-Logging analog zu enrich_options_watchlist_with_ai()
                    # (15.09.2026) — dieselbe Klammer-Extraktion, hier bisher ohne
                    # beobachtete Fehler live, aber derselbe alte Bug-Pattern war
                    # vorher auch hier vorhanden (Fence-Stripping nur bei
                    # oeffnender Fence). Falls doch mal was durchrutscht, gleich
                    # den echten Text statt einer neuen Hypothese.
                    log.warning(f"    KI {sym} RAW-Response nach Parse-Fehler: {text[:500]!r}")
                    raise
                enriched.append({**c, "ki": ki_params})
                log.info(f"    KI {sym}: Trigger={ki_params.get('trigger')} | SL={ki_params.get('stopLoss')} | CRV={ki_params.get('crv')}")
        except Exception as e:
            log.warning(f"    KI {sym} Fehler: {e}")
            enriched.append(c)   # ohne KI-Enrichment

    # Nicht-enriched hinzufuegen
    enriched_syms = {x["sym"] for x in enriched}
    for c in shortlist[15:]:
        if c["sym"] not in enriched_syms:
            enriched.append(c)

    return enriched

# ── EINZELTITEL VERARBEITUNG ──────────────────────────────────────────────────

def calc_fibonacci_levels(r: dict) -> dict:
    """
    Fibonacci-Screening-Modul v1.0 (Gemini-Blueprint, 30.06.2026).
    Berechnet Retracement/Extension-Level aus der 52-Wochen-Range (high52/low52),
    einen Confluence-Score (0-100) und klassifiziert handelbare Setups.

    Kompakte Keys (f_*) zur Schonung der KV-Storage-Größe.
    Performance: <0.2ms pro Ticker, nutzt ausschließlich bereits vorhandene Felder.

    Setup-Typen:
      CSP_ZONE   — Preis nahe 61.8%/78.6% Retracement + nicht im Bärenmarkt
                   → Cash-Secured-Put-Kandidat, Strike leicht unterhalb des Levels
      BREAKOUT   — Preis durchbricht 23.6%/38.2% mit erhöhtem Volumen
      EXTENSION  — Preis nahe 127.2%/161.8% Extension + überkauft (RSI>70)
                   → Covered-Call-Kandidat, Strike am Extension-Level
      NO_SETUP   — keine Confluence / zu weit entfernt
    """
    high  = r.get("high52", 0) or 0
    low   = r.get("low52", 0) or 0
    price = r.get("price", 0) or 0
    atr   = r.get("atr", 1.0) or 1.0
    ema50  = r.get("ema50")
    ema200 = r.get("ema200")
    rsi    = r.get("rsi", 50) or 50
    regime = (r.get("regime") or "").lower()
    vol_ratio = r.get("volRatio", 1.0) or 1.0

    if high == low or price == 0:
        return {"f_setup": "NO_SETUP", "f_score": 0}

    rng = high - low

    # ── 1. Levels berechnen (Retracements + Extensions) ──────────────────────
    fibo = {
        "r236":  high - rng * 0.236,
        "r382":  high - rng * 0.382,
        "r500":  high - rng * 0.500,
        "r618":  high - rng * 0.618,
        "r786":  high - rng * 0.786,
        "e1272": high + rng * 0.272,
        "e1618": high + rng * 0.618,
    }

    all_levels = [
        ("23.6%",  fibo["r236"]),  ("38.2%",  fibo["r382"]), ("50.0%", fibo["r500"]),
        ("61.8%",  fibo["r618"]),  ("78.6%",  fibo["r786"]),
        ("127.2%", fibo["e1272"]), ("161.8%", fibo["e1618"]),
    ]

    # ── 2. Nächstes Level identifizieren ──────────────────────────────────────
    next_lvl_name, next_lvl_p = min(all_levels, key=lambda x: abs(price - x[1]))
    dist_atr = abs(price - next_lvl_p) / atr if atr else 99

    # ── 3. Confluence-Score (0-100) ───────────────────────────────────────────
    # A) Distanz-Dämpfung (max 50 Pkt) — 0 ATR Abstand = 50 Pkt, ab 1.5 ATR = 0
    s_dist = max(0, 50 * (1 - (dist_atr / 1.5)))

    # B) MA-Confluence (max 25 Pkt) — Fibo-Level deckt sich mit EMA200/EMA50
    s_ma = 0
    if ema200 and abs(next_lvl_p - ema200) <= 1.0 * atr:
        s_ma = 25
    elif ema50 and abs(next_lvl_p - ema50) <= 1.0 * atr:
        s_ma = 15

    # C) Technischer Match-Bonus (max 25 Pkt)
    s_tech = 0
    is_retracement = next_lvl_name in ("23.6%", "38.2%", "50.0%", "61.8%", "78.6%")
    if is_retracement:
        if regime in ("bull", "side"): s_tech += 10
        if rsi < 35:                   s_tech += 15
    else:  # Extension (Widerstand)
        if regime == "bear":  s_tech += 10
        if rsi > 65:           s_tech += 15

    conf_score = int(min(100, s_dist + s_ma + s_tech))

    # ── 4. Setup-Klassifikation (nur wenn Abstand <= 0.75 ATR) ────────────────
    setup  = "NO_SETUP"
    strike = None

    if dist_atr <= 0.75:
        if next_lvl_name in ("61.8%", "78.6%") and price >= next_lvl_p and regime != "bear":
            setup  = "CSP_ZONE"
            strike = round(next_lvl_p - (0.2 * atr), 2)
        elif next_lvl_name in ("23.6%", "38.2%") and price > next_lvl_p and vol_ratio > 1.2:
            setup = "BREAKOUT"
        elif next_lvl_name in ("127.2%", "161.8%") and rsi > 70:
            setup  = "EXTENSION"
            strike = round(next_lvl_p, 2)

    return {
        "f_lvls":      {k: round(v, 2) for k, v in fibo.items()},
        "f_next_name": next_lvl_name,
        "f_next_p":    round(next_lvl_p, 2),
        "f_dist_atr":  round(dist_atr, 2),
        "f_score":     conf_score,
        "f_setup":     setup,
        "f_strike":    strike,
    }


def _calc_squeeze_risk_df(closes: list, volumes: list, hvp: int, rsi: float) -> int:
    """
    Squeeze-Risiko-Score (0-100) — Gemini-Blueprint v2 (01.07.2026).
    Verbesserte Version ggü. calc_squeeze_risk(r): nutzt direktionalen
    Volumen-Check (Spike an grünem Tag = potenzielle Short-Eindeckung),
    was das entscheidende Squeeze-Frühwarnsignal ist.

    Gate für score_short_fading(): Score >=70 sperrt Fading-Shorts.

    Kombinations-Logik:
    - Niedrige HVP + überverkaufter RSI + Volumen-Spike an grünem Tag
      = maximales Squeeze-Signal (85 Punkte, sofortiger Gate-Trigger)
    - Breiterer Score für Zwischenwerte (kein Alles-oder-Nichts)
    """
    if not closes or not volumes or len(closes) < 21:
        return 0

    score = 0

    # A) Niedrige implizite Volatilität — aufgestaute Spannung
    if hvp is not None:
        if hvp < 15:   score += 30
        elif hvp < 25: score += 15

    # B) RSI überverkauft — potenzielle Eindeckungs-Kandidaten warten
    if rsi is not None:
        if rsi < 25:   score += 25
        elif rsi < 35: score += 12

    # C) Direktionaler Volumen-Check (Gemini-Blueprint):
    # Volumen-Spike speziell an einem grünen Tag = Eindeckung beginnt
    try:
        last_close  = closes[-1]
        last_open   = closes[-2]        # Proxy: vorheriger Close als Open
        last_vol    = volumes[-1] if volumes[-1] else 0
        vol_mean_20 = sum(v for v in volumes[-21:-1] if v) / 20 if len(volumes) >= 21 else 0
        vol_spike   = vol_mean_20 > 0 and last_vol > vol_mean_20 * 1.5
        price_up    = last_close > last_open

        # Maximales Signal (Gemini): alle drei Bedingungen erfüllt
        if hvp is not None and hvp < 20 and rsi is not None and rsi < 30 and vol_spike and price_up:
            return 85   # Kritisches Squeeze-Risiko → Gate schließt sofort

        if vol_spike and price_up:
            score += 20
        elif vol_spike:
            score += 10
    except Exception:
        pass

    return max(0, min(100, score))


# ── Home-Market-Ableitung (04.09.2026, KO-5-Fix) ────────────────────────────
# Massgeblich fuer Gap-/Overnight-Risiko (KO-Zertifikate) ist die HANDELSZEIT
# (Boerse), NICHT der Firmensitz. Ohne Suffix = Handel auf US-Boerse (NYSE/
# NASDAQ/OTC) — das gilt genauso fuer originaer US-amerikanische Titel wie
# fuer ADRs nicht-amerikanischer Konzerne (SAP, ASML, RIO, NVO, ...), die
# selbst waehrend US-Handelszeiten gehandelt werden. Nur Titel mit explizitem
# Heimatboersen-Suffix handeln tatsaechlich ausserhalb US-Handelszeiten.
_NON_US_EXCHANGE_SUFFIXES = {
    ".DE": "DE", ".PA": "FR", ".AS": "NL", ".MI": "IT",
    ".SW": "CH", ".L": "UK", ".CO": "DK", ".ST": "SE", ".AX": "AU",
}


def _derive_home_market(ticker: str) -> str:
    """Leitet die Handelsboerse aus dem Ticker-Suffix ab.
    Rueckgabe z.B. 'US', 'DE', 'UK' — siehe _NON_US_EXCHANGE_SUFFIXES.
    Standardfall (kein bekannter Suffix) = 'US' (NYSE/NASDAQ/OTC), da das
    UIQ-Ticker-Universum (EU_ADR_TICKERS, INTL_TIER1 etc.) ueberwiegend aus
    US-gelisteten ADRs bzw. originaer US-amerikanischen Titeln besteht."""
    for suffix, market in _NON_US_EXCHANGE_SUFFIXES.items():
        if ticker.endswith(suffix):
            return market
    return "US"


def _last_row_diag(hist_df):
    """D26-Diagnose (v5.48.0, rein beobachtend, aendert nichts an hist_df).
    Rueckgabe (incomplete, last_close_date):
      incomplete      True, wenn Close der LETZTEN Zeile NaN ist (yfinance-Zeile mit Datum/Volumen,
                      aber ohne Kurse); False sonst; None, wenn nicht bestimmbar.
      last_close_date 'YYYY-MM-DD' der letzten Zeile mit gueltigem Close; None, wenn nicht bestimmbar.
    Praeziser als `_bars_raw - bars >= 1`: das zaehlt auch NaN-Zeilen mitten in der Historie.
    Jede Ausnahme -> (None, None); die Diagnose darf nie einen Ticker oder Lauf verhindern."""
    try:
        if hist_df is None or len(hist_df) == 0:
            return None, None
        col = None
        if "Close" in hist_df.columns:
            col = hist_df["Close"]
        else:
            for c in hist_df.columns:
                if (c[0] if isinstance(c, tuple) else str(c)) == "Close":
                    col = hist_df[c]
                    break
        if col is None:
            return None, None
        if hasattr(col, "columns"):          # MultiIndex-Rest: erste Close-Spalte
            col = col.iloc[:, 0]
        last = col.iloc[-1]
        incomplete = bool(last != last)       # NaN-Test ohne pandas-Import
        valid = col.dropna()
        last_close_date = valid.index[-1].strftime("%Y-%m-%d") if len(valid) > 0 else None
        return incomplete, last_close_date
    except Exception:
        return None, None


def process_ticker(ticker, hist_df):
    """Berechnet alle Indikatoren für einen Ticker."""
    try:
        if hist_df is None or len(hist_df) < 30:
            return {"sym": ticker, "error": "insufficient_data", "bars": len(hist_df) if hist_df is not None else 0}

        # Spalten robust extrahieren (auch bei MultiIndex)
        def get_col(df, col):
            # Fix: MultiIndex-Columns (yfinance gibt manchmal ('Close','AAPL') zurück)
            if col in df.columns:
                vals = list(df[col].dropna())
                return vals
            # MultiIndex: suche Spalte die mit col beginnt
            for c in df.columns:
                cname = c[0] if isinstance(c, tuple) else str(c)
                if cname == col:
                    return list(df[c].dropna())
            # Fallback: jede Spalte die den Namen enthält
            for c in df.columns:
                if col in str(c):
                    return list(df[c].dropna())
            return []

        closes  = get_col(hist_df, "Close")
        highs   = get_col(hist_df, "High")
        lows    = get_col(hist_df, "Low")
        vol_col = "Volume"
        volumes = list(hist_df[vol_col].fillna(0)) if vol_col in hist_df.columns else [0]*len(closes)

        if len(closes) < 30:
            return {"sym": ticker, "error": "insufficient_data", "bars": len(closes)}

        price   = round(closes[-1], 4)
        ema20v  = ema(closes, 20)[-1] if len(closes) >= 20 else None
        ema50v  = ema(closes, 50)[-1]
        ema200_series = ema(closes, 200) if len(closes) >= 200 else []
        ema200v = ema200_series[-1] if ema200_series else None
        sma150v = sma(closes, 150)[-1] if len(closes) >= 150 else None
        # Minervini-Kriterium: 200-Tage-MA seit ≥1 Monat (≈20 Handelstage) steigend
        # (Pareto-Ergänzung 11.07.2026 — vorher nur Snapshot-Vergleich, keine Steigung)
        ema200_slope_up = None
        if len(ema200_series) >= 21:
            ema200_slope_up = ema200_series[-1] > ema200_series[-21]
        atrv    = calc_atr(highs, lows, closes)
        rsiv    = calc_rsi(closes)
        macd_val, macd_sig, macd_hist = calc_macd(closes)
        obv_tr  = calc_obv_trend(closes, volumes)
        bbpos   = calc_bb(closes)
        overh   = calc_overheat(closes, highs, lows, ema200v, atrv)
        # ── VCP Detection (Sprint 1+2, Preis-Struktur + Volumen, 22.07.2026) ──
        ema150v_for_vcp = sma150v  # sma150 als Trend-Proxy verwendet (bereits berechnet)
        vcp = calc_vcp(closes, highs, lows, ema150=ema150v_for_vcp, volumes=volumes)
        # DIAGNOSE (07.09.2026, Axel-Fund — VOD/GLEN.L/VLO zeigten im Live-Prompt
        # "VCP-Felder nicht verfuegbar", obwohl eine unabhaengige Reproduktion von
        # calc_vcp() mit denselben Daten/Parametern vcpDetected=True lieferte.
        # Diese Log-Zeile zeigt den tatsaechlich im GHA-Lauf berechneten Wert fuer
        # eine kleine Stichprobe bekannter Ticker — ersetzt Vermutungen durch einen
        # direkten Beleg. Kann nach Diagnose-Abschluss wieder entfernt werden.
        if ticker in ("VOD", "GLEN.L", "VLO"):
            log.info(f"  [VCP-DIAG] {ticker}: vcp={vcp}")
        regime, p_bull2bear, bull_pct, warn_level = calc_markov(closes)

        # ── KSI: Kinetic Slippage Index (HPotter, 12.07.2026) ────────────────
        ksi_val, ksi_sig_val, ksi_spike, ksi_ratio = calc_ksi(closes, highs, lows, volumes)

        # ── ICS Trend (ST-EP06, 12.07.2026) ──────────────────────────────────
        opens_col = get_col(hist_df, "Open")
        _ics = calc_ics_trend(closes, highs, lows, opens_col)

        # ── Stop Loss Clustering — Daily-Extrakt (Kioseff, 12.07.2026) ───────
        # Vereinfachtes Modell 1: letzten 5 Swing-Hochs/-Tiefs als Stop-Cluster
        # Kaufstops liegen unterhalb von Swing-Tiefs (SL-Short-Positionen)
        # Verkaufstops liegen oberhalb von Swing-Hochs (SL-Long-Positionen)
        _buy_stop_pct = _sell_stop_pct = None
        try:
            _atr_v = atrv if atrv else 0.01 * price
            if len(highs) >= 20 and len(lows) >= 20:
                # Letzte 5 Swing-Hochs: lokale Maxima (höher als Nachbarn)
                _swing_hi = []
                for _si in range(2, len(highs) - 2):
                    if (highs[_si] > highs[_si-1] and highs[_si] > highs[_si-2] and
                        highs[_si] > highs[_si+1] and highs[_si] > highs[_si+2]):
                        _swing_hi.append(highs[_si] + _atr_v * 0.25)
                # Letzte 5 Swing-Tiefs
                _swing_lo = []
                for _si in range(2, len(lows) - 2):
                    if (lows[_si] < lows[_si-1] and lows[_si] < lows[_si-2] and
                        lows[_si] < lows[_si+1] and lows[_si] < lows[_si+2]):
                        _swing_lo.append(lows[_si] - _atr_v * 0.25)
                # Nächster Verkaufsstopp ÜBER dem Kurs
                _above = [h for h in _swing_hi if h > price]
                if _above:
                    _nearest_sell = min(_above)
                    _sell_stop_pct = round((_nearest_sell / price - 1) * 100, 2)
                # Nächster Kaufstopp UNTER dem Kurs
                _below = [l for l in _swing_lo if l < price]
                if _below:
                    _nearest_buy = max(_below)
                    _buy_stop_pct = round((_nearest_buy / price - 1) * 100, 2)
        except Exception:
            pass

        # 52-Wochen High/Low
        w52_closes = closes[-252:] if len(closes) >= 252 else closes
        high52 = round(max(w52_closes), 4)
        low52  = round(min(w52_closes), 4)
        pct_from_high52 = round((price / high52 - 1) * 100, 2) if high52 else None

        # Buy Point Nähe
        dist_50  = round((price / ema50v - 1) * 100, 2) if ema50v else None
        dist_200 = round((price / ema200v - 1) * 100, 2) if ema200v else None

        # Volumen
        avg_vol20 = sum(volumes[-20:]) / 20 if len(volumes) >= 20 else None
        vol_ratio = round(volumes[-1] / avg_vol20, 2) if avg_vol20 and avg_vol20 > 0 else None

        # Bull-Signale (0-3)
        bull_signals = 0
        if ema50v and price > ema50v:      bull_signals += 1
        if macd_hist is not None and macd_hist > 0: bull_signals += 1
        if obv_tr is not None and obv_tr > 0:       bull_signals += 1

        comp_score, grade = calc_composite_score(
            price, ema50v, ema200v, macd_hist,
            obv_tr, overh, p_bull2bear, rsiv
        )

        # ── Pattern/Entry-Engine (10.07.2026, Pine-Script-Review) ────────────
        # VCP/Pocket-Pivot/Darvas-Mustererkennung + Entry-Timing. Braucht volle
        # Serien (nicht nur Punktwerte) — zusätzliche EMA/SMA-Berechnungen sind
        # billig (O(n) auf ~500 Bars), lohnt sich ggü. dem Analysewert.
        pattern_entry = None
        if _PATTERN_ENGINE_AVAILABLE:
            try:
                ema9_series   = ema(closes, 9)
                ema21_series  = ema(closes, 21)
                sma50_series  = sma(closes, 50)
                sma150_series = sma(closes, 150)
                sma200_series = sma(closes, 200)
                # score_entry_timing() nutzt RSI nur als Punktwert (kein Zeitreihen-
                # Vergleich intern) — gepolsterte Liste reicht, kein neuer RSI-Serien-
                # Rechner nötig.
                rsi_padded = [None] * (len(closes) - 1) + [rsiv]

                pattern_result = score_pattern_setup(
                    closes, highs, lows, volumes,
                    ema21_series, sma50_series, sma150_series, sma200_series,
                )
                entry_result = score_entry_timing(
                    closes, highs, lows, volumes,
                    ema9_series, ema21_series, sma50_series, sma150_series, sma200_series,
                    rsi_padded,
                )
                pattern_entry = {"pattern": pattern_result, "entry": entry_result}
            except Exception as _pe_err:
                pattern_entry = {"pattern": {"ok": False, "reason": str(_pe_err)[:200]},
                                  "entry":   {"ok": False, "reason": str(_pe_err)[:200]}}

        _d26_incomplete, _d26_last_close = _last_row_diag(hist_df)   # v5.48.0, nur beobachtend

        result = {
            "sym":           ticker,
            "price":         price,
            "ema50":         round(ema50v, 4) if ema50v else None,
            "ema200":        round(ema200v, 4) if ema200v else None,
            "sma150":        round(sma150v, 4) if sma150v else None,
            "ema200SlopeUp": ema200_slope_up,
            "vcpDetected":     vcp["vcpDetected"] if vcp else False,
            "vcpContractions": vcp["vcpContractions"] if vcp else 0,
            "vcpLastPct":      vcp["vcpLastPct"] if vcp else None,
            "vcpAvgPrevPct":   vcp["vcpAvgPrevPct"] if vcp else None,
            "vcpVolContraction":vcp["vcpVolContraction"] if vcp else None,  # NEU (22.07.2026)
            "vcpBreakoutVol":   vcp["vcpBreakoutVol"] if vcp else None,    # NEU (22.07.2026)
            "tightnessPct":     vcp["tightnessPct"]   if vcp else None,    # NEU (23.07.2026) 5T-Range/Kurs% (<3%=Tight)
            "patternEntry":  pattern_entry,
            "atr":           atrv,
            "rsi":           rsiv,
            "macdHist":      macd_hist,
            "macdLine":      round(macd_val, 4) if macd_val is not None else None,   # NEU: MACD-Linie
            "macdSignal":    round(macd_sig, 4) if macd_sig is not None else None,   # NEU: Signal-Linie
            "obvTrend":      round(obv_tr, 3) if obv_tr is not None else None,
            "bbPos":         bbpos,
            "overheat":      overh,
            "regime":        regime,
            "pBull2Bear":    p_bull2bear,
            "bullPct":       bull_pct,
            "warnLevel":    warn_level,       # Markov v4: 0=OK, 1=Leicht, 2=Mittel, 3=Kritisch
            "ksi":          ksi_val,          # Kinetic Slippage Index (Effizienz-Indikator)
            "ksiSignal":    ksi_sig_val,      # KSI Signal-Linie (EMA9)
            "ksiSpike":     ksi_spike,        # KSI > Signal (strikte Kreuzung, letzter non-zero Bar)
            "ksiRatio":     ksi_ratio,        # KSI/Signal — dimensionslos, tickerübergreifend vergleichbar
            # ── ICS Trend (ST-EP06) ─────────────────────────────────────────
            "icsDirection":  _ics.get("icsDirection"),    # -1=Bear 0=Flat 1=Bull
            "icsAngle":      _ics.get("icsAngle"),        # ICS-Winkel in Grad
            "icsConsensus":  _ics.get("icsConsensus"),    # 0-6 Skalen einig
            "icsConsBull":   _ics.get("icsConsensusBull"),
            "icsConsBear":   _ics.get("icsConsensusBear"),
            "icsChUpper":    _ics.get("icsChUpper"),      # Obere Kanalline
            "icsChLower":    _ics.get("icsChLower"),      # Untere Kanalline
            "icsBoState":    _ics.get("icsBoState"),      # INSIDE/BO_UP/BO_DN
            "icsChannelPos": _ics.get("icsChannelPos"),  # 0-100% Position im Kanal
            # ── Stop Loss Clustering (Daily-Extrakt) ──────────────────────────
            "nearestSellStopPct": _sell_stop_pct,  # % bis nächster Verkaufsstopp (positiv)
            "nearestBuyStopPct":  _buy_stop_pct,   # % bis nächster Kaufstopp (negativ)
            "bullSignals":   bull_signals,
            "score":         comp_score,
            "grade":         grade,
            "high52":        high52,
            "low52":         low52,
            "pctFromHigh52": pct_from_high52,
            "dist50":        dist_50,
            "dist200":       dist_200,
            "volRatio":      vol_ratio,
            "avgVol20":      round(avg_vol20) if avg_vol20 else None,  # NEU (21.07.2026): Absolutvolumen-Filter
            "bars":          len(closes),
            "_bars_raw":     len(hist_df) if hist_df is not None else 0,
            # D26-Diagnose (v5.48.0, rein beobachtend; beeinflusst keine Berechnung):
            "_lastRowIncomplete": _d26_incomplete,
            "_lastCloseDate":     _d26_last_close,
            "hvp":           calc_hv_percentile(closes),
            "hv10":          calc_hv_percentile(closes, window=10, lookback=90),
            "updated":       datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            # NEU (13.09.2026, Claude+Axel): "updated" oben ist bewusst der
            # Verarbeitungszeitpunkt und bleibt UNVERAENDERT — index.html
            # nutzt ihn fuer die kvAge-Stunden-Berechnung (Date.now()-updated)
            # und die "Stand: DD.MM"-Anzeige, beides live genutzt, daher hier
            # nicht anfassen. Fuer eine echte Datenstand-Pruefung (s.
            # validate_data_freshness()) braucht es stattdessen das
            # tatsaechliche Datum der letzten Kerze aus hist_df — daher
            # separates, rein backend-internes Feld:
            "_dataAsOf":     (hist_df.index[-1].strftime("%Y-%m-%d")
                               if hist_df is not None and len(hist_df) > 0 else None),
            # NEU (01.07.2026): Squeeze-Risiko direkt in process_ticker berechnet,
            # wo hist_df verfügbar ist — Gemini-Blueprint: direktionaler Volumen-
            # Check (Spike an grünem Tag) ist präziser als nicht-direktionales
            # volRatio-Proxy aus dem früheren calc_squeeze_risk(r)-Ansatz.
            "squeezeRisk":   _calc_squeeze_risk_df(closes, volumes, hvp=calc_hv_percentile(closes), rsi=rsiv),
            # ── TVA Indicators: ADX + DI + Efficiency Ratio + Regime + Chop (August 2026) ──
            # compute_tva_indicators() nutzt hist_df direkt — kein Extra-Fetch nötig
            # Felder: adx, diPlus, diMinus, efficiencyRatio, tvaRegime, tvaRegimeConf, chopIndex, chopLabel
            **(_tva if (_tva := compute_tva_indicators(hist_df) if hist_df is not None and len(hist_df) >= 35 else {}) else
               {"adx": None, "diPlus": None, "diMinus": None, "efficiencyRatio": None,
                "tvaRegime": None, "tvaRegimeConf": None, "chopIndex": None, "chopLabel": None}),
            # Sektor-Tags (automatisch aus SECTOR_WATCHLISTS invertiert — nie manuell editieren)
            "sectors":       TICKER_SECTOR_TAG.get(ticker, []),
            # NEU (14.09.2026, UIQ Spec v1.2 §3): Version der SECTOR_WATCHLISTS-
            # Kategorisierung zum Zeitpunkt dieses Laufs — s. Kommentar bei
            # SECTOR_WATCHLISTS_VERSION oben.
            "sectorTagVersion": SECTOR_WATCHLISTS_VERSION,
            # Handelsboerse/-zeit, aus Ticker-Suffix abgeleitet (04.09.2026, KO-5-Fix,
            # s. Changelog-Kommentar am Dateianfang) — NICHT manuell editieren.
            "homeMarket":    _derive_home_market(ticker),
        }

        # ── Earnings Calendar (August 2026) ──────────────────────────────────
        # Platzhalter — Berechnung erfolgt NACH fetch_batch in main()
        # (separater Batch-Call vermeidet 700+ einzelne yf.Ticker()-Requests)
        result["earningsDate"]   = None
        result["earningsDTE"]    = None
        result["earningsEPS"]    = None
        result["earningsRevEst"] = None
        result["earningsStatus"] = "NOT_QUERIED"  # v5.47.0: Platzhalter bis zur Abfrage (D16)

        # Fibonacci-Screening-Modul v1.0 (Gemini-Blueprint) — direkt anhängen
        result.update(calc_fibonacci_levels(result))

        # ── RS-Rating Stufe 1: Rohwert (Stufe 2 = Perzentil-Ranking in main()) ─────────────
        # IBD-Annaeherung: gewichtete 12M-Performance, Quartals-Scheiben.
        # Formel: 0.4x3M + 0.2x6M + 0.2x9M + 0.2x12M  (aktuelles Quartal 2x gewichtet)
        perf_3m = perf_6m = perf_9m = perf_12m = None
        if len(closes) >= 63:
            perf_3m  = (closes[-1] / closes[-63]  - 1) * 100
        if len(closes) >= 126:
            perf_6m  = (closes[-1] / closes[-126] - 1) * 100
        if len(closes) >= 189:
            perf_9m  = (closes[-1] / closes[-189] - 1) * 100
        if len(closes) >= 252:
            perf_12m = (closes[-1] / closes[-252] - 1) * 100
        # Rohwert nur wenn mindestens 6M-Daten vorhanden (sonst Ranking verzerrt)
        perf_rs_raw = None
        if perf_6m is not None:
            weights = [(0.4, perf_3m), (0.2, perf_6m), (0.2, perf_9m), (0.2, perf_12m)]
            wsum = wdiv = 0.0
            for w, v in weights:
                if v is not None:
                    wsum += w * v
                    wdiv += w
            perf_rs_raw = round(wsum / wdiv, 4) if wdiv > 0 else None
        result["perfRsRaw"]  = perf_rs_raw
        result["perf3m"]     = round(perf_3m,  2) if perf_3m  is not None else None
        result["perf6m"]     = round(perf_6m,  2) if perf_6m  is not None else None
        result["perf12m"]    = round(perf_12m, 2) if perf_12m is not None else None
        result["rsRating"]   = None   # wird in main() Stufe 2 befuellt

        # ── RS-Rank Score (IOS Konzept-Integration, August 2026) ────────────
        # Berechnung erfolgt in main() nach fetch_batch, wenn SPY/IWM hist_data verfügbar.
        # Hier Platzhalter damit KV-Schema konsistent bleibt.
        result["rsScore"]     = None   # 0-100, kombiniert SPY+IWM Benchmark
        result["rsScoreSpy"]  = None   # 0-100 vs. SPY
        result["rsScoreIwm"]  = None   # 0-100 vs. IWM
        result["rsNewHigh"]   = None   # bool: RS-Line auf 63T-Hoch
        result["rsGrade"]     = None   # A+/A/B.../F

        # ── Anchored VWAP (Zeiierman-Konzept, August 2026) ──────────────────────
        # Berechnung in process_ticker direkt (hist_df verfügbar).
        # ETF/Krypto-Filter: AVWAP ist für Einzel-Aktien konzipiert —
        # ETF-NAV hat keinen institutionellen Anker; Krypto zu volatil.
        _AVWAP_SKIP_SET = set(SECTOR_ETFS + CRYPTO_TICKERS)
        _is_etf_or_crypto = (
            ticker in _AVWAP_SKIP_SET or
            ticker.endswith("-USD")
        )
        if hist_df is not None and len(hist_df) >= 20 and not _is_etf_or_crypto:
            _avwap = compute_anchored_vwap(hist_df, apt=20)
        else:
            _avwap = {"avwap": None, "avwapAnchorDate": None,
                      "avwapAnchorPrice": None, "distToAvwapPct": None,
                      "avwapAbove": None, "avwapSlope": None}
        result["avwap"]             = _avwap.get("avwap")
        result["avwapAnchorDate"]   = _avwap.get("avwapAnchorDate")
        result["avwapAnchorPrice"]  = _avwap.get("avwapAnchorPrice")
        result["distToAvwapPct"]    = _avwap.get("distToAvwapPct")
        result["avwapAbove"]        = _avwap.get("avwapAbove")
        result["avwapSlope"]        = _avwap.get("avwapSlope")

        # ── TVA f_stdTrendScore (Sprint A, August 2026) ──────────────────────
        # Berechnung nach AVWAP (distToAvwapPct verfügbar) und TVA-Indikatoren (adx).
        # EMA20 lokal berechnet (ema20v), ADX aus compute_tva_indicators (_tva).
        _adx_for_ts = result.get("adx")
        result["trendScore"] = calc_std_trend_score(
            price, ema20v, ema50v, ema200v, rsiv, _adx_for_ts
        )

        # ── TVA f_confluenceScore (Sprint A, August 2026) ─────────────────────
        # Aggregiert 5 Signalschichten: Trend, Momentum, Volumen, AVWAP, OB.
        # Reihenfolge: nach OB-Feldern berechnen (obBullDistPct bereits in result).
        result["confluenceScore"] = None  # Platzhalter — befüllt nach OB-Block unten

        # ── Order Blocks (Hybrid OB-Detector, August 2026) ───────────────────
        # ETF/Krypto-Filter wie bei AVWAP: OBs nur für Einzel-Aktien sinnvoll
        if hist_df is not None and len(hist_df) >= 30 and not _is_etf_or_crypto:
            _ob = compute_orderblocks(hist_df, lookback=252,
                                      min_body_atr=0.3, top_n=3)
        else:
            _ob = {"obBullBest": None, "obBearBest": None,
                   "obBullCount": 0,  "obBearCount": 0}
        _obb = _ob.get("obBullBest") or {}
        _obbe= _ob.get("obBearBest") or {}
        result["obBullHigh"]    = _obb.get("high")
        result["obBullLow"]     = _obb.get("low")
        result["obBullDate"]    = _obb.get("date")
        result["obBullScore"]   = _obb.get("qualityScore")
        result["obBullDistPct"] = _obb.get("distPct")
        result["obBullMitPct"]  = _obb.get("mitPct")
        result["obBullVolPct"]  = _obb.get("bullVolPct")
        result["obBearHigh"]    = _obbe.get("high")
        result["obBearLow"]     = _obbe.get("low")
        result["obBearDate"]    = _obbe.get("date")
        result["obBearScore"]   = _obbe.get("qualityScore")
        result["obBearDistPct"] = _obbe.get("distPct")
        result["obBearMitPct"]  = _obbe.get("mitPct")
        result["obBearVolPct"]  = _obbe.get("bearVolPct")
        result["obBullCount"]   = _ob.get("obBullCount", 0)
        result["obBearCount"]   = _ob.get("obBearCount", 0)

        # ── TVA f_confluenceScore — finale Berechnung nach OB-Block ──────────
        # Alle 5 Faktoren (inkl. obBullDistPct + distToAvwapPct) jetzt verfügbar.
        result["confluenceScore"] = calc_confluence_score(result)

        # ── Breadth-Oszillator: Advance-Flag (27.07.2026, SUITE.md Backlog #12) ──
        # True = heute höher als gestern, False = tiefer, None = Daten fehlen
        result["advance"] = (
            closes[-1] > closes[-2]
            if len(closes) >= 2 and closes[-2] > 0
            else None
        )

        # ── Rohdaten-Cache für Sprint B Layer (reg_vp + cluster) ─────────────
        # Werden nach Layer-Aufruf via .pop() entfernt — nicht in KV geschrieben.
        result["_closes"]    = closes
        result["_highs"]     = highs
        result["_lows"]      = lows
        result["_volumes"]   = volumes
        result["_closes_cl"] = closes
        result["_highs_cl"]  = highs
        result["_lows_cl"]   = lows
        result["_volumes_cl"] = volumes

        return result
    except Exception as e:
        return {"sym": ticker, "error": str(e)}

# ── MARKT-DATEN LADEN ─────────────────────────────────────────────────────────

def fetch_batch(tickers, period="1y", max_workers=12):
    """Lädt OHLCV-Daten für alle Ticker parallel via yfinance."""
    log.info(f"Lade {len(tickers)} Ticker (parallel, {max_workers} Threads)...")
    results = {}

    # DEADLOCK-FIX: datetime Import AUSSERHALB fetch_one berechnen
    # from datetime inside nested function × 716 Threads = Python Import-Lock Deadlock!
    from datetime import datetime as _dt, timedelta as _td
    _end_s   = _dt.now().strftime("%Y-%m-%d")
    _start_s = (_dt.now() - _td(days=730)).strftime("%Y-%m-%d")
    # v5.52.0 (#144, rein beobachtend): tatsaechlich gebildetes Abfragefenster dieses Aufrufs.
    log.info(f"[ABRUF-FENSTER] start={_start_s} end={_end_s} n={len(tickers)} threads={max_workers}")

    # v5.52.0 (#144): Audit des SPY-Abrufwegs. Beide Hilfsfunktionen fangen jeden eigenen Fehler
    # ab, damit die Diagnose den Abruf (Versuchsfolge, Rueckgabe) nie beeinflussen kann.
    def _audit_versuch(audit, versuch, df=None, ergebnis=None, fehler=None):
        if audit is None:
            return
        try:
            eintrag = {"versuch": versuch,
                       "zeilen": None if df is None else int(len(df)),
                       "ergebnis": ergebnis}
            if fehler is not None:
                eintrag["fehlerart"] = type(fehler).__name__
            audit.append(eintrag)
        except Exception:
            pass

    def _audit_schreiben(audit, ticker, ausgewaehlt=None, df=None):
        if audit is None:
            return
        try:
            zeile = {"event": "SPY_FETCH_AUDIT", "symbol": ticker,
                     "start": _start_s, "end": _end_s, "schwelle": 20,
                     "versuche": audit,
                     "ausgewaehlt": ausgewaehlt,
                     "zeilen_ausgewaehlt": None if df is None else int(len(df)),
                     "grund": "zeilen>=schwelle" if ausgewaehlt else "kein_versuch_ueber_schwelle",
                     "status": "erfolg" if ausgewaehlt else "fehlgeschlagen"}
            log.info("[ABRUF-SPY] " + json.dumps(zeile, ensure_ascii=False, separators=(",", ":")))
        except Exception:
            pass

    def fetch_one(ticker):
        # start/end aus äusserem Scope (kein Import-Lock-Problem)
        start_s, end_s = _start_s, _end_s
        _audit = [] if ticker == "SPY" else None   # v5.52.0: nur Referenzsymbol SPY

        for attempt, kwargs in [
            ("2y_explicit", {"start": start_s, "end": end_s}),
            ("1y_fallback", {"period": "1y"}),
            ("6mo_fallback", {"period": "6mo"}),
        ]:
            df = None   # v5.52.0: je Versuch neu, damit das Audit nie eine Tabelle eines frueheren Versuchs meldet
            try:
                df = yf.download(ticker, interval="1d",
                                 auto_adjust=True, progress=False, threads=False,
                                 **kwargs)
                if df is not None and len(df) >= 20:
                    if hasattr(df.columns, 'levels'):
                        df.columns = df.columns.get_level_values(0)
                    _audit_versuch(_audit, attempt, df, "angenommen")
                    _audit_schreiben(_audit, ticker, attempt, df)
                    return ticker, df
                _audit_versuch(_audit, attempt, df,
                               "keine_daten" if df is None else "unter_schwelle")
            except Exception as e:
                log.warning(f"  {ticker} ({attempt}): {e}")
                # v5.52.0: df ist None bei Ausnahme in yf.download, sonst die gelieferte Tabelle
                _audit_versuch(_audit, attempt, df, "ausnahme", e)
        _audit_schreiben(_audit, ticker)
        return ticker, None

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_one, t): t for t in tickers}
        done = 0
        for future in as_completed(futures):
            ticker, df = future.result()
            results[ticker] = df
            done += 1
            if done % 25 == 0:
                print(f"[PROGRESS] {done}/{len(tickers)} Ticker geladen...", flush=True)
                log.info(f"  {done}/{len(tickers)} geladen...")

    return results

# ── EXTERNE DATENQUELLEN ──────────────────────────────────────────────────────

def fetch_dix_gex() -> dict:
    """DIX/GEX von squeezemetrics (SPY-marktweit, taeglich).

    PRIORITAET GETAUSCHT (14.08.2026): squeezemetrics wurde am 09.07.2026
    (v4.8) faelschlich als "historisch, meist 403" eingestuft und deshalb
    hinter FlashAlpha zurueckgestellt. Stability-Check 10.-13.08.2026
    (s. docs/GEX-SCHEMA.md v0.6, data/datasource_stability/log.jsonl):
    16/16 Requests HTTP 200, 100% Erfolgsquote, kostenlos, kein Auth.
    Liefert ECHTES SPY-marktweites DIX+GEX (Squeezemetrics-Originalmethodik).

    NEU (17.08.2026, Axel-Deep-Debug-Anfrage — DIX/GEX-Bulk-Historie-Neben-
    fund, urspruenglich aus REGIME-BACKTEST-VALIDIERUNG.md, 16.08.2026 noch
    unverifiziert): Live-verifiziert per Browser-Fetch — DIX.csv liefert
    NICHT nur die aktuellste Zeile, sondern die VOLLE taegliche Historie
    seit 2011-05-02 (3846 Zeilen, Stand 17.08.2026), komplett kostenlos.
    Bisher wurde ausschliesslich die letzte Zeile genutzt (dix/gex "heute").
    Jetzt zusaetzlich: die letzten HISTORY_DAYS Handelstage als "history"-
    Feld im Rueckgabewert, fuer clientseitigen Backfill der lokalen Z-Score-
    Historie (KoMarketState._history.gex/.dix, s. ko-market-state.js) —
    vorher musste diese Historie erst ueber mehrere Tage/Wochen Live-Betrieb
    akkumuliert werden (Symptom: "DIX Z-Score n/v - keine Historie" am
    17.08.2026 nach dem Wochenende, s. UEBERGABE-Protokoll).

    Primaer:  squeezemetrics.com (DIX + GEX, SPY-Aggregat, kostenlos, stabil).
    Sekundaer (bewusst erhalten, s.u.): FlashAlpha API (lab.flashalpha.com) —
    liefert Werte, die squeezemetrics NICHT hat: gamma_flip, call_wall,
    put_wall (echte Optionsketten-basierte Gamma-Levels statt nur ein
    DIX/GEX-Aggregatwert). Free-Tier kann aber nur Einzeltitel (AAPL-Test,
    kein SPY/QQQ) — Basic-Tier (SPY/QQQ + alle Exposure-Endpoints) bisher
    NICHT aktiviert. Bis zur Aktivierung liefert dieser Pfad praktisch keine
    marktweit nutzbaren Daten, bleibt aber im Code fuer die spaetere
    Basic-Tier-Option.

    Endpoint (FlashAlpha v1): GET /v1/exposure/gex/{ticker}?expiration=YYYY-MM-DD
    Auth: X-Api-Key Header
    """
    import os

    # Anzahl Handelstage fuer den History-Backfill — deckt sich mit dem
    # Cap in KoMarketState.addDataPoint() (Client, max 60 Punkte je Serie).
    HISTORY_DAYS = 60

    # ── PRIMAER: squeezemetrics (SPY-marktweit, DIX+GEX) ──────────────────
    try:
        url = "https://squeezemetrics.com/monitor/static/DIX.csv"
        r = requests.get(url, timeout=10, headers={"User-Agent": "curl/8.5.0"})
        if r.status_code == 200 and len(r.text) > 100:
            lines = r.text.strip().splitlines()
            headers = lines[0].lower().strip().split(",")
            last    = lines[-1].strip().split(",")
            row     = dict(zip(headers, last))
            dix_val = float(row.get("dix", 0)) * 100
            gex_val = float(row.get("gex", 0))
            log.info(f"  DIX (squeezemetrics): {dix_val:.1f}% | GEX: {gex_val/1e9:.2f} Mrd")

            # ── History-Backfill: letzte HISTORY_DAYS Zeilen parsen ─────────
            hist_dates, hist_dix, hist_gex = [], [], []
            for hl in lines[1:][-HISTORY_DAYS:]:
                parts = hl.strip().split(",")
                if len(parts) < 4:
                    continue
                hrow = dict(zip(headers, parts))
                try:
                    h_dix = round(float(hrow.get("dix", 0)) * 100, 2)
                    h_gex = round(float(hrow.get("gex", 0)) / 1e9, 3)
                except (ValueError, TypeError):
                    continue
                hist_dates.append(hrow.get("date", ""))
                hist_dix.append(h_dix)
                hist_gex.append(h_gex)
            log.info(f"  DIX/GEX History-Backfill: {len(hist_dates)} Handelstage "
                     f"({hist_dates[0] if hist_dates else '?'} bis {hist_dates[-1] if hist_dates else '?'})")

            return {
                "dix":    round(dix_val, 2),
                "gex":    round(gex_val / 1e9, 3),
                "date":   row.get("date", ""),
                "source": "squeezemetrics",
                "proxy":  False,
                "history": {
                    "dates": hist_dates,
                    "dix":   hist_dix,
                    "gex":   hist_gex,
                    "n":     len(hist_dates),
                },
            }
        else:
            log.warning(f"  squeezemetrics unerwartete Antwort: HTTP {r.status_code}, {len(r.text)} Bytes")
    except Exception as e:
        log.warning(f"  squeezemetrics nicht verfuegbar: {e}")

  # ── SEKUNDAER: FlashAlpha (nur gamma_flip/call_wall/put_wall, kein
    #    marktweites DIX/GEX solange Basic-Tier nicht aktiviert) ──────────
    from datetime import date, timedelta
    fa_key = os.environ.get("FLASHALPHA_API_KEY", "")
    if fa_key:
        try:
            today = date.today()
            days_to_friday = (4 - today.weekday()) % 7
            if days_to_friday == 0:
                days_to_friday = 7
            next_friday = today + timedelta(days=days_to_friday)
            expiry = next_friday.strftime("%Y-%m-%d")

            test_ticker = "AAPL"
            url = f"https://lab.flashalpha.com/v1/exposure/gex/{test_ticker}"
            r = requests.get(url, headers={"X-Api-Key": fa_key},
                             params={"expiration": expiry}, timeout=15)
            remaining = r.headers.get("X-RateLimit-Remaining", "?")
            limit     = r.headers.get("X-RateLimit-Limit", "?")
            log.info(f"  FlashAlpha API: HTTP {r.status_code} | "
                     f"Quota: {remaining}/{limit} | Expiry: {expiry}")
            if r.status_code == 200:
                data = r.json()
                net_gex    = data.get("net_gex") or data.get("total_gex") or data.get("gex")
                gamma_flip = data.get("gamma_flip")
                call_wall  = data.get("call_wall")
                put_wall   = data.get("put_wall")
                regime_raw = data.get("regime", "")
                gex_regime = "POSITIVE" if (net_gex or 0) >= 0 else "NEGATIVE"
                log.info(f"  FlashAlpha GEX {test_ticker}: net_gex={net_gex}, "
                         f"flip={gamma_flip}, call_wall={call_wall}, put_wall={put_wall}")
                return {
                    "gex":             round(float(net_gex) / 1e9, 4) if net_gex else None,
                    "gamma_flip":      gamma_flip,
                    "call_wall":       call_wall,
                    "put_wall":        put_wall,
                    "gex_regime":      gex_regime,
                    "regime_raw":      regime_raw,
                    "ticker":          test_ticker,
                    "expiry":          expiry,
                    "quota_remaining": remaining,
                    "dix":             None,
                    "date":            today.isoformat(),
                    "source":          "flashalpha_free",
                    "proxy":           False,
                }
            elif r.status_code == 402:
                log.warning(f"  FlashAlpha: 402 — {test_ticker} erfordert höheres Tier")
            elif r.status_code == 429:
                retry_after = r.headers.get('Retry-After', '?')
                log.warning(f"  FlashAlpha: 429 Rate Limit — Retry-After: {retry_after}s")
            else:
                log.warning(f"  FlashAlpha: HTTP {r.status_code} — {r.text[:120]}")
        except Exception as e:
            log.warning(f"  FlashAlpha GEX nicht verfügbar: {e}")

    return None


def fetch_pcr_cboe():
    """Echter Put/Call Ratio von CBOE (tägliche CSV).
    Fallback: interner VIX-basierter PCR-Proxy (kein externer Call nötig).
    CBOE blockiert GitHub Actions IPs (HTTP 403) — Proxy greift automatisch.
    """
    try:
        url = "https://www.cboe.com/publish/scheduledtask/mktdata/datahouse/totalpc.csv"
        r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 200:
            lines = [l for l in r.text.strip().split("\n")
                     if l and not l.startswith('"DATE') and not l.startswith("DATE")]
            if lines:
                parts = lines[-1].split(",")
                pcr   = float(parts[4].strip().replace('"', ''))
                date  = parts[0].strip().replace('"', '')
                log.info(f"  PCR (CBOE): {pcr:.2f} | Datum: {date}")
                return {
                    "pcr":    round(pcr, 3),
                    "date":   date,
                    "signal": "ÜBERKAUFT" if pcr < 0.7 else "ÜBERVERKAUFT" if pcr > 1.0 else "NEUTRAL",
                    "source": "cboe",
                    "proxy":  False,
                }
        log.warning(f"  CBOE PCR HTTP {r.status_code} — nutze VIX-Proxy")
    except Exception as e:
        log.warning(f"  CBOE PCR nicht verfügbar: {e} — nutze VIX-Proxy")
    return None


def calc_pcr_proxy(vix_term: dict, mse_history: dict = None) -> dict:
    """Interner PCR-Proxy aus VIX-Termstruktur + VVIX (kein externer API-Call).

    Methodologie (bewährt, keine Halluzination):
    - VIX absolut:      >30 → Panik (PCR hoch), <15 → Gier (PCR niedrig)
    - VIX/VIX3M Ratio:  <0.85 = starkes Contango = wenig Put-Nachfrage (bullish)
                        >1.00 = Backwardation = hohe Put-Nachfrage (bearish)
    - VVIX (Vol of Vol): >100 = Put-Käufe nehmen zu → PCR-Aufschlag

    Ausgabe: dict mit pcr (0.5–1.4), signal, source='vix_proxy', proxy=True
    """
    vt     = vix_term or {}
    vix    = vt.get("vix",   20.0)
    vix3m  = vt.get("vix3m", 22.0)
    struct = vt.get("structure", "CONTANGO")

    # VVIX aus mse_history (letzter Wert)
    vvix = 90.0  # neutraler Default
    if mse_history:
        vvix_hist = mse_history.get("vvix") or []
        if vvix_hist:
            vvix = float(vvix_hist[-1]) if vvix_hist[-1] is not None else 90.0

    # ── Basis: VIX-Level (0.50 – 1.40) ────────────────────────────────────────
    if   vix >= 35:  pcr_base = 1.35
    elif vix >= 28:  pcr_base = 1.15
    elif vix >= 22:  pcr_base = 1.00
    elif vix >= 18:  pcr_base = 0.88
    elif vix >= 14:  pcr_base = 0.78
    else:            pcr_base = 0.68

    # ── Korrektur: VIX-Termstruktur ────────────────────────────────────────────
    ratio = vix / vix3m if vix3m > 0 else 1.0   # <1 = Contango (bullish)
    if   ratio < 0.82:  pcr_base -= 0.10   # starkes Contango → wenig Puts
    elif ratio < 0.90:  pcr_base -= 0.05   # normales Contango
    elif ratio > 1.00:  pcr_base += 0.12   # Backwardation → Put-Nachfrage hoch
    elif ratio > 0.95:  pcr_base += 0.05   # Übergang Contango→Backwardation

    # ── Korrektur: VVIX (Volatilität der Volatilität) ──────────────────────────
    if   vvix >= 120:  pcr_base += 0.12
    elif vvix >= 105:  pcr_base += 0.06
    elif vvix >= 95:   pcr_base += 0.02
    elif vvix <= 80:   pcr_base -= 0.05

    pcr = round(max(0.50, min(1.40, pcr_base)), 3)
    signal = "ÜBERKAUFT" if pcr < 0.7 else "ÜBERVERKAUFT" if pcr > 1.0 else "NEUTRAL"

    log.info(f"  PCR-Proxy (VIX={vix:.1f}, VIX3M={vix3m:.1f}, VVIX={vvix:.0f}, "
             f"Ratio={ratio:.3f}): PCR={pcr:.3f} → {signal}")
    return {
        "pcr":    pcr,
        "date":   "proxy",
        "signal": signal,
        "source": "vix_proxy",
        "proxy":  True,
        "components": {"vix": vix, "vix3m": vix3m, "vvix": round(vvix, 1),
                       "ratio": round(ratio, 3), "struct": struct},
    }


def fetch_fear_greed() -> dict:
    """
    CNN Fear & Greed Index (0-100).
    Fallback: eigener Proxy aus VIX + PCR + Momentum.
    """
    import urllib.request, json as _json
    try:
        url = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer":    "https://www.cnn.com/markets/fear-and-greed",
            "Accept":     "application/json, text/plain, */*",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            data = _json.loads(r.read())
        fg = data.get("fear_and_greed", {})
        score = fg.get("score")
        if score is not None:
            score = round(float(score))
            rating = fg.get("rating", "")
            prev   = round(float(fg.get("previous_close", score)))
            log.info(f"  Fear & Greed: {score} ({rating}) | prev: {prev}")
            return {
                "score":    score,
                "rating":   rating,
                "previous": prev,
                "source":   "CNN",
                "proxy":    False,
            }
    except Exception as e:
        log.warning(f"  CNN Fear & Greed nicht verfügbar: {e}")
    return None


def calc_fg_proxy(vix_term: dict, pcr_data: dict, sector_rs: dict) -> dict:
    """
    Eigener Fear & Greed Proxy wenn CNN API nicht verfügbar.
    Berechnet aus: VIX, PCR, Marktbreite (sector_rs).
    Skala: 0-100 (0=extreme Fear, 100=extreme Greed).
    """
    score = 50  # Neutral

    # VIX-Komponente (30 Punkte)
    vix = (vix_term or {}).get("vix", 20)
    if   vix < 13: score += 20   # Extreme Greed
    elif vix < 16: score += 12   # Greed
    elif vix < 20: score += 5    # leicht bullisch
    elif vix > 30: score -= 20   # Fear
    elif vix > 25: score -= 12   # Erhöhte Angst
    elif vix > 20: score -= 5    # leicht bärisch

    # VIX Termstruktur (10 Punkte)
    struct = (vix_term or {}).get("structure", "")
    if struct == "CONTANGO":    score += 5   # Normal = Greed
    elif struct == "BACKWARDATION": score -= 10  # Stress = Fear

    # PCR (20 Punkte)
    pcr = (pcr_data or {}).get("pcr", 0.9)
    if   pcr < 0.7:  score += 15   # Wenig Puts = Greed
    elif pcr < 0.85: score += 7
    elif pcr > 1.1:  score -= 15   # Viele Puts = Fear
    elif pcr > 0.95: score -= 7

    # Marktbreite via Sektor-RS (10 Punkte)
    if sector_rs:
        positive = sum(1 for v in sector_rs.values() if v.get("rs5", 0) > 0)
        total    = max(1, len(sector_rs))
        breadth_pct = positive / total * 100
        if   breadth_pct > 65: score += 8
        elif breadth_pct > 50: score += 3
        elif breadth_pct < 35: score -= 8
        elif breadth_pct < 50: score -= 3

    score = max(0, min(100, score))

    if   score >= 80: rating = "Extreme Greed"
    elif score >= 60: rating = "Greed"
    elif score >= 45: rating = "Neutral"
    elif score >= 25: rating = "Fear"
    else:             rating = "Extreme Fear"

    return {"score": score, "rating": rating, "source": "UIQ Proxy", "proxy": True}

def fetch_market_snapshot() -> dict:
    """Einheitlicher Markt-Preisschnappschuss für Single Source of Truth.

    Holt via yf.download() (funktioniert von GitHub Actions):
    - US-Indizes:     SPY, QQQ, IWM
    - Rohstoffe:      GC=F (Gold), SI=F (Silber), CL=F (Öl WTI), BZ=F (Brent), PA=F (Palladium)
    - Krypto:         BTC-USD, ETH-USD
    - EU-Indizes:     ^GDAXI (DAX), ^STOXX50E (EuroStoxx50), ^FTSE (FTSE100)
    - Anleihen/USD:   ^TNX (10J Treasury Yield), DX-Y.NYB (USD Index)

    Output landet in master["market"]["snapshot"] — wird im MB-Prompt als
    einzige Kursquelle verwendet. Frontend liest aus KV, kein Live-Fetch nötig.
    """
    SYMBOLS = {
        # US Indizes
        "spy":      ("SPY",        "S&P 500 ETF",         "index_us"),
        "qqq":      ("QQQ",        "Nasdaq 100 ETF",       "index_us"),
        "iwm":      ("IWM",        "Russell 2000 ETF",     "index_us"),
        # EU Indizes
        "dax":      ("^GDAXI",     "DAX 40",               "index_eu"),
        "stoxx50":  ("^STOXX50E",  "EuroStoxx 50",         "index_eu"),
        "ftse":     ("^FTSE",      "FTSE 100",             "index_eu"),
        # Rohstoffe
        "gold":     ("GC=F",       "Gold ($/oz)",          "commodity"),
        "silver":   ("SI=F",       "Silber ($/oz)",        "commodity"),
        "oil_wti":  ("CL=F",       "Öl WTI ($/bbl)",       "commodity"),
        "oil_brent":("BZ=F",       "Öl Brent ($/bbl)",     "commodity"),
        "copper":   ("HG=F",       "Kupfer ($/lb)",        "commodity"),
        "palladium":("PA=F",       "Palladium ($/oz)",     "commodity"),
        # Krypto
        "btc":      ("BTC-USD",    "Bitcoin (USD)",        "crypto"),
        "eth":      ("ETH-USD",    "Ethereum (USD)",       "crypto"),
        # Anleihen & Währungen
        "tnx":      ("^TNX",       "US 10J Treasury (%)",  "bond"),
        "usd_idx":  ("DX-Y.NYB",   "USD Index (DXY)",      "fx"),
        "eur_usd":  ("EURUSD=X",   "EUR/USD",              "fx"),
    }

    syms_yf = [v[0] for v in SYMBOLS.values()]
    snapshot = {}
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        log.info(f"  Lade Market Snapshot ({len(syms_yf)} Symbole)…")
        df = yf.download(syms_yf, period="5d", interval="1d",
                         auto_adjust=True, progress=False, threads=True)

        close = df["Close"] if "Close" in df.columns else df.xs("Close", axis=1, level=0)

        def _last_valid(series):
            """Letzten NICHT-NaN Wert einer Spalte finden (rückwärts).
            Nötig weil Yahoo für Aktien/ETFs/Indizes vor US-Marktöffnung oft
            eine leere 'heute'-Zeile anhängt (NaN), während 24/7-Märkte
            (Rohstoffe/Krypto/FX) immer frische Werte haben. Ohne diesen Fix
            fallen alle Equity-Symbole aus, wenn der Aggregator früh läuft
            (z.B. planmäßiger Cron 03:37 UTC, 8h vor NYSE-Open)."""
            for i in range(len(series) - 1, -1, -1):
                v = series.iloc[i]
                if v == v:  # NaN-Check (NaN != NaN)
                    return float(v), i
            return None, None

        ok_count = 0
        for key, (yf_sym, label, category) in SYMBOLS.items():
            try:
                if yf_sym not in close.columns:
                    raise KeyError(yf_sym)
                col = close[yf_sym]
                price, idx = _last_valid(col)
                if price is None or idx == 0:
                    raise ValueError("kein gültiger Wert oder keine Vorperiode")
                price_prev, _ = _last_valid(col.iloc[:idx])
                chg_pct = round((price / price_prev - 1) * 100, 2) if price_prev else None
                snapshot[key] = {
                    "sym":      yf_sym,
                    "label":    label,
                    "category": category,
                    "price":    round(price, 4),
                    "chg_pct":  chg_pct,
                    "ok":       True,
                }
                ok_count += 1
            except Exception:
                snapshot[key] = {"sym": yf_sym, "label": label,
                                  "category": category, "ok": False}

        log.info(f"  Market Snapshot: {ok_count}/{len(SYMBOLS)} Symbole geladen")

    except Exception as e:
        log.warning(f"  Market Snapshot Fehler: {e}")

    return {
        "data":         snapshot,
        "generated_at": generated_at,
        "ok_count":     sum(1 for v in snapshot.values() if v.get("ok")),
        "total":        len(SYMBOLS),
        "source":       "yfinance",
    }


def calc_macro_zscores(mse_history: dict, pcr: dict = None, vix_term: dict = None, vvix_skew_term: dict = None) -> dict:
    """Z-Scores + Perzentile für Makro-Parameter aus der MSE-History.

    Abstraktions-Schicht für Deep-Reasoning (Gemini-Empfehlung 09.07.2026):
    KI bekommt nicht "SKEW: 150" sondern "SKEW: 150 (Z=+1.6, 91. Perzentil, 252T)".
    Erst der historische Kontext macht aus einer Zahl eine Aussage.

    Berechnung: Z-Score = (aktuell - Mittelwert) / Stdabw über volle History.
    Perzentil: Midpoint-Methode ((below + equal/2) / n).
    """
    import statistics

    def _zscore(series):
        vals = [v for v in series if v is not None]
        if len(vals) < 20:
            return None
        cur = vals[-1]
        mean = statistics.mean(vals)
        stdev = statistics.stdev(vals)
        return round((cur - mean) / stdev, 2) if stdev > 0 else 0.0

    def _percentile(series):
        raw = [v for v in series if v is not None]
        if len(raw) < 20:
            return None
        cur = raw[-1]
        vals = sorted(raw)
        below = sum(1 for v in vals if v < cur)
        equal = sum(1 for v in vals if v == cur)
        return round((below + equal / 2) / len(vals) * 100)

    def _entry(series, label):
        vals = [v for v in series if v is not None]
        if len(vals) < 20:
            return {"label": label, "ok": False, "reason": f"nur {len(vals)} Werte"}
        return {
            "label":      label,
            "current":    vals[-1],
            "zscore":     _zscore(series),
            "percentile": _percentile(series),
            "min":        round(min(vals), 2),
            "max":        round(max(vals), 2),
            "mean":       round(statistics.mean(vals), 2),
            "n_days":     len(vals),
            "ok":         True,
        }

    result = {}
    hist = mse_history or {}

    result["vvix"]     = _entry(hist.get("vvix", []),     "VVIX (Vol of Vol)")
    result["skew"]     = _entry(hist.get("skew", []),     "CBOE SKEW (Tail-Risk)")
    result["vix"]      = _entry(hist.get("vix", []),      "VIX Spot")
    result["vixRatio"] = _entry(hist.get("vixRatio", []), "VIX3M/VIX Ratio (Contango)")

    # KANONISIERUNG (30.08.2026, Axel-Fund, Ergaenzung zum fetch_mse_history()-
    # Fix vom selben Tag): 'current' fuer VIX kam bisher ausschliesslich aus
    # vals[-1] der 4-Symbol-Intersection-Historie — schon EIN kurzfristig
    # unvollstaendiges Symbol (hier: ^VIX3M) konnte dieses Enddatum nach
    # hinten verschieben, ohne dass 'current' das erkennbar als "alt"
    # markiert. fetch_vix_term() ist ein einfacherer, unabhaengiger
    # Live-Einzelwert-Fetch (nur ^VIX + ^VIX3M, keine Vier-Symbol-Schnitt-
    # menge) und bereits die Quelle, die UI/Prompt an anderer Stelle als
    # "aktuell" anzeigen (#m-vix, vixTerm.vix). Ab jetzt wird DIESER Wert als
    # kanonisch fuer 'current' uebernommen; Z-Score/Perzentil bleiben aus der
    # 252T-Verteilung berechnet, aber gegen den kanonischen Wert statt gegen
    # vals[-1] — damit koennen 'current' hier und der Live-Wert anderswo im
    # System strukturell nicht mehr auseinanderlaufen, unabhaengig davon, wie
    # kurz eines der vier History-Symbole an einem beliebigen Tag zurueckkommt.
    if vix_term and vix_term.get("vix") is not None and result["vix"].get("ok"):
        _canon_vix = vix_term["vix"]
        _hist_vals = [v for v in hist.get("vix", []) if v is not None]
        if len(_hist_vals) >= 20:
            _old_current = result["vix"]["current"]
            _mean  = statistics.mean(_hist_vals)
            _stdev = statistics.stdev(_hist_vals)
            result["vix"]["current"]    = _canon_vix
            result["vix"]["zscore"]     = round((_canon_vix - _mean) / _stdev, 2) if _stdev > 0 else 0.0
            _sorted = sorted(_hist_vals)
            _below  = sum(1 for v in _sorted if v < _canon_vix)
            _equal  = sum(1 for v in _sorted if v == _canon_vix)
            result["vix"]["percentile"] = round((_below + _equal / 2) / len(_sorted) * 100)
            if _old_current and abs(_canon_vix - _old_current) / max(abs(_old_current), 0.01) > 0.10:
                log.warning(f"  VIX-Kanonisierung: Historie-'current' ({_old_current}) wich >10% vom "
                            f"kanonischen Live-Wert ({_canon_vix}) ab — Live-Wert uebernommen, "
                            f"Historie-Frische von fetch_mse_history() bitte pruefen (s. Fix 30.08.2026).")

    # VVIX/SKEW-KANONISIERUNG (31.08.2026, Prioritaet 2 — Pendant zur
    # VIX-Kanonisierung oben, gleiches Muster: fetch_vvix_skew_live() ist ein
    # unabhaengiger Live-Einzelwert-Fetch, ab jetzt kanonisch fuer 'current';
    # Z-Score/Perzentil bleiben aus der 252T-Verteilung, aber gegen den
    # kanonischen Wert berechnet statt gegen vals[-1] der Intersection-
    # Historie. Vorher hingen VVIX/SKEW anders als VIX ausschliesslich an der
    # Historie, ohne unabhaengige Gegenprobe (s. Funktions-Docstring).
    for _sym, _label in (("vvix", "VVIX"), ("skew", "SKEW")):
        _canon = (vvix_skew_term or {}).get(_sym)
        if _canon is not None and result[_sym].get("ok"):
            _hist_vals = [v for v in hist.get(_sym, []) if v is not None]
            if len(_hist_vals) >= 20:
                _old_current = result[_sym]["current"]
                _mean  = statistics.mean(_hist_vals)
                _stdev = statistics.stdev(_hist_vals)
                result[_sym]["current"]    = _canon
                result[_sym]["zscore"]     = round((_canon - _mean) / _stdev, 2) if _stdev > 0 else 0.0
                _sorted = sorted(_hist_vals)
                _below  = sum(1 for v in _sorted if v < _canon)
                _equal  = sum(1 for v in _sorted if v == _canon)
                result[_sym]["percentile"] = round((_below + _equal / 2) / len(_sorted) * 100)
                if _old_current and abs(_canon - _old_current) / max(abs(_old_current), 0.01) > 0.10:
                    log.warning(f"  {_label}-Kanonisierung: Historie-'current' ({_old_current}) wich >10% vom "
                                f"kanonischen Live-Wert ({_canon}) ab — Live-Wert uebernommen, "
                                f"Historie-Frische von fetch_mse_history() bitte pruefen.")

    # Divergenz-Detektor: SKEW hoch + VVIX niedrig = verstecktes Tail-Risk
    skew_z = result["skew"].get("zscore")
    vvix_z = result["vvix"].get("zscore")
    if skew_z is not None and vvix_z is not None:
        divergence = skew_z - vvix_z
        result["skew_vvix_divergence"] = {
            "label":  "SKEW/VVIX Divergenz (Tail-Hedging bei ruhiger Oberfläche)",
            "value":  round(divergence, 2),
            "signal": ("WARNUNG: Institutionelle kaufen Tail-Absicherung bei ruhiger Oberfläche"
                       if divergence > 1.5 else
                       "erhöht" if divergence > 0.8 else "normal"),
            "ok":     True,
        }

    n_days = result.get("vix", {}).get("n_days", 0)
    log.info(f"  Makro Z-Scores ({n_days}T): "
             f"VIX Z={result['vix'].get('zscore')} P{result['vix'].get('percentile')} | "
             f"SKEW Z={result['skew'].get('zscore')} P{result['skew'].get('percentile')} | "
             f"VVIX Z={result['vvix'].get('zscore')} P{result['vvix'].get('percentile')}")

    return result


def resolve_company_name_to_ticker(name: str) -> dict:
    """Löst einen Firmennamen zu einem US-Ticker via Yahoo Finance Search auf.
    Serverseitig via requests — kein CORS-Proxy nötig (anders als im Frontend,
    das per Browser-fetch() an CORS-Beschränkungen gebunden ist). Gleiche
    Filterlogik wie das Frontend-Pendant (searchTickerByName in index.html):
    nur EQUITY-Quotes, keine Indizes/Forex, keine ISIN-artigen Symbole.

    Fallback (11.07.2026, nach Praxis-Test): Aktienklassen-Zusätze ("Class A",
    "Class B", "Class C") verwirren Yahoo's Fuzzy-Suche teils (z.B. "Palantir
    Technologies Inc. Class A" fand keinen Treffer, "Palantir Technologies
    Inc." allein schon). Bei Fehlschlag wird automatisch ohne diesen Zusatz
    erneut gesucht, bevor endgültig aufgegeben wird.
    """
    def _search_once(query):
        try:
            r = requests.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                params={"q": query, "lang": "en", "region": "US", "quotesCount": 5, "newsCount": 0},
                timeout=10, headers={"User-Agent": "Mozilla/5.0"},
            )
            if r.status_code != 200:
                return {"ok": False, "reason": f"HTTP {r.status_code}"}
            quotes = r.json().get("quotes", [])
            filtered = []
            for q in quotes:
                if q.get("quoteType") != "EQUITY":
                    continue
                sym = q.get("symbol", "")
                if not sym or "^" in sym or "=" in sym:
                    continue
                if len(sym) == 12 and sym[:2].isalpha() and sym[2:].isalnum():
                    continue
                if len(sym.replace(".", "").replace("-", "")) > 7:
                    continue
                filtered.append(q)
            if not filtered:
                return {"ok": False, "reason": "kein Treffer"}
            best = filtered[0]
            return {"ok": True, "ticker": best.get("symbol"),
                    "name": best.get("shortname") or best.get("longname")}
        except Exception as e:
            return {"ok": False, "reason": str(e)[:150]}

    result = _search_once(name)
    if result.get("ok"):
        return result

    # Fallback: Aktienklassen-Zusätze entfernen und erneut versuchen
    import re as _re
    simplified = _re.sub(r"\s+Class\s+[A-Z]$", "", name).strip()
    if simplified != name:
        fallback = _search_once(simplified)
        if fallback.get("ok"):
            fallback["reason"] = f"Fallback ohne Klassen-Zusatz (Original: '{name}')"
            return fallback

    return result


def parse_ssga_holdings_xlsx(filepath: str, top_n: int = 15) -> list:
    """Parst SSGA/SPDR EMEA-UCITS-Holdings-XLSX und gibt Top-N-Positionen zurück.
    Format (verifiziert 19.07.2026 gegen alle 10 Sektor-ETFs ZPDT/ZPDF/ZPDE/etc.):
    Zeile 0-4: Metadaten (Fund Name, ISIN, Ticker, Holdings As Of)
    Zeile 5: Header (ISIN | SEDOL | Security Name | Currency | Shares | Percent of Fund)
    Zeile 6+: Holdings-Daten
    Kein Ticker-Feld in EMEA-Format — Ticker-Aufloesung via Name-Matching in
    build_sector_holdings() gegen IWV-Holdings-CSV + MANUAL_NAME_MAP."""
    import openpyxl as _opxl
    wb = _opxl.load_workbook(filepath, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    out = []
    for row in rows[6:]:
        if not row or not row[0]:
            break
        name = str(row[2]).strip() if row[2] else None
        try:
            weight = float(str(row[5]).replace(",", ".")) if row[5] else None
        except (ValueError, TypeError):
            weight = None
        if name and name not in ("Security Name", "None", ""):
            out.append({
                "name": name,
                "weight": round(weight, 4) if weight else None,
                "sector": None,  # EMEA-Format hat kein Sektor-Feld
            })
        if len(out) >= top_n:
            break
    return out


def build_sector_holdings(etf_ticker: str, xlsx_path: str, top_n: int = 15) -> dict:
    """Kombiniert Holdings-Parsing + Ticker-Auflösung für einen Sektor-ETF.
    Rückgabe direkt für den Aggregator-Output (market.sectorHoldings.{ETF})."""
    try:
        holdings = parse_ssga_holdings_xlsx(xlsx_path, top_n=top_n)
    except Exception as e:
        return {"ok": False, "reason": f"Parsing-Fehler: {str(e)[:150]}"}

    # Name → Symbol Aufloesung: zuerst MANUAL_NAME_MAP, dann IWV-Name-Match
    MANUAL_NAME_MAP = {
        "VISA INC. CLASS A": "V", "VISA INC CLASS A": "V",
        "MASTERCARD INCORPORATED C": "MA", "MASTERCARD INCORPORATED CLA": "MA",
        "MERCK & CO. INC.": "MRK", "MERCK & CO INC.": "MRK",
        "ALPHABET INC. CLASS A": "GOOGL", "ALPHABET INC CLASS A": "GOOGL",
        "ALPHABET INC. CLASS C": "GOOG", "ALPHABET INC CLASS C": "GOOG",
        "MCDONALD'S CORPORATION": "MCD", "MCDONALDS CORPORATION": "MCD",
        "FREEPORT-MCMORAN INC.": "FCX", "FREEPORT-MCMORAN INC": "FCX",
        "SHERWIN-WILLIAMS COMPANY": "SHW",
        "EXXONMOBIL HOLDINGS CORPO": "XOM", "EXXONMOBIL CORPORATION": "XOM",
        "WILLIAMS COMPANIES INC.": "WMB", "WILLIAMS COMPANIES INC": "WMB",
        "TJX COMPANIES INC": "TJX", "TJX COMPANIES INC.": "TJX",
        "CRH PUBLIC LIMITED COMPAN": "CRH",
        "BERKSHIRE HATHAWAY INC. C": "BRK.B", "BERKSHIRE HATHAWAY INC C": "BRK.B",
        "PALANTIR TECHNOLOGIES INC. CLA": "PLTR", "PALANTIR TECHNOLOGIES INC CLA": "PLTR",
    }

    # IWV-Name→Symbol-Cache (einmalig laden)
    _iwv_map = {}
    _iwv_path = "data/iwv_holdings.csv"
    try:
        import csv as _csv
        with open(_iwv_path, newline="", encoding="utf-8") as fh:
            _reader = _csv.reader(fh)
            _hdr = False
            for _row in _reader:
                if _row and _row[0] == "Ticker":
                    _hdr = True; continue
                if _hdr and len(_row) >= 2 and _row[0]:
                    _iwv_map[_row[1].strip().upper()] = _row[0].strip()
    except Exception:
        pass

    def _norm(s):
        """Rechtsform-Suffixe entfernen vor dem Matching (23.08.2026 -- iShares
        hat die IWV-Namenskonvention Aug 2026 geaendert, INC/CORP/CORPORATION
        systematisch aus ~49% der Namen entfernt, s. Chat 23.08.2026. Ohne
        Normalisierung brechen 122 Faelle wie "KLAVIYO INC SERIES A" vs.
        "KLAVIYO SERIES A" am 15-Zeichen-Substring-Test, weil das INC/CORP
        genau vor der Cut-Grenze sitzt).

        NEU (24.08.2026, Sektor-Holdings-Match-Rate-Check): zusaetzlich
        Bindestriche -> Leerzeichen und Apostrophe entfernen, VOR der
        Suffix-Entfernung. Andere Fehlerklasse als der Suffix-Fix: SSGA-
        Quellnamen schreiben Bindestriche (ARCHER-DANIELS-MIDLAND,
        TAKE-TWO, BRISTOL-MYERS, T-MOBILE), IWV-CSV nutzt durchgehend
        Leerzeichen (ARCHER DANIELS MIDLAND etc.) -- bricht den 15-Zeichen-
        Praefixvergleich schon vor jeder Suffix-Frage. Ebenso O'REILLY vs.
        OREILLY (Apostroph im Quellnamen, IWV ohne)."""
        s = s.replace("-", " ").replace("'", "")
        for suf in (" INCORPORATED", " CORPORATION", " INC", " CORP", " LTD", " PLC"):
            s = s.replace(suf, "")
        return s.strip()

    def _resolve(name):
        nu = name.upper().strip()
        if nu in MANUAL_NAME_MAP: return MANUAL_NAME_MAP[nu]
        for k, v in MANUAL_NAME_MAP.items():
            if nu.startswith(k[:12]) or k.startswith(nu[:12]): return v
        if nu in _iwv_map: return _iwv_map[nu]
        nu_n = _norm(nu)
        for iwv_name, sym in _iwv_map.items():
            if nu[:15] in iwv_name or iwv_name[:15] in nu: return sym
            iwv_n = _norm(iwv_name)
            if nu_n[:15] in iwv_n or iwv_n[:15] in nu_n: return sym
        return None

    resolved = []
    unresolved = 0
    for h in holdings:
        sym = _resolve(h["name"])
        if sym:
            resolved.append({"ticker": sym, "name": h["name"], "weight": h["weight"]})
        else:
            unresolved += 1
            resolved.append({"ticker": None, "name": h["name"], "weight": h["weight"]})

    return {
        "ok": True,
        "etf": etf_ticker,
        "holdings": resolved,
        "resolvedCount": len(resolved) - unresolved,
        "totalCount": len(resolved),
        "source": "ssga_ucits_proxy",
    }


# v5.49.0 (#114, REVIEW-04): fetch_finra_dix() (FINRA Query API, OAuth) und _finra_get_token()
# entfernt. Der Weg lieferte ohne Datumsfilter nur die aeltesten Zeilen (Lauf 48773067240:
# Stand 2026-01-06) und ist seit v5.49.0 nicht mehr im Ablauf. Wiederaufnahme nur neu, mit
# Datumsfilter, vollstaendiger Pagination je Datum und Test gegen die echte API.


def fetch_iv_percentile_data() -> dict:
    """Echte implizite-Volatilitaets-Perzentil-Daten aus einem oeffentlichen,
    woechentlich aktualisierten Fork (github.com/ahsub/options-vol-data).

    Herkunft: urspruenglich github.com/lvg77/options-vol-data, ein Scraper von
    https://www.optionstrategist.com/calculators/free-volatility-data. Der
    Original-Scraper war seit 03.08.2025 defekt (Quellseite rendert den
    Datenblock jetzt als <pre id="volContainer"> statt <pre>, zusaetzlich
    zeigt die Seite die Kopfzeile jetzt zweimal). Von Axel/Claude repariert
    und als eigener Fork betrieben (06./07.09.2026).

    CSV-Format (Header: update,symbol,hv20,hv50,hv100,date,cur_iv,
    days_percentile,close): die Spalte "days_percentile" liegt als Text vor,
    z.B. "597/ 45%ile" = die aktuelle implizite Volatilitaet ist hoeher als
    45% der letzten 597 Tageswerte. Wird hier in zwei numerische Felder
    zerlegt (days, percentile).

    Deckt ca. 5.400 Titel ab (inkl. Indizes mit $-Praefix, Futures mit
    @-Praefix, und zahlreiche ADRs) — kein 1:1-identisches Universum zu
    UIQs eigenem Ticker-Set. Nicht enthaltene Ticker bekommen hier keinen
    Eintrag; der Aufrufer (main()) laesst dafuer UIQs eigenes "hvp"-Feld
    (historische statt implizite Volatilitaet) als Fallback aktiv.

    Rueckgabe: {symbol: {"percentile": int, "days": int, "cur_iv": float,
    "hv20": int, "hv50": int, "hv100": int, "update": str}} oder {} bei
    Fehlschlag (Netzwerk, leere/kaputte CSV) — ruft NIEMALS eine Exception
    nach aussen durch, main() muss den leeren Fallback-Fall ohnehin schon
    fuer "Quelle down" behandeln.

    Source: https://raw.githubusercontent.com/ahsub/options-vol-data/main/iv.csv
    """
    import re as _re

    URL = "https://raw.githubusercontent.com/ahsub/options-vol-data/main/iv.csv"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; UIQ-Aggregator/5.0)",
        "Accept": "text/csv,text/plain,*/*",
    }

    try:
        r = requests.get(URL, headers=HEADERS, timeout=20)
        if r.status_code != 200 or len(r.text) < 100:
            log.warning(f"  IV-Perzentil-CSV: HTTP {r.status_code} oder leer "
                        f"({len(r.text) if r.text else 0} Bytes) — übersprungen")
            return {}
    except Exception as e:
        log.warning(f"  IV-Perzentil-CSV: Abruf fehlgeschlagen: {e}")
        return {}

    lines = r.text.strip().splitlines()
    if len(lines) < 2:
        log.warning("  IV-Perzentil-CSV: keine Datenzeilen (nur Header oder leer)")
        return {}

    header = [h.strip() for h in lines[0].split(",")]
    expected = ["update", "symbol", "hv20", "hv50", "hv100", "date",
                "cur_iv", "days_percentile", "close"]
    if header != expected:
        log.warning(f"  IV-Perzentil-CSV: unerwartetes Spaltenformat {header} "
                    f"— Quelle hat sich vermutlich geändert, übersprungen")
        return {}

    lookup = {}
    parsed_ok = 0
    parsed_skip = 0
    for line in lines[1:]:
        parts = line.strip().split(",")
        if len(parts) != 9:
            parsed_skip += 1
            continue
        update, symbol, hv20, hv50, hv100, date, cur_iv, days_pct, close = parts
        # "597/ 45%ile" -> days=597, percentile=45
        m = _re.match(r"\s*(\d+)\s*/\s*(\d+)\s*%ile\s*", days_pct)
        if not m:
            parsed_skip += 1
            continue
        try:
            lookup[symbol] = {
                "days":       int(m.group(1)),
                "percentile": int(m.group(2)),
                "cur_iv":     float(cur_iv),
                # float() statt int(): Waehrungs-/Index-Futures ($XDB, @BZU etc.)
                # liefern HV-Werte als Dezimalzahl (z.B. "4.9") statt Ganzzahl —
                # betrifft nur Nicht-Aktien-Symbole, die UIQs Ticker-Universum
                # ohnehin nie nachschlaegt, aber sauberer als 273 Zeilen still
                # zu verwerfen (belegt beim Live-Test gegen den echten Fork,
                # 07.09.2026).
                "hv20":       round(float(hv20)),
                "hv50":       round(float(hv50)),
                "hv100":      round(float(hv100)),
                "update":     update,
            }
            parsed_ok += 1
        except (ValueError, TypeError):
            parsed_skip += 1
            continue

    log.info(f"  IV-Perzentil-CSV: {parsed_ok} Ticker geparst, "
             f"{parsed_skip} Zeilen übersprungen (Format/Wert ungültig)")
    if parsed_ok < 1000:
        # Grober Plausibilitäts-Gate: die Quelle liefert normalerweise ~5.400
        # Zeilen. Ein deutlich zu kleines Ergebnis deutet auf ein erneutes,
        # bisher unbekanntes Scraper-Problem in der Quelle selbst hin (nicht
        # hier reparierbar) — lieber leer zurückgeben als mit einem
        # verdächtig unvollständigen Datensatz weiterarbeiten.
        log.warning(f"  IV-Perzentil-CSV: nur {parsed_ok} Ticker geparst "
                    f"(erwartet >1000) — Quelle vermutlich fehlerhaft, "
                    f"gebe leeres Ergebnis zurück statt unvollständiger Daten")
        return {}
    return lookup


DIX_ETF_BASKET = ["SPY", "QQQ", "IWM", "DIA"]

# v5.49.0 (#114, REVIEW-01): Aktualitaet des DIX-ETF-Korbs in NYSE-Handelstagen.
# Ein Wert gilt als veraltet, wenn zwischen seinem Handelstag und dem heutigen
# UTC-Tag (beide ausschliesslich) mehr als DIX_ETF_MAX_MISSED_SESSIONS
# Handelstage liegen. 1 = eine verpasste Sitzung wird toleriert (FINRA stellt die
# Datei bis 18:00 ET bereit; ein Lauf am Abend des Handelstags sieht ggf. nur die
# Vortagesdatei). Feiertagsliste identisch mit workers/ko-watchdog/ko-watchdog.js
# (Quelle nyse.com); nach NYSE_HOLIDAYS_VALID_THROUGH zaehlt jeder Werktag.
DIX_ETF_MAX_MISSED_SESSIONS = 1
NYSE_HOLIDAYS = frozenset([
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
    "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19",
    "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25",
])
NYSE_HOLIDAYS_VALID_THROUGH = "2028-12-31"


def _finra_volumes_valid(short_v, total_v):
    """v5.49.0 (REVIEW-02/03): gueltig nur endlich, nicht negativ, ShortVolume <= TotalVolume."""
    return (math.isfinite(short_v) and math.isfinite(total_v)
            and short_v >= 0 and total_v >= 0 and short_v <= total_v)


def _finra_csv_columns(header):
    """v5.49.0 (#114): Spaltenindizes (Symbol, ShortVolume, TotalVolume, Date|None)
    aus der FINRA-Kopfzeile; None, wenn Pflichtspalten fehlen."""
    names = ["".join(h.replace("\ufeff", "").split()).lower() for h in (header or "").split("|")]
    try:
        i_sym = names.index("symbol")
        i_short = names.index("shortvolume")
        i_total = names.index("totalvolume")
    except ValueError:
        return None
    i_date = names.index("date") if "date" in names else None
    return i_sym, i_short, i_total, i_date


def _parse_finra_cnms(text, basket, file_date):
    """v5.49.0 (#114, REVIEW-01): FINRA Reg-SHO-Tagesdatei pruefen und den Korb auslesen.

    Layout (finra.org, DailyShortSaleVolumeFileLayout.pdf, gueltig seit 28.02.2011):
    Kopfzeile Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market, je Wertpapier
    eine Zeile, letzte Zeile = Trailer mit der Anzahl der Datensaetze; Tag ohne Daten:
    nur Kopfzeile und Trailer 0.
    Rueckgabe: {"status": "ok"|"empty"|"error", ...}
      ok    -> "ticker_data" {sym: {short, total}}, "records", "date" (YYYY-MM-DD)
      empty -> Trailer 0 (z. B. Feiertag); Aufrufer nimmt den Vortag
      error -> "reason": unbekannte Kopfzeile, fehlender/abweichender Trailer,
               Datum abweichend oder uneinheitlich, Korb unvollstaendig
    """
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if not lines:
        return {"status": "error", "reason": "leere Datei"}
    cols = _finra_csv_columns(lines[0])
    if cols is None:
        return {"status": "error", "reason": f"Kopfzeile unbekannt: {lines[0][:120]}"}
    i_sym, i_short, i_total, i_date = cols
    if i_date is None:
        return {"status": "error", "reason": "Kopfzeile ohne Spalte Date"}

    trailer = lines[-1] if len(lines) >= 2 else ""
    if "|" in trailer or not trailer.isdigit():
        return {"status": "error", "reason": f"Trailer fehlt oder unlesbar: {trailer[:40]!r}"}
    expected = int(trailer)
    records = lines[1:-1]
    if len(records) != expected:
        return {"status": "error",
                "reason": f"Datei unvollstaendig: {len(records)} Datensaetze, Trailer {expected}"}
    if expected == 0:
        return {"status": "empty", "records": 0}

    need = max(i_sym, i_short, i_total, i_date)
    dates = set()
    ticker_data = {}
    for line in records:
        parts = line.split("|")
        if len(parts) <= need:
            return {"status": "error", "reason": f"Datensatz mit zu wenigen Spalten: {line[:60]!r}"}
        dates.add(parts[i_date].strip())
        sym = parts[i_sym].strip().upper()
        if sym not in basket:
            continue
        try:
            short_v = float(parts[i_short])
            total_v = float(parts[i_total])
        except ValueError:
            return {"status": "error", "reason": f"Zahlenformat {sym}: {line[:60]!r}"}
        # REVIEW-02: float() akzeptiert nan/inf.
        if not _finra_volumes_valid(short_v, total_v):
            return {"status": "error", "reason": f"Wert ungueltig {sym}: {line[:60]!r}"}
        if total_v == 0:
            continue
        e = ticker_data.setdefault(sym, {"short": 0.0, "total": 0.0})
        e["short"] += short_v
        e["total"] += total_v

    if dates != {file_date}:
        return {"status": "error",
                "reason": f"Datum in der Datei {sorted(dates)[:3]} statt {file_date}"}
    missing = sorted(set(basket) - set(ticker_data))
    if missing:
        return {"status": "error", "reason": f"Korb unvollstaendig, fehlt: {missing}"}
    d = file_date
    return {"status": "ok", "ticker_data": ticker_data, "records": expected,
            "date": f"{d[:4]}-{d[4:6]}-{d[6:8]}"}


def _nyse_sessions_between(day_from, day_to):
    """Anzahl NYSE-Handelstage strikt zwischen day_from und day_to (date-Objekte)."""
    from datetime import timedelta as _td
    n, d = 0, day_from + _td(days=1)
    while d < day_to:
        iso = d.isoformat()
        if d.weekday() < 5 and (iso > NYSE_HOLIDAYS_VALID_THROUGH or iso not in NYSE_HOLIDAYS):
            n += 1
        d += _td(days=1)
    return n


def _dix_etf_staleness(date_str, now_utc=None):
    """(verpasste Handelstage, Grund|None). Grund gesetzt = nicht verwendbar."""
    from datetime import datetime as _dt, timezone as _tz
    if not date_str:
        return None, "ohne Datum"
    try:
        day = _dt.strptime(str(date_str).replace("-", ""), "%Y%m%d").date()
    except ValueError:
        return None, f"Datum unlesbar ({date_str})"
    now = (now_utc or _dt.now(_tz.utc)).date()
    if day > now:
        return None, f"Datum in der Zukunft ({date_str})"
    if now.isoformat() > NYSE_HOLIDAYS_VALID_THROUGH:
        log.warning(f"  NYSE_HOLIDAYS nur bis {NYSE_HOLIDAYS_VALID_THROUGH} gepflegt — "
                    f"Feiertage danach zaehlen als Handelstage")
    missed = _nyse_sessions_between(day, now)
    if missed > DIX_ETF_MAX_MISSED_SESSIONS:
        return missed, f"veraltet ({missed} Handelstage seit {date_str})"
    return missed, None


def _dix_etf_age_guard(finra_dix, dix_gex, now_utc=None):
    """v5.49.0 (#114): Ein FINRA-Ergebnis, das nach _dix_etf_staleness nicht verwendbar
    ist, wird verworfen; Wert/Datum/Quelle/Grund landen in dix_gex["dixEtfBasketStale*"].
    Gibt das (ggf. ersetzte) finra_dix zurueck."""
    if not finra_dix.get("ok"):
        return finra_dix
    missed, why = _dix_etf_staleness(finra_dix.get("date"), now_utc)
    if why is None:
        return finra_dix
    log.warning(f"  FINRA DIX nicht ausgegeben: {finra_dix.get('dix')}% am {finra_dix.get('date')} — {why}")
    dix_gex["dixEtfBasketStaleValue"] = finra_dix.get("dix")
    dix_gex["dixEtfBasketStaleDate"] = finra_dix.get("date")
    dix_gex["dixEtfBasketStaleSource"] = finra_dix.get("source")
    dix_gex["dixEtfBasketStaleReason"] = why
    return {"ok": False, "reason": why}


def _assemble_finra_dix(dix_gex, csv_fn, now_utc=None):
    """v5.49.0 (#114, REVIEW-02/03): DIX-Proxy (ETF-Korb) bestimmen und in dix_gex ablegen.

    Einzige Quelle: FINRA-Reg-SHO-Tagesdatei (csv_fn = fetch_finra_dix_csv). Der fruehere
    OAuth-Ersatzweg ist entfernt (v5.49.0): Er lieferte ohne Datumsfilter die aeltesten
    Zeilen und konnte nie einen aktuellen Wert liefern (Lauf 48773067240). Scheitert die CSV-Datei, ist der Wert n/v; der Grund steht in
    dixEtfBasketCsvReason und dixEtfBasketUnavailableReason.
    Ablauf: CSV -> _dix_etf_age_guard -> nur ein vollstaendiger, aktueller Korb landet in
    dixEtfBasket*. dix_gex["dix"] (SqueezeMetrics) wird nur befuellt, wenn es leer ist, und
    dann mit dixSource "<quelle>_fallback" gekennzeichnet (bisheriges Verhalten; der
    Server-Prompt nennt "dix" nur bei Quelle squeezemetrics ohne _fallback).
    Rueckgabe: das verwendete finra_dix-Ergebnis."""
    log.info("  FINRA DIX-Proxy: CSV (Reg SHO Tagesdatei)...")
    try:
        finra_dix = csv_fn(DIX_ETF_BASKET)
    except Exception as _e:
        finra_dix = {"ok": False, "reason": f"Ausnahme: {str(_e)[:200]}"}
    if not finra_dix.get("ok"):
        log.warning(f"  FINRA DIX CSV ohne Ergebnis: {finra_dix.get('reason')} — DIX-Proxy n/v")
        dix_gex["dixEtfBasketCsvReason"] = finra_dix.get("reason")

    finra_dix = _dix_etf_age_guard(finra_dix, dix_gex, now_utc)

    if finra_dix.get("ok"):
        dix_gex["dixEtfBasket"]            = finra_dix["dix"]
        dix_gex["dixEtfBasketSource"]      = finra_dix.get("source", "finra_regsho_csv")
        dix_gex["dixEtfBasketMethodology"] = finra_dix.get("methodology")
        dix_gex["dixEtfBasketPerTicker"]   = finra_dix.get("perTicker")
        dix_gex["dixEtfBasketSize"]        = finra_dix.get("basketSize", 0)
        dix_gex["dixEtfBasketDate"]        = finra_dix.get("date")
        if dix_gex.get("dix") is None:
            dix_gex["dix"] = finra_dix["dix"]
            dix_gex["dixSource"] = finra_dix.get("source", "finra_regsho_csv") + "_fallback"
    else:
        dix_gex["dixEtfBasketUnavailableReason"] = finra_dix.get("reason")
        for k_src, k_dst in (("sample_keys", "dixEtfBasketDebugSampleKeys"),
                             ("n_rows", "dixEtfBasketDebugNRows"),
                             ("raw_sample", "dixEtfBasketDebugRawSample")):
            if k_src in finra_dix:
                dix_gex[k_dst] = finra_dix[k_src]
    return finra_dix


def fetch_finra_dix_csv(basket: list = None) -> dict:
    """FINRA Off-Exchange-Short-Volume-Quote eines ETF-Korbs aus der Reg-SHO-Tagesdatei
    (Consolidated NMS). Wird im System als „DIX (ETF-Korb)“ gefuehrt; es ist ein
    DIX-Proxy, kein SqueezeMetrics-DIX.

    Quelle: https://cdn.finra.org/equity/regsho/daily/CNMSshvol{YYYYMMDD}.txt
    Layout und Pruefungen: _parse_finra_cnms(). Inhalt laut FINRA: Short-Sale- und
    Short-Exempt-Volumen von Off-Exchange-Geschaeften, die an FINRA-Meldestellen
    (TRF/ADF) gemeldet wurden — kein boersenweites Gesamtvolumen.

    Kennzahl: Summe ShortVolume / Summe TotalVolume ueber den Korb (nach Volumen
    gewichtet; keine Preis-Gewichtung, keine Normalisierung), in Prozent.
    Gesucht wird vom Vortag (UTC) bis 6 Tage zurueck; eine Datei mit Trailer 0
    (Tag ohne Daten) wird uebersprungen, eine fehlerhafte Datei beendet die Suche
    mit ok=False (kein stiller Rueckgriff auf aeltere Tage).

    v5.49.0: Bis v5.48.0 wurde Symbol in Spalte 0 erwartet (dort steht Date); die
    Funktion lieferte deshalb nie ein Ergebnis (uiq-tracker #114).
    """
    from datetime import datetime, timedelta, timezone

    BASE_URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{date}.txt"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; UIQ-Aggregator/5.0)",
        "Accept": "text/plain,*/*",
    }
    basket = list(basket or DIX_ETF_BASKET)
    now = datetime.now(timezone.utc)
    skipped = []
    parsed, url, check_date = None, None, None
    for days_back in range(1, 7):
        check_date = (now - timedelta(days=days_back)).strftime("%Y%m%d")
        url = BASE_URL.format(date=check_date)
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
        except Exception as e:
            skipped.append(f"{check_date}: {str(e)[:60]}")
            continue
        if r.status_code != 200:
            skipped.append(f"{check_date}: HTTP {r.status_code}")
            continue
        parsed = _parse_finra_cnms(r.text, basket, check_date)
        if parsed["status"] == "empty":
            skipped.append(f"{check_date}: Trailer 0")
            parsed = None
            continue
        break
    if parsed is None:
        return {"ok": False, "reason": "FINRA CSV nicht verfügbar (letzte 6 Tage): " + "; ".join(skipped)}
    if parsed["status"] != "ok":
        return {"ok": False, "reason": f"FINRA CSV {check_date}: {parsed['reason']}", "url": url}

    log.info(f"  FINRA DIX CSV: {url} ({parsed['records']} Datensaetze, Trailer geprueft)")
    ticker_data = parsed["ticker_data"]
    total_short_vol = sum(v["short"] for v in ticker_data.values())
    total_vol = sum(v["total"] for v in ticker_data.values())
    dix_raw = total_short_vol / total_vol * 100

    per_ticker = {
        sym: {"short": v["short"], "total": v["total"],
              "pct": round(v["short"] / v["total"] * 100, 2)}
        for sym, v in ticker_data.items()
    }
    log.info(
        f"  FINRA DIX CSV ✅: {round(dix_raw, 2)}% am {parsed['date']} | "
        f"{len(ticker_data)}/{len(basket)} Ticker | "
        f"Short {total_short_vol:.0f} / Total {total_vol:.0f}"
    )
    return {
        "ok":          True,
        "dix":         round(dix_raw, 2),
        "date":        parsed["date"],
        "perTicker":   per_ticker,
        "basket":      sorted(ticker_data.keys()),
        "basketSize":  len(ticker_data),
        "methodology": "FINRA Reg SHO Daily (Consolidated NMS), Off-Exchange: Summe ShortVolume / "
                       f"Summe TotalVolume über {len(ticker_data)} ETFs (volumengewichtet)",
        "source":      "finra_regsho_csv",
        "proxy":       True,
        "url":         url,
    }


def _hy_signal_level(level):
    """Bisherige Niveau-Regel (unveraendert): >5 % STRESS, >4 % erhöht."""
    return "STRESS" if level > 5.0 else "erhöht" if level > 4.0 else "normal"


def _hy_signal_relative(z):
    """v5.49.0 (#88): relative Lage nach der Z-Regel des Client-MCM
    (ko-indicators.json hy_spread: risk Z>=1.5, caution Z>=0.5), hier mit den
    Begriffen der Niveau-Regel: STRESS / erhöht / normal."""
    if not isinstance(z, (int, float)):
        return None
    return "STRESS" if z >= 1.5 else "erhöht" if z >= 0.5 else "normal"


def fetch_fred_macro() -> dict:
    """Makro-Parameter via FRED-API (kostenlos, Regierungsquelle, kein IP-Blocking).

    Serien (Gemini-Empfehlung 09.07.2026, verifiziert):
    - BAMLH0A0HYM2:  ICE BofA US High Yield Spread (%) — Kreditrisiko-Frühwarner
    - WALCL:         Fed Balance Sheet (Mio USD, wöchentlich)
    - WTREGEN:       Treasury General Account (Mio USD, wöchentlich)
    - RRPONTSYD:     Overnight Reverse Repo (Mrd USD, täglich)
    → Net Liquidity = WALCL/1000 - (WTREGEN + RRPONTSYD)  [Mrd USD]

    MOVE Index: nicht auf FRED → via yfinance ^MOVE (separater Versuch).

    Z-Scores werden über die letzten 252 Beobachtungen berechnet.
    """
    import os, statistics

    fred_key = os.environ.get("FRED_API_KEY", "")
    result = {"ok": False, "source": "fred"}

    def _fred_series(series_id, limit=300):
        """Letzte `limit` Beobachtungen einer FRED-Serie, älteste zuerst."""
        url = (f"https://api.stlouisfed.org/fred/series/observations"
               f"?series_id={series_id}&api_key={fred_key}&file_type=json"
               f"&sort_order=desc&limit={limit}")
        r = requests.get(url, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"FRED {series_id}: HTTP {r.status_code}")
        obs = r.json().get("observations", [])
        vals = []
        for o in reversed(obs):   # älteste zuerst
            try:
                v = float(o["value"])
                vals.append((o["date"], v))
            except (ValueError, KeyError):
                continue          # "." = fehlender Wert bei FRED
        return vals

    def _z_and_p(vals):
        """Z-Score + Perzentil des letzten Werts über die Serie."""
        if len(vals) < 20:
            return None, None
        nums = [v for _, v in vals]
        cur = nums[-1]
        mean = statistics.mean(nums)
        stdev = statistics.stdev(nums)
        z = round((cur - mean) / stdev, 2) if stdev > 0 else 0.0
        s = sorted(nums)
        below = sum(1 for v in s if v < cur)
        equal = sum(1 for v in s if v == cur)
        p = round((below + equal / 2) / len(s) * 100)
        return z, p

    if not fred_key:
        result["reason"] = "FRED_API_KEY nicht gesetzt"
        log.warning("  FRED: kein API-Key — Makro-Parameter übersprungen")
        return result

    # ── 1. High Yield Credit Spread ──────────────────────────────────────────
    try:
        hy = _fred_series("BAMLH0A0HYM2", limit=300)
        if hy:
            z, p = _z_and_p(hy)
            result["hy_spread"] = {
                "label":      "ICE BofA US High Yield Spread (%)",
                "current":    hy[-1][1],
                "date":       hy[-1][0],
                "zscore":     z,
                "percentile": p,
                "n_obs":      len(hy),
                # "signal" bleibt die Niveau-Regel (unveraendert; der Client zeigt es
                # im Label neben seinem eigenen Z-Signal, s. REVIEW-01 Punkt 3).
                # v5.49.0 (#88): zusaetzlich die relative Lage nach derselben
                # Z-Regel wie das Client-MCM (ko-indicators.json hy_spread:
                # risk Z>=1.5, caution Z>=0.5). Nur Server-Prompt, kein Gate-Eingang.
                "signal":          _hy_signal_level(hy[-1][1]),
                "signal_relative": _hy_signal_relative(z),
                "ok":         True,
            }
            log.info(f"  FRED HY-Spread: {hy[-1][1]:.2f}% (Z={z}, P{p}) — {result['hy_spread']['signal']}")
    except Exception as e:
        result["hy_spread"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED HY-Spread Fehler: {e}")

    # ── 2. Net Liquidity = Fed Balance - (TGA + RRP) ─────────────────────────
    try:
        walcl = _fred_series("WALCL", limit=120)      # Mio USD, wöchentlich
        tga   = _fred_series("WTREGEN", limit=120)    # Mio USD, wöchentlich
        rrp   = _fred_series("RRPONTSYD", limit=300)  # Mrd USD, täglich

        if walcl and tga and rrp:
            fed_bs   = walcl[-1][1] / 1000.0   # Mio → Mrd
            tga_v    = tga[-1][1] / 1000.0     # Mio → Mrd
            rrp_v    = rrp[-1][1]
            net_liq  = round(fed_bs - tga_v - rrp_v, 1)

            # Historische Netto-Liquidität für Trend (wöchentliche Punkte)
            hist_nl = []
            rrp_by_date = dict(rrp)
            tga_by_date = dict(tga)
            for date_w, walcl_v in walcl:
                t = tga_by_date.get(date_w)
                # RRP: nächstliegender Tageswert
                r_v = rrp_by_date.get(date_w)
                if t is not None and r_v is not None:
                    hist_nl.append((date_w, round(walcl_v / 1000.0 - t / 1000.0 - r_v, 1)))

            nl_trend = None
            if len(hist_nl) >= 5:
                nl_4w_ago = hist_nl[-5][1]
                nl_trend = round(net_liq - nl_4w_ago, 1)

            result["net_liquidity"] = {
                "label":       "US Net Liquidity (Fed BS - TGA - RRP, Mrd USD)",
                "current":     net_liq,
                "fed_bs":      round(fed_bs, 1),
                "tga":         tga_v,
                "rrp":         rrp_v,
                "trend_4w":    nl_trend,
                "date":        walcl[-1][0],
                "signal":      ("EXPANDIEREND" if nl_trend and nl_trend > 50 else
                                "SCHRUMPFEND" if nl_trend and nl_trend < -50 else "STABIL"),
                "ok":          True,
            }
            log.info(f"  FRED Net Liquidity: {net_liq:.0f} Mrd (4W-Trend: {nl_trend}) — {result['net_liquidity']['signal']}")
    except Exception as e:
        result["net_liquidity"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED Net Liquidity Fehler: {e}")

    # ── 3. Echte Zinskurve: 10J-2J + 10J-3M (Rezessions-Frühwarner) ──────────
    # Ersetzt fragile Client-Proxy-Kette (^IRX/^FVX via Yahoo, falsch als "2Y"
    # gelabelt — ^FVX ist tatsächlich 5J, ^IRX ist 3M). FRED liefert echte
    # Konstant-Laufzeit-Renditen (Constant Maturity), keine Proxy nötig.
    try:
        dgs2   = _fred_series("DGS2",   limit=300)   # 2J Treasury Constant Maturity (%)
        dgs10  = _fred_series("DGS10",  limit=300)   # 10J Treasury Constant Maturity (%)
        dgs3mo = _fred_series("DGS3MO", limit=300)   # 3M Treasury Constant Maturity (%)

        if dgs2 and dgs10:
            y10 = dgs10[-1][1]
            y2  = dgs2[-1][1]
            spread_10y2y = round(y10 - y2, 3)

            # Historische Spread-Serie für Z-Score (Datum-Match zwischen beiden Serien)
            dgs2_by_date = dict(dgs2)
            hist_spread = [(d, round(v10 - dgs2_by_date[d], 3))
                           for d, v10 in dgs10 if d in dgs2_by_date]

            z_curve, p_curve = _z_and_p(hist_spread) if len(hist_spread) >= 20 else (None, None)

            # Axel-Anfrage (17.08.2026): "2Y/10Y Spread > 0 für 3 Monate" — eine
            # einzelne De-Inversion ist Rauschen; die etablierte Lesart (u.a.
            # NY-Fed-Forschung) ist, dass die Rezession haeufig NACH einer
            # laengeren Phase der Wieder-Normalisierung eintritt. Handelstage-
            # Konvention (63T = 3 Monate) konsistent mit den bestehenden
            # perf3m/perf6m-Fenstern anderswo im Aggregator.
            streak_days = 0
            for _, sv in reversed(hist_spread):
                if sv > 0:
                    streak_days += 1
                else:
                    break
            positive_streak_confirmed_3m = streak_days >= 63

            curve_entry = {
                "label":        "US Zinskurve 10J-2J (%, FRED Constant Maturity)",
                "y10":          y10,
                "y2":           y2,
                "spread_10y2y": spread_10y2y,
                "zscore":       z_curve,
                "percentile":   p_curve,
                "date":         dgs10[-1][0],
                "inverted":     spread_10y2y < 0,
                "positiveStreakDays":        streak_days,
                "positiveStreakConfirmed3m": positive_streak_confirmed_3m,
                "signal":       ("INVERTIERT — Rezessionswarnung" if spread_10y2y < 0 else
                                 "flach (<0.25%)" if spread_10y2y < 0.25 else "normal"),
                "source":       "fred",
                "ok":           True,
            }

            # Zusätzlich: 10J-3M (NY-Fed-Variante, eigenständig legitim, oft robuster)
            if dgs3mo:
                y3mo = dgs3mo[-1][1]
                spread_10y3m = round(y10 - y3mo, 3)
                curve_entry["y3mo"] = y3mo
                curve_entry["spread_10y3m"] = spread_10y3m
                curve_entry["inverted_10y3m"] = spread_10y3m < 0

            result["yield_curve"] = curve_entry
            log.info(f"  FRED Zinskurve: 10J={y10:.2f}% 2J={y2:.2f}% → Spread {spread_10y2y:+.2f}% "
                     f"(Z={z_curve}) — {curve_entry['signal']} | positiv seit {streak_days}T "
                     f"({'bestätigt (≥3M)' if curve_entry['positiveStreakConfirmed3m'] else 'noch unbestätigt'})")
        else:
            result["yield_curve"] = {"ok": False, "reason": "DGS2/DGS10 nicht verfügbar"}
    except Exception as e:
        result["yield_curve"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED Zinskurve Fehler: {e}")

    # ══════════════════════════════════════════════════════════════════════
    # KONJUNKTUR-INDIKATOREN (17.08.2026, Axel-Anfrage — "auf diesem Auge
    # bislang blind"). Alle IDs einzeln gegen die echte FRED-Seite verifiziert
    # (Browser-Live-Check, nicht aus dem Gedächtnis übernommen — zwei der drei
    # von Axel vorgeschlagenen IDs waren tatsächlich falsch: CPIAUCSL ist
    # Headline- statt Core-CPI, TRUCKSUSSA existiert nicht/404). Bewusst nur
    # etablierte, dokumentierte Schwellen verwendet (Sahm-Rule offizielle
    # FRED-Serie statt Eigenkonstruktion; NFCI-Nullpunkt-Interpretation laut
    # Chicago Fed selbst; OECD-CLI-Quadranten-Logik ist die offizielle OECD-
    # Methodik) — keine erfundenen Cutoffs.
    # ══════════════════════════════════════════════════════════════════════

    # ── 4. NFCI (Chicago Fed National Financial Conditions Index) ───────────
    # Offizielle Interpretation (Chicago Fed): 0 = historischer Durchschnitt,
    # positiv = straffer als Durchschnitt, negativ = lockerer. Wöchentlich,
    # daher deutlich aktueller als die übrigen Konjunktur-Indikatoren hier.
    try:
        nfci = _fred_series("NFCI", limit=260)  # ~5 Jahre wöchentlich
        if nfci:
            z, p = _z_and_p(nfci)
            cur = nfci[-1][1]
            result["nfci"] = {
                "label":      "Chicago Fed National Financial Conditions Index (NFCI)",
                "current":    cur,
                "date":       nfci[-1][0],
                "zscore":     z,
                "percentile": p,
                "n_obs":      len(nfci),
                "signal":     ("STRESS" if cur > 0.5 else "erhöht" if cur > 0 else "locker"),
                "ok":         True,
            }
            log.info(f"  FRED NFCI: {cur:+.3f} (Z={z}, P{p}) — {result['nfci']['signal']}")
    except Exception as e:
        result["nfci"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED NFCI Fehler: {e}")

    # ── 5. US Core CPI YoY (ex Food & Energy) ────────────────────────────────
    # CPILFESL ist der Index-Stand (1982-84=100) — fuer ein Inflationssignal
    # zaehlt die Jahresveraenderung (YoY %), nicht der nackte Indexwert.
    try:
        cpi = _fred_series("CPILFESL", limit=36)  # 3 Jahre monatlich reichen fuer YoY
        if len(cpi) >= 13:
            cur_val  = cpi[-1][1]
            yoy_val  = cpi[-13][1]  # 12 Monate zurueck
            yoy_pct  = round((cur_val / yoy_val - 1) * 100, 2) if yoy_val else None
            # YoY-Historie fuer Z-Score/Trend (soweit Datenpunkte reichen)
            yoy_series = []
            for i in range(12, len(cpi)):
                base = cpi[i-12][1]
                if base:
                    yoy_series.append((cpi[i][0], round((cpi[i][1] / base - 1) * 100, 2)))
            z, p = _z_and_p(yoy_series) if len(yoy_series) >= 20 else (None, None)
            result["core_cpi_yoy"] = {
                "label":      "US Core CPI YoY (ex Food & Energy, %)",
                "current":    yoy_pct,
                "date":       cpi[-1][0],
                "zscore":     z,
                "percentile": p,
                "n_obs":      len(yoy_series),
                # Grober, haeufig zitierter informeller Referenzbereich (kein
                # Fed-Zielwert fuer CPI — das offizielle Fed-Ziel bezieht sich
                # auf PCE, nicht CPI). Bewusst als "erhoeht" statt hartem
                # Cutoff formuliert.
                "signal":     ("erhöht" if yoy_pct and yoy_pct > 3.0 else "moderat") if yoy_pct is not None else None,
                "ok":         yoy_pct is not None,
            }
            log.info(f"  FRED Core CPI YoY: {yoy_pct}% (Z={z}, P{p})")
    except Exception as e:
        result["core_cpi_yoy"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED Core CPI Fehler: {e}")

    # ── 6. Arbeitslosenrate + Sahm-Rule (offizielle FRED-Serie) ──────────────
    # SAHMREALTIME ist die von Claudia Sahm selbst gepflegte offizielle
    # Berechnung (3M-Schnitt UNRATE vs. Minimum der letzten 12 Monate,
    # Trigger bei >= 0.50 Prozentpunkten) — bewusst NICHT selbst nachgebaut,
    # um keine eigene fehleranfaellige Naeherung einer etablierten,
    # akademisch anerkannten Regel zu riskieren.
    try:
        unrate = _fred_series("UNRATE", limit=36)
        sahm   = _fred_series("SAHMREALTIME", limit=36)
        if unrate:
            result["unemployment"] = {
                "label":        "US Arbeitslosenrate (UNRATE, %)",
                "current":      unrate[-1][1],
                "date":         unrate[-1][0],
                "trend_3m":     round(unrate[-1][1] - unrate[-4][1], 2) if len(unrate) >= 4 else None,
                "sahmRule":     sahm[-1][1] if sahm else None,
                "sahmDate":     sahm[-1][0] if sahm else None,
                "sahmTriggered": bool(sahm and sahm[-1][1] >= 0.50),
                "signal":       ("REZESSIONSSIGNAL (Sahm-Rule ≥0.50)" if sahm and sahm[-1][1] >= 0.50 else "kein Sahm-Trigger"),
                "ok":           True,
            }
            log.info(f"  FRED Arbeitslosenrate: {unrate[-1][1]}% | Sahm-Rule: {sahm[-1][1] if sahm else 'n/v'} — {result['unemployment']['signal']}")
    except Exception as e:
        result["unemployment"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED Arbeitslosenrate/Sahm-Rule Fehler: {e}")

    # ── 7. University of Michigan Consumer Sentiment ─────────────────────────
    try:
        umich = _fred_series("UMCSENT", limit=120)
        if umich:
            z, p = _z_and_p(umich)
            result["consumer_sentiment"] = {
                "label":      "University of Michigan Consumer Sentiment",
                "current":    umich[-1][1],
                "date":       umich[-1][0],
                "zscore":     z,
                "percentile": p,
                "n_obs":      len(umich),
                "signal":     ("sehr schwach" if p is not None and p <= 15 else
                               "sehr stark" if p is not None and p >= 85 else "normal"),
                "ok":         True,
            }
            log.info(f"  FRED UMich Consumer Sentiment: {umich[-1][1]} (Z={z}, P{p})")
    except Exception as e:
        result["consumer_sentiment"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED UMich Consumer Sentiment Fehler: {e}")

    # ── 8. Heavy Truck Sales (10-Monats-Schnitt, Axel-Vorschlag) ─────────────
    # HTRUCKSSAAR = Motor Vehicle Retail Sales: Heavy Weight Trucks (Mio
    # Einheiten, SAAR). Klassischer Fruehindikator (ECRI-nahe Verwendung) —
    # roher Monatswert ist sehr volatil, daher 10M-gleitender Durchschnitt
    # wie von Axel vorgeschlagen; Signal ist die TREND-Richtung des
    # Durchschnitts, nicht der Level (der schwankt stark je Marktzyklus).
    try:
        trucks = _fred_series("HTRUCKSSAAR", limit=36)
        if len(trucks) >= 11:
            ma10_series = []
            for i in range(9, len(trucks)):
                window = [v for _, v in trucks[i-9:i+1]]
                ma10_series.append((trucks[i][0], round(sum(window) / 10, 3)))
            cur_ma  = ma10_series[-1][1]
            prev_ma = ma10_series[-4][1] if len(ma10_series) >= 4 else None  # 3 Monate zurueck
            trend_pct = round((cur_ma / prev_ma - 1) * 100, 2) if prev_ma else None
            result["heavy_truck"] = {
                "label":       "Heavy Truck Sales (10M-Schnitt, Mio Einheiten SAAR)",
                "current":     trucks[-1][1],
                "ma10":        cur_ma,
                "date":        trucks[-1][0],
                "trend_3m_pct": trend_pct,
                "signal":      ("fallend" if trend_pct is not None and trend_pct < -3 else
                                 "steigend" if trend_pct is not None and trend_pct > 3 else "seitwärts"),
                "ok":          True,
            }
            log.info(f"  FRED Heavy Truck Sales: {trucks[-1][1]} (10M-Schnitt {cur_ma}, 3M-Trend {trend_pct}%) — {result['heavy_truck']['signal']}")
    except Exception as e:
        result["heavy_truck"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED Heavy Truck Sales Fehler: {e}")

    # ── 9. OECD Composite Leading Indicator (USA) ────────────────────────────
    # USALOLITOAASTSAM = OECD CLI, Amplitude-Adjusted, ueber FRED gespiegelt
    # (kein direkter OECD-Scrape noetig). Offizielle OECD-Interpretation ist
    # eine Quadranten-Logik aus Level ggue. 100 (Baseline) UND Richtung
    # (M/M-Aenderung) — Level allein ist nicht aussagekraeftig, deshalb beide
    # Dimensionen im Signal.
    try:
        cli = _fred_series("USALOLITOAASTSAM", limit=36)
        if len(cli) >= 2:
            cur   = cli[-1][1]
            prev  = cli[-2][1]
            rising = cur > prev
            above  = cur > 100
            if above and rising:      quadrant = "EXPANSION (>100, steigend)"
            elif above and not rising: quadrant = "ABSCHWAECHUNG (>100, fallend)"
            elif not above and not rising: quadrant = "KONTRAKTION (<100, fallend)"
            else:                     quadrant = "ERHOLUNG (<100, steigend)"
            # Numerischer Quadranten-Score fuer MCM-Signal-Auswertung (s.
            # _MCM_SIGNAL_RULES["oecd_cli_score"]): +1 je "gutem" Merkmal
            # (>100, steigend), -1 je "schlechtem" — Bereich -2..+2.
            quadrant_score = (1 if above else -1) + (1 if rising else -1)
            result["oecd_cli"] = {
                "label":    "OECD Composite Leading Indicator USA (Amplitude Adjusted)",
                "current":  cur,
                "date":     cli[-1][0],
                "rising":   rising,
                "above100": above,
                "quadrantScore": quadrant_score,
                "signal":   quadrant,
                "ok":       True,
            }
            log.info(f"  FRED OECD CLI: {cur} ({'steigend' if rising else 'fallend'}) — {quadrant}")
    except Exception as e:
        result["oecd_cli"] = {"ok": False, "reason": str(e)[:100]}
        log.warning(f"  FRED OECD CLI Fehler: {e}")

    result["ok"] = any(v.get("ok") for k, v in result.items() if isinstance(v, dict))
    return result


def fetch_move_index() -> dict:
    """MOVE Index (Treasury-Volatilität, Renten-VIX) via yfinance ^MOVE.
    Z-Score über 252 Handelstage."""
    import statistics
    try:
        raw = yf.download("^MOVE", period="15mo", interval="1d",
                          auto_adjust=True, progress=False)
        close = raw["Close"].dropna()
        if hasattr(close, 'squeeze'):
            close = close.squeeze()
        # BUGFIX (16.08.2026, im Rahmen der MCM-Paritaets-Verifikation gefunden):
        # squeeze() kann bei nur 1 verbleibendem Datenpunkt zu einem nackten
        # numpy.float64-Skalar kollabieren (kein Series/Array mehr) — .values
        # existiert dann nicht, AttributeError. War durch das try/except der
        # Funktion bereits fehlerisoliert (kein Absturz des Gesamtlaufs), aber
        # mit kryptischer Fehlermeldung statt klarer Diagnose. Klarer Reason-Text
        # statt rohem AttributeError.
        if not hasattr(close, 'values'):
            return {"ok": False, "reason": f"squeeze() lieferte Skalar statt Series (nur 1 Rohdatenpunkt von yfinance?) — Wert: {close}"}
        vals = [float(v) for v in close.values[-252:]]
        if len(vals) < 20:
            return {"ok": False, "reason": f"nur {len(vals)} Werte"}
        cur = vals[-1]
        mean = statistics.mean(vals)
        stdev = statistics.stdev(vals)
        z = round((cur - mean) / stdev, 2) if stdev > 0 else 0.0
        s = sorted(vals)
        below = sum(1 for v in s if v < cur)
        equal = sum(1 for v in s if v == cur)
        p = round((below + equal / 2) / len(s) * 100)
        signal = ("STRESS" if cur > 130 else "erhöht" if cur > 110 else "ruhig")
        log.info(f"  MOVE Index: {cur:.1f} (Z={z}, P{p}) — {signal}")
        return {
            "label":      "MOVE Index (Treasury-Volatilität)",
            "current":    round(cur, 1),
            "zscore":     z,
            "percentile": p,
            "n_days":     len(vals),
            "signal":     signal,
            "ok":         True,
        }
    except Exception as e:
        log.warning(f"  MOVE Index nicht verfügbar: {e}")
        return {"ok": False, "reason": str(e)[:100]}


def fetch_vvix_skew_live():
    """VVIX/SKEW Live-Einzelwert-Fetch (31.08.2026, Priorität 2 aus
    Übergabeprotokoll 30.08. §8/§4.3 — Kanonisierungs-Pendant zu
    fetch_vix_term()).

    Hintergrund: der 30.08.-Root-Cause-Fund (§4.2) betraf ALLE drei Serien
    VIX/VVIX/SKEW gemeinsam (4-Symbol-Intersection-Bug in
    fetch_mse_history()) — der fetch_mse_history()-Fix selbst schützt seither
    alle drei gleichermaßen. Aber nur VIX bekam zusätzlich eine unabhängige
    Live-Einzelwert-Kanonisierung (calc_macro_zscores(), s.o.) — VVIX/SKEW
    hingen für 'current' weiterhin ausschließlich an vals[-1] der
    252T-Historie aus fetch_mse_history(), ohne unabhängige Gegenprobe.
    Bewusst als eigene, schlanke Funktion (nicht in fetch_vix_term()
    integriert) — anderer Symbolkreis, kein Ratio/Spread/Contango-Konzept
    nötig, nur ein Einzelwert je Symbol. Rückgabe None bei Fehler, analog
    fetch_vix_term() — Aufrufer muss None-Fall behandeln (s.
    calc_macro_zscores()).
    """
    try:
        vvix = yf.download("^VVIX", period="5d", auto_adjust=True, progress=False)
        skew = yf.download("^SKEW", period="5d", auto_adjust=True, progress=False)
        vvix_close = vvix["Close"]
        skew_close = skew["Close"]
        if hasattr(vvix_close, "squeeze"): vvix_close = vvix_close.squeeze()
        if hasattr(skew_close, "squeeze"): skew_close = skew_close.squeeze()
        vvix_val = float(vvix_close.dropna().iloc[-1]) if hasattr(vvix_close, "dropna") else float(vvix_close)
        skew_val = float(skew_close.dropna().iloc[-1]) if hasattr(skew_close, "dropna") else float(skew_close)
        log.info(f"  VVIX (Live): {vvix_val:.2f} | SKEW (Live): {skew_val:.2f}")
        return {"vvix": round(vvix_val, 2), "skew": round(skew_val, 2)}
    except Exception as e:
        log.warning(f"  VVIX/SKEW Live-Fetch nicht verfügbar: {e}")
    return None


def fetch_vix_term():
    """VIX Term Structure via Yahoo Finance."""
    try:
        vix   = yf.download("^VIX",  period="5d", auto_adjust=True, progress=False)
        vix3m = yf.download("^VIX3M", period="5d", auto_adjust=True, progress=False)
        # yfinance kann MultiIndex zurueckgeben — flatten
        vix_close  = vix["Close"]
        vix3m_close = vix3m["Close"]
        if hasattr(vix_close, "squeeze"):  vix_close  = vix_close.squeeze()
        if hasattr(vix3m_close,"squeeze"): vix3m_close = vix3m_close.squeeze()
        # squeeze() kann bei Einzelwert (Wochenende) einen numpy.float64-Skalar
        # zurueckgeben — der hat kein .dropna(). Fallback: direkt float().
        vix_val   = float(vix_close.dropna().iloc[-1]) if hasattr(vix_close,   "dropna") else float(vix_close)
        vix3m_val = float(vix3m_close.dropna().iloc[-1]) if hasattr(vix3m_close, "dropna") else float(vix3m_close)
        spread   = round(vix3m_val - vix_val, 2)
        contango = spread > 0
        log.info(f"  VIX: {vix_val:.2f} | VIX3M: {vix3m_val:.2f} | Spread: {spread:+.2f} | {'CONTANGO' if contango else 'BACKWARDATION'}")
        return {
            "vix":          round(vix_val, 2),
            "vix3m":        round(vix3m_val, 2),
            "spread":       spread,
            # KONVENTION-KLARHEIT (SWOT №33, 07.08.2026):
            # ratio         = VIX/VIX3M  (<1 = Contango = gesund) — Legacy-Feld, bleibt für Kompatibilität
            # ratio_3m_spot = VIX3M/VIX  (>1 = Contango = gesund) — MSE-Konvention (Regime-Klassifikation)
            # NIEMALS ratio direkt für Regime-Schwellen verwenden → immer ratio_3m_spot
            "ratio":        round(vix_val / vix3m_val, 3),
            "ratio_3m_spot": round(vix3m_val / vix_val, 3),
            "structure":    "CONTANGO" if contango else "BACKWARDATION",
            "signal":       "NORMAL" if contango and vix_val / vix3m_val < 0.90 else
                            "ERHÖHT" if contango else "STRESS",
        }
    except Exception as e:
        log.warning(f"  VIX Term nicht verfügbar: {e}")
    return None

# ── CLOUDFLARE KV UPLOAD ──────────────────────────────────────────────────────


def calc_ratio_signal(hist_data: dict, sym_a: str, sym_b: str, label: str) -> dict:
    """Generisches Ratio-Rotationssignal aus zwei bereits geladenen ETF-Serien
    (17.08.2026, Axel-Anfrage — Konjunktur-Indikatoren). Verwendet fuer:
      - Consumer Staples (XLP) vs. Discretionary (XLY): defensiv vs. zyklisch,
        korreliert laut Axel mit SPX-Regime (Staples-Outperformance = Risk-Off)
      - Growth (IWF) vs. Value (IWD)

    Beide Ticker liegen bereits im Ticker-Universum (yfinance-Batch), daher
    KEIN zusaetzlicher API-Call noetig — reine Nachberechnung aus hist_data,
    identisch im Muster zur bestehenden Sektor-RS-Berechnung (5b).

    Signal ist bewusst trend-/momentumbasiert (5T vs. 20T-Ratio-Veraenderung),
    nicht levelbasiert — ein Ratio-Level allein (z.B. "XLP/XLY = 0.42") hat
    keine feste, allgemein anerkannte Interpretationsschwelle; die RICHTUNG
    der Ratio-Bewegung (steigend = Rotation in a, fallend = Rotation in b)
    ist die etablierte Lesart.
    """
    a_data = hist_data.get(sym_a)
    b_data = hist_data.get(sym_b)
    if a_data is None or b_data is None or len(a_data) < 21 or len(b_data) < 21:
        return {"ok": False, "reason": f"{sym_a}/{sym_b} Daten fehlen oder zu kurz"}
    try:
        a_close = list(a_data["Close"].dropna())
        b_close = list(b_data["Close"].dropna())
        n = min(len(a_close), len(b_close))
        a_close, b_close = a_close[-n:], b_close[-n:]

        ratio_now = a_close[-1] / b_close[-1]
        ratio_5   = a_close[-6]  / b_close[-6]  if n >= 6  else None
        ratio_20  = a_close[-21] / b_close[-21] if n >= 21 else None
        ratio_60  = a_close[-61] / b_close[-61] if n >= 61 else None

        chg_5  = round((ratio_now / ratio_5  - 1) * 100, 2) if ratio_5  else None
        chg_20 = round((ratio_now / ratio_20 - 1) * 100, 2) if ratio_20 else None
        chg_60 = round((ratio_now / ratio_60 - 1) * 100, 2) if ratio_60 else None

        trend = "steigend" if chg_5 is not None and chg_20 is not None and chg_5 > chg_20 else "fallend"

        return {
            "label":   label,
            "symA":    sym_a, "symB": sym_b,
            "ratio":   round(ratio_now, 4),
            "chg5d":   chg_5, "chg20d": chg_20, "chg60d": chg_60,
            "trend":   trend,
            "ok":      True,
        }
    except Exception as e:
        return {"ok": False, "reason": str(e)[:120]}


def classify_regime_v2(vix, vix3m, gex):
    """regime_v2 (validiert 23.08.2026, s. REGIME-BACKTEST-VALIDIERUNG.md
    Nachtrag): v1-Formel (VIX3M/VIX-Ratio + VIX-Level) + GEX<0-Override,
    NUR wenn v1 BULL_FRAGILE/BULL_QUIET sagt. Ersetzt market_regime_str
    UND determine_mse_regime() als einzige Regime-Quelle (Server + Client
    nutzen ab jetzt dieselbe Formel, s. ko-market-state.js).

    Returns: (regime_str, ratio) -- ratio fuer Logging/Diagnose.
    """
    if vix is None or vix3m is None or vix <= 0:
        return "NEUTRAL", None

    ratio = round(vix3m / vix, 3)

    if ratio < 0.98:
        regime = "STRESS_UNSTABLE"
    elif ratio < 1.05:
        regime = "POST_PANIC_REVERSION"
    else:
        regime = "BULL_FRAGILE" if vix > 25 else "BULL_QUIET"
        # GEX<0-Override: nur bei BULL_*, ueberschreibt zu STRESS_UNSTABLE
        if gex is not None and gex < 0:
            regime = "STRESS_UNSTABLE"

    return regime, ratio


def calc_regime_history_flag(mse_history: dict, current_regime: str) -> dict:
    """Regime-History-Flag (Backlog №29, 07.08.2026) — Übergangsvektor für den MSE.

    Löst das Zustandslosigkeits-Problem: zwei Tage mit gleichem VIX3M/VIX-Ratio
    können fundamental verschiedene Marktphasen sein (Erholung aus Stress vs.
    Abschwächung aus Bull). Dieser Flag macht den Übergangsvektor explizit.

    Architektur (ML_KONZEPT.md §3b): Brücke bis MCM-HMM ab ~01.10.2026.
    Dann: regelbasierter vector wird durch P(state_0..3) aus GaussianHMM ersetzt.

    Input:
        mse_history   : Ausgabe von fetch_mse_history() — enthält vixRatio + dates
        current_regime: heutiger market_regime_str (BULL_QUIET / BULL_FRAGILE /
                        POST_PANIC_REVERSION / STRESS_UNSTABLE)

    Output-Schema:
        {
          "current":        str,   # aktuelles MSE-Regime
          "vector":         str,   # RECOVERING | DETERIORATING | STABLE | UNKNOWN
          "consecutive":    int,   # Tage im aktuellen Regime in Folge
          "stressDaysAgo":  int|None,  # Handelstage seit letztem STRESS_UNSTABLE
          "prevRegimes":    list,  # letzten 5 Regime-Labels (historisch, ältestes zuerst)
          "ratioTrend":     str,   # RISING | FALLING | FLAT (VIX3M/VIX-Ratio-Trend, 5T)
          "method":         str,   # "rule_based_v1" (ab HMM: "hmm_v1")
        }
    """
    unknown = {
        "current": current_regime, "vector": "UNKNOWN", "consecutive": 1,
        "stressDaysAgo": None, "prevRegimes": [], "ratioTrend": "UNKNOWN",
        "method": "rule_based_v1",
    }

    if not mse_history or not current_regime:
        return unknown

    ratios = mse_history.get("vixRatio") or []
    dates  = mse_history.get("dates") or []

    if len(ratios) < 3 or len(dates) < 3:
        return unknown

    # ── Regime-Labels aus vixRatio-Historie rekonstruieren ──────────────────
    # Gleiche Logik wie in main() (Z.7363-7389): VIX-Niveau nicht verfügbar
    # in mse_history → Vereinfachung: BULL_QUIET/BULL_FRAGILE nicht unterschieden,
    # beide als BULL zusammengefasst für den Übergangsvektor (ausreichend für vector)
    def _ratio_to_regime(r):
        if r is None:         return None
        if r < 0.98:          return "STRESS_UNSTABLE"
        if r < 1.05:          return "POST_PANIC_REVERSION"
        return "BULL"  # BULL_QUIET oder BULL_FRAGILE — für Vektor-Zwecke äquivalent

    hist_labels = [_ratio_to_regime(r) for r in ratios]
    hist_labels = [l for l in hist_labels if l is not None]

    if not hist_labels:
        return unknown

    # Aktuelles Regime für Vergleich normalisieren (BULL_QUIET/BULL_FRAGILE → BULL)
    cur_norm = "BULL" if current_regime in ("BULL_QUIET", "BULL_FRAGILE") else current_regime

    # ── consecutive: wie viele Tage schon im aktuellen Regime? ──────────────
    consecutive = 1
    for label in reversed(hist_labels[:-1]):  # rückwärts, ohne heute
        if label == cur_norm:
            consecutive += 1
        else:
            break

    # ── prevRegimes: letzten 5 Labels vor heute (für Kontext) ───────────────
    prev_regimes = hist_labels[-6:-1] if len(hist_labels) >= 6 else hist_labels[:-1]

    # ── stressDaysAgo: Handelstage seit letztem STRESS_UNSTABLE ─────────────
    stress_days_ago = None
    for i, label in enumerate(reversed(hist_labels[:-1])):
        if label == "STRESS_UNSTABLE":
            stress_days_ago = i + 1
            break

    # ── ratioTrend: Steigung des VIX3M/VIX-Ratio über letzte 5 Tage ────────
    recent_ratios = [r for r in ratios[-5:] if r is not None]
    if len(recent_ratios) >= 3:
        delta = recent_ratios[-1] - recent_ratios[0]
        if   delta >  0.02: ratio_trend = "RISING"
        elif delta < -0.02: ratio_trend = "FALLING"
        else:               ratio_trend = "FLAT"
    else:
        ratio_trend = "UNKNOWN"

    # ── vector: Übergangsvektor ──────────────────────────────────────────────
    # Kernlogik: woher kommt das aktuelle Regime?
    #
    # RECOVERING:    Vorher STRESS_UNSTABLE, jetzt POST_PANIC/BULL, Ratio steigt
    # DETERIORATING: Vorher BULL, jetzt POST_PANIC/STRESS, Ratio fällt
    # STABLE:        Schon ≥5 Tage im gleichen Regime, keine klare Richtung
    # UNKNOWN:       Nicht eindeutig klassifizierbar

    vector = "UNKNOWN"

    recent_prev = hist_labels[-4:-1] if len(hist_labels) >= 4 else hist_labels[:-1]
    had_stress_recently = any(l == "STRESS_UNSTABLE" for l in recent_prev[-3:])
    had_bull_recently   = any(l == "BULL" for l in recent_prev[-3:])

    if consecutive >= 5:
        vector = "STABLE"
    elif cur_norm in ("POST_PANIC_REVERSION", "BULL") and had_stress_recently:
        # Markt erholt sich aus Stress
        vector = "RECOVERING"
    elif cur_norm in ("POST_PANIC_REVERSION", "STRESS_UNSTABLE") and had_bull_recently:
        # Markt schwächt sich ab aus Bull
        vector = "DETERIORATING"
    elif ratio_trend == "RISING" and cur_norm in ("POST_PANIC_REVERSION", "BULL"):
        vector = "RECOVERING"
    elif ratio_trend == "FALLING" and cur_norm in ("POST_PANIC_REVERSION", "STRESS_UNSTABLE"):
        vector = "DETERIORATING"
    elif ratio_trend == "FLAT" and consecutive >= 3:
        vector = "STABLE"

    result = {
        "current":       current_regime,
        "vector":        vector,
        "consecutive":   consecutive,
        "stressDaysAgo": stress_days_ago,
        "prevRegimes":   prev_regimes,
        "ratioTrend":    ratio_trend,
        "method":        "rule_based_v1",
    }
    log.info(
        f"  Regime-History-Flag: vector={vector} | consecutive={consecutive}T "
        f"| ratioTrend={ratio_trend} | stressDaysAgo={stress_days_ago}"
    )
    return result


def fetch_mse_history(days: int = 30) -> dict:
    """Laedt 30-Tage-History fuer VVIX, SKEW, VIX, VIX3M fuer MSE Z-Score Normalisierung."""
    result = {"vvix": [], "skew": [], "vix": [], "vixRatio": [], "dates": []}
    try:
        # BUGFIX (19.08.2026, Axel-Deep-Debug-Anfrage — Bug 1/3 Root-Cause).
        # HISTORIE DER FEHLVERSUCHE (fuer spaetere Nachvollziehbarkeit):
        # 1) period=f"{days+5}d" (nicht-kanonischer String) — lieferte pro
        #    Symbol 225-257 Zeilen, aber Fenster eingefroren bei 2026-07-17,
        #    unabhaengig vom Laufdatum (22.07./01.08./19.08. identisch).
        # 2) start=/end= mit taeglich neu berechneten echten Kalenderdaten
        #    (Annahme: Yahoo/CDN-Caching an die Request-Signatur gebunden)
        #    — GHA-Log nach Deploy zeigte weiterhin IDENTISCHE Werte
        #    (VVIX 104.87/SKEW 147.28/Ratio 1.094). These widerlegt.
        # ECHTE URSACHE (gefunden via Abgleich mit analysis/voranalyse_
        # regime.py::fetch_yf_series(), dort bereits am 18.08.2026 im
        # Rahmen des Backtests geloest): `yf.download()` (modulweite
        # Funktions-API) ist fuer diese CBOE-Sonderindizes (^VVIX/^SKEW/
        # ^VIX3M) strukturell unzuverlaessig — liefert oft nur 1 Zeile
        # unabhaengig vom Parameter-Format. `yf.Ticker(sym).history(...)`
        # (objektorientierte API, anderer Code-Pfad in yfinance) liefert
        # dagegen zuverlaessig die volle Historie (dort verifiziert: 3826
        # Zeilen ^VIX3M via Ticker().history() vs. 1 Zeile via download()).
        # Daher hier auf dieselbe, bereits bewaehrte API umgestellt.
        _start_dt = datetime.now(timezone.utc).date() - timedelta(days=days + 5)
        closes = {}
        for sym in ["^VVIX", "^SKEW", "^VIX", "^VIX3M"]:
            try:
                raw_sym = yf.Ticker(sym).history(start=_start_dt, auto_adjust=True)
                s = raw_sym["Close"].dropna()
                if hasattr(s, 'squeeze'):
                    s = s.squeeze()
                if not hasattr(s, 'index'):
                    # squeeze() auf Einzelwert kollabiert (analog fetch_move_index-Bug)
                    log.warning(f"  MSE History {sym}: squeeze() lieferte Skalar, uebersprungen")
                    closes[sym] = None
                    continue
                if hasattr(s.index, 'tz') and s.index.tz is not None:
                    s.index = s.index.tz_localize(None)
                if hasattr(s.index, 'normalize'):
                    s.index = s.index.normalize()
                closes[sym] = s
                log.info(f"  MSE History Rohdaten {sym}: {len(s)} Tage (Einzel-Download)")
            except Exception as _ce:
                log.warning(f"  MSE History {sym} Fehler: {_ce}")
                closes[sym] = None

        if closes["^VIX"] is None:
            log.warning("  MSE History: VIX nicht verfuegbar — Historie nicht nutzbar")
            return result
        # BUGFIX (19.08.2026, Fortsetzung desselben Tages — Regression durch
        # start=/end=-Fix oben): ^VIX3M lieferte mit expliziten Datumsangaben
        # teils nur 1 Zeile (squeeze() kollabiert zu Skalar), waehrend
        # ^VVIX/^SKEW/^VIX zuverlaessig 171-172 Tage lieferten — derselbe
        # Sonderfall wie beim 16.08.-Fix, nur diesmal bei start=/end= statt
        # period=. VORHER: harter Abbruch (return leeres result), wenn
        # VIX3M fehlte — das machte VVIX/SKEW/VIX-Historie kaputt, obwohl
        # nur VIX3M betroffen war. JETZT: VIX3M ist optional, nur vixRatio
        # wird dann NICHT berechnet (None) — vvix_z20/skew_pct20/gex_z20/
        # dix_z20 (die fuer determine_mse_regime() relevanten Werte) bleiben
        # nutzbar. Der AKTUELLE vixRatio-Wert kommt ohnehin separat und
        # zuverlaessig aus fetch_vix_term() (LIVE-Einzelwert, nicht History).
        if closes["^VIX3M"] is None:
            log.warning("  MSE History: VIX3M nicht verfuegbar — vixRatio-Historie wird uebersprungen, VVIX/SKEW/VIX bleiben nutzbar")

        # FIX (30.08.2026, Axel-Fund — Single-Source-of-Truth-Bruch im Live-
        # Betrieb nachgewiesen): Die Kern-Schnittmenge fuer VIX/VVIX/SKEW wurde
        # bisher GEGEN ALLE VIER Symbole gebildet, obwohl ^VIX3M nur fuer
        # vixRatio gebraucht wird. Konkreter Vorfall (Lauf 29.08.2026,
        # 10:25 UTC): ^VIX3M lieferte nur 147 Tage waehrend ^VVIX/^SKEW/^VIX
        # 176-177 Tage hatten — die alte for-Schleife zog dadurch VIX/VVIX/SKEW
        # faelschlich auf ^VIX3Ms kuerzeres, aelteres gemeinsames Enddatum
        # zurueck (VIX zeigte 18.77 statt des tatsaechlichen aktuellen
        # Schlusskurses 14.43 — 30% Abweichung, direkt in KI-Prompts gelandet).
        # JETZT: Kern-Schnittmenge nur noch ueber VIX/VVIX/SKEW; ^VIX3M/vixRatio
        # bekommt eine eigene, EIGENSTAENDIGE Tag-fuer-Tag-Zuordnung weiter
        # unten und kann VIX/VVIX/SKEW nicht mehr beeinflussen — unabhaengig
        # davon, wie kurz oder lueckenhaft ^VIX3M an einem beliebigen Tag ist.
        common_idx = closes["^VIX"].index
        for sym in ["^VVIX", "^SKEW"]:
            if closes[sym] is not None:
                common_idx = common_idx.intersection(closes[sym].index)

        common_idx = common_idx[-days:]
        log.info(f"  MSE History Kern-Schnittmenge (VIX/VVIX/SKEW, ohne VIX3M): {len(common_idx)} gemeinsame Tage")

        dates  = [str(d.date()) for d in common_idx]
        vvix   = [round(float(closes["^VVIX"].loc[d]), 2) if closes["^VVIX"] is not None else None for d in common_idx]
        skew   = [round(float(closes["^SKEW"].loc[d]), 2) if closes["^SKEW"] is not None else None for d in common_idx]
        vix    = [round(float(closes["^VIX"].loc[d].squeeze() if hasattr(closes["^VIX"].loc[d],"squeeze") else closes["^VIX"].loc[d]), 2)  for d in common_idx]

        # vixRatio: eigene Tag-fuer-Tag-Zuordnung gegen den VIX3M-eigenen Index,
        # NICHT mehr Teil der oben gebildeten Kern-Schnittmenge. Fehlt VIX3M an
        # einem einzelnen Tag, wird nur der Ratio-Wert dieses einen Tages None
        # (von _entry() beim spaeteren Z-Score/Mean ohnehin herausgefiltert) —
        # nie mehr die gesamte VIX/VVIX/SKEW-Historie.
        if closes["^VIX3M"] is not None:
            _vix3m_idx = closes["^VIX3M"].index
            ratio = []
            for i, d in enumerate(common_idx):
                if d in _vix3m_idx:
                    _v3m = float(closes["^VIX3M"].loc[d].squeeze() if hasattr(closes["^VIX3M"].loc[d], "squeeze") else closes["^VIX3M"].loc[d])
                    ratio.append(round(_v3m / vix[i], 3) if vix[i] and vix[i] > 0 else None)
                else:
                    ratio.append(None)
            _n_ratio_ok = sum(1 for r in ratio if r is not None)
            if _n_ratio_ok < len(common_idx):
                log.warning(f"  MSE History: VIX3M deckt nur {_n_ratio_ok}/{len(common_idx)} Kern-Tage ab — "
                            f"vixRatio an den uebrigen Tagen None, VIX/VVIX/SKEW davon NICHT betroffen (s. Fix 30.08.2026)")
        else:
            ratio = [None for _ in common_idx]

        result = {"vvix": vvix, "skew": skew, "vix": vix, "vixRatio": ratio, "dates": dates}
        log.info(f"  MSE History: {len(dates)} Tage | VVIX: {vvix[-1]} | SKEW: {skew[-1] if skew[-1] else chr(8212)} | VIX: {vix[-1]} | Ratio: {ratio[-1]}")
    except Exception as e:
        log.warning(f"  MSE History nicht verfuegbar: {e}")
    return result


def _json_safe(obj): return (None if isinstance(obj, float) and (obj != obj or obj in (float("inf"), float("-inf"))) else ({k: _json_safe(v) for k, v in obj.items()} if isinstance(obj, dict) else ([_json_safe(v) for v in obj] if isinstance(obj, (list, tuple)) else obj)))  # ERGAENZT 09.09.2026: NaN/Infinity -> None, s. Fund Public-Digest-Pipeline-Test

def push_to_cloudflare_kv(data, key="master_market_data", retries=1):
    """Pusht JSON-Daten in Cloudflare KV. Mit einem Retry bei transienten Fehlern
    (Fix 30.06.2026: der separate "options_watchlist"-Key schlug gelegentlich
    schweigend fehl, obwohl der Hauptlauf erfolgreich war — Frontend liest seitdem
    primär aus dem eingebetteten master_market_data.optionsWatchlist, dieser Retry
    erhöht zusätzlich die Robustheit des separaten Legacy-Keys)."""
    account_id = os.environ.get("CF_ACCOUNT_ID")
    api_token  = os.environ.get("CF_API_TOKEN")
    ns_id      = os.environ.get("CF_KV_NS_ID")

    if not all([account_id, api_token, ns_id]):
        log.warning("CF-Credentials fehlen — KV-Upload übersprungen.")
        log.info("  Setze: CF_ACCOUNT_ID, CF_API_TOKEN, CF_KV_NS_ID als Umgebungsvariablen.")
        return False

    # Kein URL-Encoding des Keys: identisch zu _kv_url() in tr_layer.py, das
    # seit Wochen tr:snap:*/tr:eval:* mit rohen Doppelpunkten schreibt und liest.
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/storage/kv/namespaces/{ns_id}/values/{key}"
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type":  "application/json",
    }
    payload = json.dumps(_json_safe(data), ensure_ascii=False)
    log.info(f"  Upload zu Cloudflare KV ({len(payload)/1024:.1f} KB)... key={key}")

    attempt = 0
    while attempt <= retries:
        attempt += 1
        try:
            r = requests.put(url, headers=headers, data=payload.encode("utf-8"), timeout=30)
            if r.status_code in (200, 201):
                log.info(f"  ✅ KV-Upload erfolgreich! (key={key}, Versuch {attempt})")
                return True
            else:
                log.error(f"  ❌ KV-Upload fehlgeschlagen (key={key}, Versuch {attempt}): {r.status_code} — {r.text[:200]}")
        except Exception as e:
            log.error(f"  ❌ KV-Upload Exception (key={key}, Versuch {attempt}): {e}")
        if attempt <= retries:
            time.sleep(2)
    return False


# ══════════════════════════════════════════════════════════════════════════
# v5.50.0 (#112): KANONISCHES MORNING BRIEFING JE HANDELSTAG
# Regeln (Entscheidung Axel 11.12.2026, Variante A):
#   1. Den kanonischen Tagesstand daily_market_snapshot:<R> schreibt nur der erste
#      vollstaendige und validierte Lauf nach Handelsschluss des Handelstags R.
#      Danach ist er unveraenderlich (write-once).
#   2. Jeder spaetere Lauf fuer denselben R schreibt nur daily_market_snapshot:late:<R>:<Lauf>
#      (<Lauf> = meta.generated ohne Trennzeichen, dazu GITHUB_RUN_ID).
#   3. Ein unvollstaendiger/fehlerhafter Lauf belegt den kanonischen Stand nicht; er
#      schreibt daily_market_snapshot:rejected:<R>:<Lauf> mit Grund.
#   4. Ein spaeterer Lauf ueberschreibt den kanonischen Stand nie, auch mit besseren Daten.
#   5. R und "nach Handelsschluss" nach exakt derselben Regel wie workers/ko-watchdog/
#      ko-watchdog.js (referenceTradingDay, SESSION_CUTOFF_HHMM "21:30", US_HOLIDAYS).
# Der Lese-Schluessel daily_market_snapshot (Client, ko-sync /public/daily_market_snapshot,
# snapshot_reader.py) ist eine Kopie des juengsten kanonischen Stands; er bewegt sich nur
# vorwaerts (nie auf einen aelteren Referenztag).
# Restrisiko: Workers KV kennt kein atomares "anlegen, falls nicht vorhanden". Absicherung:
# Workflow-concurrency (keine parallelen Laeufe), zweite Pruefung ueber den Lese-Schluessel,
# Abstand zwischen zwei Schreibzeitpunkten >= Laufdauer bis zum Briefing (~8 min).
# daily_market_snapshot_us wird nicht mehr geschrieben (Client-Funktion seit v510 entfernt).
# ══════════════════════════════════════════════════════════════════════════

NYSE_SESSION_CUTOFF_UTC = "21:30"   # = SESSION_CUTOFF_HHMM in ko-watchdog.js
BRIEFING_KEY = "daily_market_snapshot"


def _nyse_is_trading_day(d):
    """d: datetime.date. Wie isTradingDayUTC() in ko-watchdog.js."""
    return d.weekday() < 5 and d.isoformat() not in NYSE_HOLIDAYS


def _reference_trading_day(now_utc):
    """Letzter NYSE-Handelstag, dessen Sitzung zum Zeitpunkt now_utc (aware, UTC) beendet
    ist. Zeilengleich mit referenceTradingDay() in ko-watchdog.js: vor 21:30 UTC gilt der
    Vortag als Kandidat, dann rueckwaerts (max. 14 Schritte) bis zum Handelstag."""
    from datetime import timedelta as _td, timezone as _tz
    now_utc = now_utc.astimezone(_tz.utc)
    d = now_utc.date()
    if now_utc.strftime("%H:%M") < NYSE_SESSION_CUTOFF_UTC:
        d -= _td(days=1)
    for _ in range(14):
        if _nyse_is_trading_day(d):
            break
        d -= _td(days=1)
    return d.isoformat()


def _parse_iso_utc(s):
    """'YYYY-MM-DDTHH:MM:SSZ' -> aware datetime; sonst None. Gleiches Format wie isIsoUtc() in
    ko-watchdog.js (ohne Sekundenbruchteile; REVIEW-01 3.3)."""
    from datetime import datetime as _dt, timezone as _tz
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", s):
        return None
    try:
        return _dt.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_tz.utc)
    except ValueError:
        return None


def _briefing_validation(snap_result, master, ref_day):
    """Gruende, warum ein Lauf den kanonischen Stand NICHT belegen darf (leer = zulaessig).
    Vollstaendig und validiert heisst (REVIEW-01 Punkt 4):
      - Briefing erzeugt (ok) und Text nicht leer;
      - meta.generated im Watchdog-Format und >= R T21:30Z;
      - meta.last_trading_day == R und meta.last_trading_day_source == "spy" (Rueckfall auf
        date.today() wird abgewiesen, #107);
      - SPY-Datensatz in master.tickers: _lastCloseDate == R und _lastRowIncomplete False
        (dieselbe Kurszeile, die D26 bewertet; REVIEW-03);
      - D26/D27-Diagnose vorhanden und unauffaellig: data_integrity.schema gesetzt,
        lastRowIncomplete.spy ist ausdruecklich False (None = Diagnose fehlt), flags leer
        (weder LAST_ROW_INCOMPLETE noch LABEL_AHEAD_OF_TICKER_DATA)."""
    meta = (master or {}).get("meta") or {}
    snap_result = snap_result or {}
    reasons = []
    if not snap_result.get("ok"):
        reasons.append(f"Briefing nicht erzeugt ({snap_result.get('reason')})")
    elif not str(snap_result.get("briefing") or "").strip():
        reasons.append("Briefing-Text leer")
    gen = _parse_iso_utc(meta.get("generated"))
    if gen is None:
        reasons.append(f"meta.generated unlesbar ({meta.get('generated')!r})")
    elif gen.strftime("%Y-%m-%dT%H:%M:%SZ") < f"{ref_day}T{NYSE_SESSION_CUTOFF_UTC}:00Z":
        reasons.append(f"Lauf vor Handelsschluss von {ref_day}")
    if str(meta.get("last_trading_day") or "") != ref_day:
        reasons.append(f"letzter Handelstag der Kursdaten {meta.get('last_trading_day')} statt {ref_day}")
    # REVIEW-03: R muss das Datum genau der SPY-Kurszeile sein, die die D26-Diagnose geprueft
    # hat — SPY-Datensatz aus master["tickers"] (process_ticker, gleiche hist_df wie
    # _lastRowIncomplete): _lastCloseDate == R und _lastRowIncomplete ausdruecklich False.
    spy_rec = next((t for t in ((master or {}).get("tickers") or [])
                    if isinstance(t, dict) and t.get("sym") == "SPY"), None)
    if spy_rec is None:
        reasons.append("SPY-Datensatz fehlt in master.tickers")
    else:
        if spy_rec.get("_lastCloseDate") != ref_day:
            reasons.append(f"SPY-Kurszeile vom {spy_rec.get('_lastCloseDate')} statt {ref_day}")
        if spy_rec.get("_lastRowIncomplete") is not False:
            reasons.append(f"SPY _lastRowIncomplete {spy_rec.get('_lastRowIncomplete')!r} statt False")
    if meta.get("last_trading_day_source") != "spy":
        # REVIEW-02: ohne Herkunft "spy" ist last_trading_day == R kein Frische-Nachweis
        # (Rueckfall auf date.today(), #107).
        reasons.append(f"Herkunft last_trading_day {meta.get('last_trading_day_source')!r} statt 'spy'")
    di = meta.get("data_integrity")
    if not isinstance(di, dict) or not di.get("schema"):
        reasons.append("Datenintegritaets-Diagnose fehlt")
    else:
        spy = (di.get("lastRowIncomplete") or {}).get("spy")
        if spy is not False:
            reasons.append("letzte SPY-Tageszeile unvollstaendig (D26)" if spy is True
                           else "SPY-Diagnose fehlt (D26 nicht pruefbar)")
        flags = list(di.get("flags") or [])
        if flags:
            reasons.append(f"Datenintegritaet: {', '.join(flags)}")
    return reasons


def _kv_read(key):
    """('ok', daten) | ('missing', None) | ('error', grund). Unterscheidet 404 von Fehlern,
    damit ein Lesefehler nie als 'noch nicht vorhanden' gilt (Write-once-Schutz)."""
    account_id = os.environ.get("CF_ACCOUNT_ID")
    api_token = os.environ.get("CF_API_TOKEN")
    ns_id = os.environ.get("CF_KV_NS_ID")
    if not all([account_id, api_token, ns_id]):
        return ("error", "CF-Credentials fehlen")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/storage/kv/namespaces/{ns_id}/values/{key}"
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {api_token}"}, timeout=20)
    except Exception as e:
        return ("error", str(e)[:120])
    if r.status_code == 404:
        return ("missing", None)
    if r.status_code != 200:
        return ("error", f"HTTP {r.status_code}")
    try:
        return ("ok", r.json())
    except Exception as e:
        return ("error", f"kein JSON: {str(e)[:80]}")


def _briefing_day_of(content):
    """Referenztag eines gespeicherten Briefings: briefingMeta.referenceDay; bei Altbestand
    (ohne briefingMeta) aus dessen Feld 'generated' nach derselben Regel; sonst None."""
    if not isinstance(content, dict):
        return None
    bm = content.get("briefingMeta") or {}
    if bm.get("referenceDay"):
        return bm["referenceDay"]
    gen = _parse_iso_utc(content.get("generated"))
    return _reference_trading_day(gen) if gen else None


def _run_suffix(run_ts):
    """Eindeutige Laufkennung fuer late/rejected-Schluessel: generated ohne Trennzeichen,
    dazu die GitHub-Run-ID, falls vorhanden (REVIEW-01 Punkt 2.2)."""
    base = re.sub(r"[^0-9TZ]", "", str(run_ts or "")) or "ohne-zeit"
    rid = os.environ.get("GITHUB_RUN_ID")
    att = os.environ.get("GITHUB_RUN_ATTEMPT")
    if rid:
        base = f"{base}-{rid}"
        if att:
            base = f"{base}-{att}"   # REVIEW-02: Wiederholung desselben Laufs
    return base


def publish_daily_snapshot(snap_result, master, kv_read=None, kv_write=None, now_utc=None):
    """v5.50.0 (#112): Morning Briefing nach den Regeln oben ablegen. Gibt Status zurueck.
    kv_read/kv_write/now_utc nur fuer Tests; Standard: _kv_read, push_to_cloudflare_kv.
    R wird aus meta.generated bestimmt (Zeitpunkt der Datenerzeugung), ersatzweise aus now_utc.

    Lese-Schluessel daily_market_snapshot: wird nur geschrieben, wenn sein bisheriger
    Referenztag fehlt, unlesbar oder aelter als R ist — nie mit einem aelteren Tag
    (REVIEW-01 Punkt 2.1) — und immer mit dem kanonischen Inhalt von R."""
    from datetime import datetime as _dt, timezone as _tz
    kv_read = kv_read or _kv_read
    kv_write = kv_write or (lambda data, key: push_to_cloudflare_kv(data, key=key))
    meta = (master or {}).get("meta") or {}
    gen = _parse_iso_utc(meta.get("generated"))
    ref_day = _reference_trading_day(gen or (now_utc or _dt.now(_tz.utc)))
    if ref_day > NYSE_HOLIDAYS_VALID_THROUGH:
        log.warning(f"   [SNAPSHOT] NYSE_HOLIDAYS nur bis {NYSE_HOLIDAYS_VALID_THROUGH} gepflegt — "
                    f"Feiertage danach gelten als Handelstage")
    canon_key = f"{BRIEFING_KEY}:{ref_day}"
    run_ts = meta.get("generated")
    suffix = _run_suffix(run_ts)

    def _tagged(role, reasons=None):
        out = dict(snap_result or {})
        out["briefingMeta"] = {"referenceDay": ref_day, "role": role, "canonicalKey": canon_key,
                               "runGenerated": run_ts, "reasons": reasons or []}
        return out

    def _side(role, reasons):
        key = f"{BRIEFING_KEY}:{role}:{ref_day}:{suffix}"
        ok = bool(kv_write(_tagged(role, reasons), key))
        lvl = log.warning if (role == "rejected" or not ok) else log.info
        lvl(f"   [SNAPSHOT] {role} -> {key}{'' if ok else ' (SCHREIBFEHLER)'}"
            + (f" ({'; '.join(reasons)})" if reasons else ""))
        return {"role": role, "referenceDay": ref_day, "key": key, "written": ok, "reasons": reasons}

    def _update_reader(content):
        """Lese-Schluessel nur vorwaerts bewegen. Rueckgabe: True/False/'unchanged'/'read_error'."""
        r_state, reader = kv_read(BRIEFING_KEY)
        if r_state == "error":
            return "read_error"
        cur = _briefing_day_of(reader) if r_state == "ok" else None
        is_canonical = ((reader or {}).get("briefingMeta") or {}).get("role") == "canonical" \
            if r_state == "ok" else False
        # REVIEW-02: Altbestand ohne kanonische briefingMeta am selben Tag wird ersetzt.
        if cur is not None and (cur > ref_day or (cur == ref_day and is_canonical)):
            return "unchanged"
        return bool(kv_write(content, BRIEFING_KEY))

    reasons = _briefing_validation(snap_result, master, ref_day)
    if reasons:
        return _side("rejected", reasons)

    # REVIEW-02: Laeufe sind durch concurrency zeitlich geordnet, R steigt monoton. Traegt der
    # Lese-Schluessel bereits einen NEUEREN kanonischen Tag, ist dieser Lauf aelter als der
    # veroeffentlichte Stand -> kein kanonischer Schreibvorgang (auch nicht bei 404 fuer R).
    r0_state, r0 = kv_read(BRIEFING_KEY)
    if r0_state == "ok":
        r0_day = _briefing_day_of(r0)
        r0_canon = ((r0 or {}).get("briefingMeta") or {}).get("role") == "canonical"
        if r0_day is not None and r0_canon and r0_day > ref_day:
            return _side("rejected", [f"Referenztag {ref_day} aelter als veroeffentlichter Stand {r0_day}"])

    state, existing = kv_read(canon_key)
    if state == "error":
        return _side("rejected", [f"KV-Pruefung {canon_key} fehlgeschlagen: {existing}"])

    if state == "ok":
        status = _side("late", [])
        status["canonicalGenerated"] = ((existing or {}).get("briefingMeta") or {}).get("runGenerated")
        status["reader"] = _update_reader(existing)   # Reparatur nur mit kanonischem Inhalt
        return status

    # Zweite, unabhaengige Pruefung gegen veraltete Negativ-Lesesicht (KV ist eventual-
    # consistent): Traegt der Lese-Schluessel bereits den Stand von R, gilt R als belegt.
    r_state, reader = kv_read(BRIEFING_KEY)
    if r_state == "ok" and _briefing_day_of(reader) == ref_day and \
            ((reader or {}).get("briefingMeta") or {}).get("role") == "canonical":
        status = _side("late", [])
        status["canonicalGenerated"] = ((reader or {}).get("briefingMeta") or {}).get("runGenerated")
        status["note"] = f"{canon_key} nicht lesbar (404), Lese-Schluessel traegt R bereits"
        return status

    canonical = _tagged("canonical")
    if not kv_write(canonical, canon_key):
        log.warning(f"   [SNAPSHOT] Schreiben {canon_key} fehlgeschlagen — Lese-Schluessel unveraendert")
        return {"role": "write_failed", "referenceDay": ref_day, "key": canon_key, "written": False}
    reader_state = _update_reader(canonical)
    log.info(f"   [SNAPSHOT] kanonisch: {canon_key} (Lese-Schluessel: {reader_state})")
    return {"role": "canonical", "referenceDay": ref_day, "key": canon_key, "written": True,
            "reader": reader_state}


# -- DAILY MARKET SNAPSHOT (v1.0, 13.07.2026) ----------------------------------
# Serverseitiges Morning Briefing - laeuft im Aggregator (GHA, Owner-Kosten).
# Beta-Tester lesen KV-Key "daily_market_snapshot" - kein eigener Anthropic-Call.
# Architektur: Option A (SUITE.md, Sprints) - ein KV-Key, kein neuer Worker.

# ══════════════════════════════════════════════════════════════════════════
# MARKET CONTEXT MODULE (MCM) — Python-Port (14.07.2026)
# ══════════════════════════════════════════════════════════════════════════
# Portiert aus dem Frontend (ko-modules JS), damit generate_daily_snapshot()
# denselben market_context + dieselben Strategie-Gates nutzt wie der Client
# (axel-scanner v322/v323, ko-modules@b70ca70). Grund: Der Cache-First-Pfad
# im Frontend liest DIESES serverseitige Briefing — der MCM-Umbau im JS
# betrifft nur den seltenen Fallback-Pfad ohne KV-Cache-Hit. Ohne diesen
# Python-Port wäre der ganze MCM-Sprint für den Regelfall wirkungslos.
#
# VERSIONS-LOCK (kein automatischer Sync, manueller Abgleich nötig):
#   Diese Tabellen sind eine 1:1-Portierung von:
#   - ko-modules/ko-market-state.js v2.1 (STRATEGY-Regime-Tabellen,
#     CONTEXT_DOWNGRADE_RULES) — Commit b70ca70
#   - ko-modules/ko-indicators.json v2.1.0 (signalRules, Calendar-Faktoren)
#   Bei Änderungen an einer Seite MUSS die andere manuell nachgezogen werden.
#   Kein gemeinsames Build-Artefakt vorhanden (JS/Python-Sprachgrenze).

# ── signalRules: Schwellwerte -> 'ok'|'caution'|'risk' (1:1 aus ko-indicators.json) ──
_MCM_SIGNAL_RULES = {
    "vix":               [{"signal": "risk", "gte": 35}, {"signal": "caution", "gte": 25}, {"signal": "ok"}],
    "vvix":              [{"signal": "risk", "gte": 1.5}, {"signal": "caution", "gte": 0.8}, {"signal": "ok"}],
    "skew":              [{"signal": "caution", "gte": 80}, {"signal": "ok"}],
    "pcr":               [{"signal": "caution", "gte": 1.2}, {"signal": "caution", "lte": 0.7}, {"signal": "ok"}],
    "fear_greed":        [{"signal": "caution", "lte": 20}, {"signal": "caution", "gte": 80}, {"signal": "ok"}],
    "intermarket_score": [{"signal": "risk", "gte": 60}, {"signal": "caution", "gte": 40}, {"signal": "ok"}],
    "bull_indicator":    [{"signal": "caution", "lte": 35}, {"signal": "ok"}],
    "treasury_stress":   [{"signal": "risk", "gte": 60}, {"signal": "caution", "gte": 35}, {"signal": "ok"}],
    "ndx_breadth":       [{"signal": "risk", "lte": 35}, {"signal": "caution", "lte": 50}, {"signal": "ok"}],
    # net_liquidity: caution wenn 4W-Trend ≤ 0 (schrumpfend/stabil) — identisch zu
    # ko-indicators.json signalRules (trend4w_lte: 0). Wert = trend_4w in Mrd USD.
    "net_liquidity":     [{"signal": "caution", "lte": 0}, {"signal": "ok"}],
    # NEU (16.08.2026, MCM-Paritaet-Nachzug, Axel-Deep-Debug-Anfrage): 4 Faktoren,
    # die im Client (ko-indicators.json) schon lange registriert waren, aber nie
    # nach Python portiert wurden — dadurch im Server-Briefing (Normalfall,
    # KV-Cache-First) NIE erwaehnt, unabhaengig vom heutigen Fear&Greed-Fund.
    # Werte identisch zu den Client-Schwellen (zgte/gte in ko-indicators.json).
    "move_index":        [{"signal": "risk", "gte": 1.5}, {"signal": "caution", "gte": 0.8}, {"signal": "ok"}],
    "skew_vvix_div":      [{"signal": "caution", "gte": 1.5}, {"signal": "ok"}],
    # breadth_osc: McClellan-Oszillatorwert selbst (kein Z-Score) — negativ = Breite
    # bricht weg. Schwellen an SUITE.md-Backlog-#12-Signalstufen angelehnt
    # (SEHR_BEARISH < -50, BEARISH < -10).
    "breadth_osc":       [{"signal": "risk", "lte": -50}, {"signal": "caution", "lte": -10}, {"signal": "ok"}],
    # distribution_days: dd_max (hoehere von SPY/QQQ) — identisch zu den UI-
    # Severity-Schwellen (Watch>=4, Danger>=6).
    "distribution_days": [{"signal": "risk", "gte": 6}, {"signal": "caution", "gte": 4}, {"signal": "ok"}],
    # NEU (17.08.2026, Axel-Anfrage — Konjunktur-Indikatoren, "auf diesem Auge
    # bislang blind"). Schwellen s. Docstrings der jeweiligen fetch_fred_macro()-
    # Bloecke — Sahm-Rule 0.50 ist die offizielle akademische Trigger-Schwelle,
    # NFCI-Nullpunkt ist Chicago-Fed-eigene Interpretation, restliche Schwellen
    # sind bewusst weich formuliert (keine erfundene Praezision vortaeuschen).
    "nfci":              [{"signal": "risk", "gte": 0.5}, {"signal": "caution", "gte": 0}, {"signal": "ok"}],
    "core_cpi_yoy":      [{"signal": "caution", "gte": 3.0}, {"signal": "ok"}],
    "sahm_rule":         [{"signal": "risk", "gte": 0.5}, {"signal": "ok"}],
    # oecd_cli_score: -2 KONTRAKTION .. +2 EXPANSION (Quadranten-Score, s.
    # fetch_fred_macro()) — risk nur im eindeutigsten Kontraktions-Quadranten.
    "oecd_cli_score":    [{"signal": "risk", "lte": -2}, {"signal": "caution", "lt": 0}, {"signal": "ok"}],
    "heavy_truck_trend": [{"signal": "caution", "lte": -3}, {"signal": "ok"}],
}

# ── Calendar-Faktoren (identische Fenster-/Karenz-Parameter wie ko-indicators.json) ──
_MCM_CALENDAR_FACTORS = {
    "fed_window": {"event_type": "FOMC", "buffer_minutes": 15, "signal": "caution"},
    "nfp_window": {"event_type": "NFP",  "buffer_minutes": 10, "signal": "caution"},
    "cpi_window": {"event_type": "CPI",  "buffer_minutes": 10, "signal": "caution"},
}

# ── Regime-Basis-Gates (1:1 aus ko-market-state.js getStrategyGates(), gekürzt auf
#    Farbe+active — Notes/Labels bleiben Frontend-Domäne, Server braucht nur Ampel) ──
_MCM_REGIME_GATES = {
    "BULL_QUIET": {
        "action": "Trendfolge + CSP voll freigegeben",
        "strategies": {
            "momentum": "green", "breakout": "green", "swing": "green", "ko": "green",
            "csp_wheel": "green", "atmna": "green", "weekly_income": "green", "cc": "green",
            "value": "amber", "dividend": "amber", "meanrev": "red", "fading_short": "red",
        },
    },
    "BULL_FRAGILE": {
        "action": "Trendfolge mit engen Stops, CSP drosseln",
        "strategies": {
            "momentum": "amber", "swing": "amber", "csp_wheel": "amber", "weekly_income": "amber",
            "cc": "amber", "atmna": "amber", "value": "amber", "dividend": "green",
            "breakout": "red", "ko": "red", "meanrev": "red", "fading_short": "red",
        },
    },
    "STRESS_UNSTABLE": {
        "action": "Positionen absichern · Fading-Short prüfen · Defensive CSPs selektiv",
        "strategies": {
            "fading_short": "green", "meanrev": "amber", "csp_wheel": "amber", "value": "amber",
            "cc": "amber", "dividend": "amber", "momentum": "red", "swing": "red",
            "breakout": "red", "ko": "red", "atmna": "red", "weekly_income": "red",
        },
    },
    "POST_PANIC_REVERSION": {
        "action": "Mean Reversion & Income Priorität 1 · Vol-Crush nutzen · Value-Einstiege prüfen",
        "strategies": {
            "meanrev": "green", "csp_wheel": "green", "atmna": "green", "weekly_income": "green",
            "cc": "green", "value": "green", "dividend": "amber", "fading_short": "amber",
            "momentum": "red", "swing": "red", "breakout": "red", "ko": "red",
        },
    },
    "NEUTRAL": {
        "action": "Selektiv vorgehen · Nur höchste Qualität · Kein Leverage",
        "strategies": {
            "momentum": "amber", "swing": "amber", "csp_wheel": "amber", "weekly_income": "amber",
            "cc": "amber", "dividend": "amber", "value": "amber", "atmna": "amber",
            "breakout": "red", "ko": "red", "meanrev": "amber", "fading_short": "red",
        },
    },
}

# ── CONTEXT_DOWNGRADE_RULES (1:1 aus ko-market-state.js) ──
_MCM_DOWNGRADE_RULES = [
    ("treasury_stress",   ["ko", "momentum", "breakout", "swing", "csp_wheel", "atmna", "weekly_income", "cc"]),
    ("ndx_breadth",       ["ko", "momentum", "breakout", "swing"]),
    ("intermarket_score", ["ko", "momentum", "breakout", "swing", "value"]),
    ("vix",               ["ko", "breakout", "atmna"]),
    ("vvix",              ["ko", "breakout", "csp_wheel", "weekly_income"]),
    ("skew",              ["csp_wheel", "atmna", "weekly_income"]),
    ("pcr",               ["momentum", "breakout"]),
    ("fear_greed",        ["momentum", "breakout", "ko"]),
    ("bull_indicator",    ["ko", "momentum", "breakout", "swing"]),
    ("fed_window",        ["ko", "momentum", "breakout", "swing", "csp_wheel", "atmna", "weekly_income"]),
    ("nfp_window",        ["ko", "breakout"]),
    ("cpi_window",        ["ko", "breakout", "csp_wheel"]),
]

_MCM_CALENDAR_CACHE = {"events": None, "loaded": False}


def _mcm_load_macro_calendar():
    """macro-calendar.json von axel-scanner laden (raw.githubusercontent, gecacht).
    FAIL-CLOSED: bei Fehler bleibt events=None -> keine Calendar-Flags."""
    if _MCM_CALENDAR_CACHE["loaded"]:
        return _MCM_CALENDAR_CACHE["events"]
    _MCM_CALENDAR_CACHE["loaded"] = True
    try:
        url = "https://raw.githubusercontent.com/ahsub/axel-scanner/main/macro-calendar.json"
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            _MCM_CALENDAR_CACHE["events"] = data.get("events") or None
            log.info(f"  [MCM] Makro-Kalender geladen — {len(data.get('events', []))} Events")
        else:
            log.warning(f"  [MCM] macro-calendar.json HTTP {r.status_code} — fail-closed, keine Event-Flags")
    except Exception as e:
        log.warning(f"  [MCM] macro-calendar.json nicht ladbar (fail-closed): {e}")
    return _MCM_CALENDAR_CACHE["events"]


def _mcm_eval_signal(rules, val):
    """Erste passende Regel gewinnt. Identisch zu _evalSignalRules() im JS-Port."""
    if val is None or rules is None:
        return None
    for r in rules:
        if r.get("gte") is not None and not (val >= r["gte"]):
            continue
        if r.get("gt") is not None and not (val > r["gt"]):
            continue
        if r.get("lte") is not None and not (val <= r["lte"]):
            continue
        if r.get("lt") is not None and not (val < r["lt"]):
            continue
        return r["signal"]
    return None


def _mcm_eval_calendar_factor(cfg, events, now_utc):
    """Identisch zu _evalCalendarFactor() im JS-Port (decision_utc/meeting_start_utc,
    bufferMinutes-Karenz). FAIL-CLOSED bei fehlendem Kalender."""
    if not events:
        return None
    buf = timedelta(minutes=cfg.get("buffer_minutes", 0))
    for ev in events:
        if ev.get("type") != cfg["event_type"] or not ev.get("decision_utc"):
            continue
        try:
            decision = datetime.fromisoformat(ev["decision_utc"].replace("Z", "+00:00"))
        except Exception:
            continue
        if ev.get("meeting_start_utc"):
            try:
                window_start = datetime.fromisoformat(ev["meeting_start_utc"].replace("Z", "+00:00")) - buf
            except Exception:
                window_start = decision - timedelta(hours=24) - buf
        else:
            window_start = decision - timedelta(hours=24) - buf
        window_end = decision + buf
        if window_start <= now_utc <= window_end:
            hrs = round((decision - now_utc).total_seconds() / 3600)
            return {"signal": cfg["signal"], "label": ev.get("label", cfg["event_type"]) +
                    (f" in {hrs}h" if hrs >= 0 else f" vor {-hrs}h")}
    return None


# ── MCM-PARITÄT: SERVER-PORTS DER 4 CLIENT-FUNKTIONEN (v5.13.0, 21.07.2026) ──────────────
# Port von loadIntermarket() / calcTreasuryStress() / calcBullIndicator() / NDX-Breadth
# aus index.html — exakte Schwellen und Logik 1:1 übernommen.

def _get_closes(hist_data: dict, sym: str, n: int = None) -> list:
    """Hilfsfunktion: letzte n Close-Werte für ein Symbol aus hist_data."""
    df = hist_data.get(sym)
    if df is None or df.empty:
        return []
    closes = df["Close"].dropna().tolist()
    return closes[-n:] if n else closes


def _get_last_price(hist_data: dict, sym: str):
    """Letzter Close-Kurs für ein Symbol."""
    closes = _get_closes(hist_data, sym)
    return closes[-1] if closes else None


def _get_chg5d(hist_data: dict, sym: str):
    """5-Tage-Kursveränderung in % (identisch zu fetchYahooSingle.chg5d im JS)."""
    closes = _get_closes(hist_data, sym)
    if len(closes) < 6:
        return None
    prev5 = closes[-6]
    if prev5 == 0:
        return None
    return round((closes[-1] - prev5) / prev5 * 100, 2)


def calc_mcm_ndx_breadth(hist_data: dict) -> float | None:
    """Port der NDX-Breadth-Berechnung aus calcBullIndicator() in index.html.
    Berechnet % der NDX-100 Titel über ihrer 50-EMA (Näherung: SMA50).
    Schwellen: caution ≤ 50%, risk ≤ 35% (identisch zu _MCM_SIGNAL_RULES).
    Nutzt Scanner-Universum als Proxy (enthält den Großteil der NDX-Titel).
    """
    NDX_PROXY = [
        "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "GOOG", "TSLA", "AVGO", "COST",
        "ASML", "NFLX", "AMD", "AZN", "ADBE", "QCOM", "CSCO", "TMUS", "LIN", "PEP",
        "INTC", "INTU", "AMAT", "AMGN", "ISRG", "MU", "ARM", "BKNG", "LRCX", "REGN",
        "ADI", "KLAC", "PANW", "MDLZ", "FTNT", "SNPS", "CRWD", "CDNS", "MRVL", "CEG",
        "CSGP", "CSX", "ORLY", "NXPI", "MCHP", "PCAR", "AEP", "WDAY", "ROST", "MNST",
        "DXCM", "PAYX", "CHTR", "FANG", "ODFL", "KDP", "EXC", "FAST", "BIIB", "IDXX",
        "ON", "GFS", "KHC", "EA", "DDOG", "CTSH", "VRSK", "GEHC", "XEL", "ANSS",
        "CTAS", "CPRT", "TEAM", "SIRI", "TTWO", "DLTR", "ILMN", "ZS", "ALGN", "WBD",
        "MTCH", "LCID", "PDD", "BIDU", "JD", "MELI", "ABNB", "ZM", "DOCU",
    ]
    above, total = 0, 0
    for sym in NDX_PROXY:
        closes = _get_closes(hist_data, sym, 60)
        if len(closes) < 50:
            continue
        sma50 = sum(closes[-50:]) / 50
        if closes[-1] > sma50:
            above += 1
        total += 1
    if total < 10:  # Zu wenige Daten — kein verlässlicher Wert
        return None
    return round(above / total * 100, 1)


def calc_mcm_intermarket_score(hist_data: dict, market: dict) -> int | None:
    """Port von loadIntermarket() Scoring-Teil aus index.html.
    Score 0-100: niedrig = Risk-On, hoch = Risk-Off (identisch zur JS-Logik).
    Verwendet gewichteten Durchschnitt der verfügbaren Signale.
    Schwellen: caution ≥ 40, risk ≥ 60 (identisch zu _MCM_SIGNAL_RULES).
    """
    score_points, score_count = 0, 0

    # VVIX: <90 OK (15 Pts Risk-On), 90-110 Warnung (8), >110 Risk-Off (2)
    zsc = market.get("zscores", {}) or {}
    vvix_val = (zsc.get("vvix") or {}).get("value")  # Rohwert, nicht Z-Score
    if vvix_val is None:
        vix_term = market.get("vixTerm", {}) or {}
        vvix_val = vix_term.get("vvix")
    if vvix_val is not None:
        pts = 15 if vvix_val < 90 else (8 if vvix_val < 110 else 2)
        score_points += pts; score_count += 1

    # AUD/USD: 5d-Chg >+0.5% = Risk-On (14), <-0.5% = Risk-Off (5), sonst neutral (9)
    aud_chg = _get_chg5d(hist_data, "AUDUSD=X")
    if aud_chg is None:
        aud_chg = _get_chg5d(hist_data, "AUD=X")
    if aud_chg is not None:
        pts = 14 if aud_chg > 0.5 else (5 if aud_chg < -0.5 else 9)
        score_points += pts; score_count += 1

    # JPY/USD: steigend = Risk-Off (5), fallend = Risk-On (14)
    jpy_chg = _get_chg5d(hist_data, "JPYUSD=X")
    if jpy_chg is None:
        jpy_chg = _get_chg5d(hist_data, "JPY=X")
    if jpy_chg is not None:
        pts = 5 if jpy_chg > 0.3 else (14 if jpy_chg < -0.3 else 9)
        score_points += pts; score_count += 1

    # Cu/Gold Ratio: steigend = Risk-On (15), fallend = Risk-Off (4)
    cu_closes  = _get_closes(hist_data, "HG=F", 2)
    gld_closes = _get_closes(hist_data, "GC=F", 2)
    if len(cu_closes) >= 2 and len(gld_closes) >= 2 and gld_closes[-1] > 0 and gld_closes[-2] > 0:
        ratio_now  = cu_closes[-1]  / gld_closes[-1]
        ratio_prev = cu_closes[-2]  / gld_closes[-2]
        cu_gold_chg = (ratio_now - ratio_prev) / ratio_prev * 100 if ratio_prev > 0 else 0
        pts = 15 if cu_gold_chg > 0.5 else (4 if cu_gold_chg < -0.5 else 8)
        score_points += pts; score_count += 1

    # JNK/LQD Spread: steigend = Risk-On (15), fallend = Risk-Off (4)
    jnk_closes = _get_closes(hist_data, "JNK", 2)
    lqd_closes = _get_closes(hist_data, "LQD", 2)
    if len(jnk_closes) >= 2 and len(lqd_closes) >= 2 and lqd_closes[-1] > 0 and lqd_closes[-2] > 0:
        ratio_now  = jnk_closes[-1] / lqd_closes[-1]
        ratio_prev = jnk_closes[-2] / lqd_closes[-2]
        spread_chg = (ratio_now - ratio_prev) / ratio_prev * 100 if ratio_prev > 0 else 0
        pts = 15 if spread_chg > 0.2 else (4 if spread_chg < -0.2 else 8)
        score_points += pts; score_count += 1

    # 10J Treasury: >5% = Risk-Off stark (4), >4.5% = Risk-Off (7), >3.5% = Neutral (10), sonst Risk-On (13)
    tnx = _get_last_price(hist_data, "^TNX")
    if tnx is not None:
        pts = 4 if tnx > 5 else (7 if tnx > 4.5 else (10 if tnx > 3.5 else 13))
        score_points += pts; score_count += 1

    # 2J/10J Yield Spread aus FRED (bereits im Aggregator)
    fred = market.get("fredMacro", {}) or {}
    yc = fred.get("yield_curve", {}) or {}
    if yc.get("ok"):
        spread = yc.get("spread_10y2y")
        if spread is not None:
            pts = 14 if spread > 0.5 else (9 if spread > 0 else (5 if spread > -0.5 else 2))
            score_points += pts; score_count += 1

    if score_count == 0:
        return None
    # Normalisierung auf 0-100 (analog JS: scorePoints / (scoreCount * 15) * 100, invertiert)
    max_possible = score_count * 15
    # JS-Score: hoch = Risk-On. Wir wollen: hoch = Risk-Off (Stress). Invertieren:
    raw_pct = round(score_points / max_possible * 100)
    return 100 - raw_pct  # 0 = pure Risk-On, 100 = pure Risk-Off


def calc_mcm_treasury_stress(market: dict, hist_data: dict) -> int | None:
    """Port von calcTreasuryStress() aus index.html.
    Score 0-100: hoch = Treasury-Stress.
    Schwellen: caution ≥ 35, risk ≥ 60 (identisch zu _MCM_SIGNAL_RULES).
    Auktionsparameter nicht serverseitig verfügbar → nur Marktdaten-Komponenten.
    """
    score = 0
    components = 0

    # Zinskurve: Inversion = +15 Punkte (aus FRED, bereits im Aggregator)
    fred = market.get("fredMacro", {}) or {}
    yc = fred.get("yield_curve", {}) or {}
    if yc.get("ok") and yc.get("inverted"):
        score += 15
    if yc.get("ok"):
        components += 1

    # DXY vs SMA20: starker Dollar = +15 Stress (analog calcTreasuryStress JS)
    dxy_closes = _get_closes(hist_data, "DX-Y.NYB", 25)
    if not dxy_closes:
        dxy_closes = _get_closes(hist_data, "DXY", 25)
    if len(dxy_closes) >= 20:
        sma20 = sum(dxy_closes[-20:]) / 20
        if dxy_closes[-1] > sma20:
            score += 15
        components += 1

    # VIX > 20 = +15 Stress
    vix_term = market.get("vixTerm", {}) or {}
    vix = vix_term.get("vix")
    if vix is not None:
        if vix > 20:
            score += 15
        components += 1

    # MOVE-Index-Level als Anleihe-Vola-Signal
    move = market.get("moveIndex", {}) or {}
    move_val = move.get("current") or move.get("value")
    if move_val is not None:
        # MOVE > 130 = erhöhter Bond-Stress (+10), > 160 = stark (+20)
        if move_val > 160:
            score += 20
        elif move_val > 130:
            score += 10
        components += 1

    if components == 0:
        return None
    return min(100, round(score))


def calc_mcm_bull_indicator(market: dict, hist_data: dict, ios_market: dict) -> int | None:
    """Port von calcBullIndicator() aus index.html.
    Score 0-100: hoch = bullisch, niedrig = bearisch.
    Schwellen: caution ≤ 35 (identisch zu _MCM_SIGNAL_RULES).
    Nutzt server-verfügbare Daten; UI-only Signale (tickerData MACD) werden
    durch ios_market.iosMarketScore ersetzt (semantisch äquivalent).
    """
    total_score, max_score = 0, 0

    # SIGNAL 1: IOS-Market-Score als Marktbreite-Proxy (ersetzt tickerData MACD-Breadth)
    ios_score = ios_market.get("iosMarketScore") if ios_market else None
    if ios_score is not None:
        # Analog zu pctBullMacd in JS: >61 = 20 Pts, >50 = 12, >40 = 6, sonst 2
        pts = 20 if ios_score > 61 else (12 if ios_score > 50 else (6 if ios_score > 40 else 2))
        total_score += pts; max_score += 20

    # SIGNAL 2: JNK/SPY Divergenz (HYG/SPY Divergenz-Port)
    jnk_chg = _get_chg5d(hist_data, "JNK")
    spy_chg  = _get_chg5d(hist_data, "SPY")
    if jnk_chg is not None and spy_chg is not None:
        if spy_chg < -1 and jnk_chg > -0.5:
            pts = 18  # SPY schwach aber JNK stabil — Smart Money kauft
        elif spy_chg > 0 and jnk_chg > 0:
            pts = 15  # Risk-On bestätigt
        elif spy_chg < -2 and jnk_chg < -1:
            pts = 2   # Beide schwach
        else:
            pts = 8   # Neutral
        total_score += pts; max_score += 18

    # SIGNAL 3: VVIX als Frühwarner
    vix_term = market.get("vixTerm", {}) or {}
    zsc = market.get("zscores", {}) or {}
    vvix_val = (zsc.get("vvix") or {}).get("value") or vix_term.get("vvix")
    vvix_chg = _get_chg5d(hist_data, "^VVIX")
    if vvix_val is not None:
        if vvix_val > 100 and vvix_chg is not None and vvix_chg < -5:
            pts = 15  # VVIX fällt von hohem Niveau
        elif vvix_val < 90:
            pts = 12  # Ruhig
        elif vvix_val > 110:
            pts = 2   # Extrem hoch
        else:
            pts = 7
        total_score += pts; max_score += 15

    # SIGNAL 4: CNN Fear & Greed (kontraindikativ)
    fg = market.get("fearGreed", {}) or {}
    fg_score = fg.get("score")
    if fg_score is not None:
        if fg_score <= 20:
            pts = 15  # Extreme Fear = Kontraindikator bullisch
        elif fg_score <= 35:
            pts = 11
        elif fg_score >= 80:
            pts = 2
        elif fg_score >= 65:
            pts = 7
        else:
            pts = 8
        total_score += pts; max_score += 15

    # SIGNAL 5: VIX als Kontraindikator
    vix = vix_term.get("vix")
    if vix is not None:
        if vix > 35:
            pts = 12  # Panik = Kontraindikator
        elif vix > 25:
            pts = 8
        elif vix < 15:
            pts = 6
        else:
            pts = 7
        total_score += pts; max_score += 12

    if max_score == 0:
        return None
    return round(total_score / max_score * 100)


def _mcm_label_zp(name, d, basis):
    """v5.49.0 (#109): Prompt-Label 'NAME: Rohwert Indexpunkte (Z-Score z, Perzentil p, n Tage;
    Signal aus basis)'. Fehlt der Rohwert, steht 'Indexstand n/v' — das Label wird immer
    gesetzt, damit der Prompt nie 'vvix: <Z-Score>' ausgibt (REVIEW-01 Punkt 2)."""
    d = d or {}
    cur = d.get("current")
    z = d.get("zscore")
    p = d.get("percentile")
    cur_txt = f"{cur} Indexpunkte" if isinstance(cur, (int, float)) else "Indexstand n/v"
    z_txt = f"{z:+.2f}" if isinstance(z, (int, float)) else "n/v"
    p_txt = f"{p}" if isinstance(p, (int, float)) else "n/v"
    n_txt = f", {d.get('n_days')} Tage" if d.get("n_days") else ""
    return f"{name}: {cur_txt} (Z-Score {z_txt}, Perzentil {p_txt}{n_txt}; Signal aus {basis})"


def build_server_market_context(master):
    """market_context serverseitig — Pendant zu buildMarketContext() im JS-Port.
    Faktoren (14 + 3 Calendar):
      vix, vvix, skew, pcr, fear_greed           — direkt aus market-Daten
      ndx_breadth, intermarket_score,             — v5.13.0 (21.07.2026)
      treasury_stress, bull_indicator             — server-side calc-Funktionen
      net_liquidity                               — v5.14.0 (01.08.2026), FRED trend_4w
      move_index, skew_vvix_div,                  — v5.36.5 (16.08.2026), MCM-
      breadth_osc, distribution_days              — Paritaet-Nachzug (s. Changelog)
      fed_window, nfp_window, cpi_window          — macro-calendar
    ACHTUNG: "MCM-Paritaet vollstaendig" ist eine Momentaufnahme, kein
    Dauerzustand — bei jedem neuen Client-Registry-Eintrag (ko-indicators.json)
    hier gegenpruefen, sonst driftet es erneut (s. MCM-PARITAET-KONZEPT.md).
    """
    market = master.get("market", {}) or {}
    meta   = master.get("meta", {}) or {}
    vt     = market.get("vixTerm", {}) or {}
    pcr_d  = market.get("pcr", {}) or {}
    fg     = market.get("fearGreed", {}) or {}
    zsc    = market.get("zscores", {}) or {}

    regime = master.get("masterShortlist_meta", {}).get("regimeUsed") or meta.get("regimeUsed")
    # Fallback: regimeUsed liegt strukturell in der Leaderboard-Rueckgabe, nicht in meta
    # (siehe Bugfix-Kommentar in generate_daily_snapshot). Wird dort korrekt injiziert.

    factors = {}
    caution, risk = [], []

    def _add(fid, value, rules, label=None):
        if value is None:
            return
        sig = _mcm_eval_signal(rules, value)
        factors[fid] = {"value": value, "signal": sig}
        if label:
            factors[fid]["label"] = label
        if sig == "caution":
            caution.append(fid)
        elif sig == "risk":
            risk.append(fid)

    _add("vix",        vt.get("vix"),           _MCM_SIGNAL_RULES["vix"])
    # v5.49.0 (#109/B8): value/signal unveraendert (Z bzw. Perzentil); nur Label, damit der
    # Prompt nicht "vvix: 0.41" ausgibt und die KI den Z-Score als Indexstand liest.
    _vv = zsc.get("vvix") or {}
    _sk = zsc.get("skew") or {}
    _add("vvix",        _vv.get("zscore"), _MCM_SIGNAL_RULES["vvix"],
         label=_mcm_label_zp("VVIX", _vv, "Z-Score"))
    _add("skew",        _sk.get("percentile"), _MCM_SIGNAL_RULES["skew"],
         label=_mcm_label_zp("SKEW", _sk, "Perzentil"))
    _add("pcr",         pcr_d.get("pcr"),        _MCM_SIGNAL_RULES["pcr"])
    _add("fear_greed",  fg.get("score"),         _MCM_SIGNAL_RULES["fear_greed"])

    # ── MCM-Parität: 4 neue Server-Faktoren (v5.13.0) ────────────────────────
    # hist_data wird von main() in master["_hist_data"] injiziert (analog regimeUsed).
    hist_data  = master.get("_hist_data") or {}
    ios_market = market.get("iosMarket") or {}

    ndx_b  = calc_mcm_ndx_breadth(hist_data)
    im_s   = calc_mcm_intermarket_score(hist_data, market)
    tr_s   = calc_mcm_treasury_stress(market, hist_data)
    bull_i = calc_mcm_bull_indicator(market, hist_data, ios_market)

    _add("ndx_breadth",       ndx_b,  _MCM_SIGNAL_RULES["ndx_breadth"])
    _add("intermarket_score", im_s,   _MCM_SIGNAL_RULES["intermarket_score"])
    _add("treasury_stress",   tr_s,   _MCM_SIGNAL_RULES["treasury_stress"])
    _add("bull_indicator",    bull_i, _MCM_SIGNAL_RULES["bull_indicator"])

    # net_liquidity: 4W-Trend aus FRED (identische Schwelle wie ko-indicators.json)
    fred       = market.get("fredMacro", {}) or {}
    nl         = fred.get("net_liquidity", {}) or {}
    nl_trend4w = nl.get("trend_4w") if nl.get("ok") else None
    _add("net_liquidity", nl_trend4w, _MCM_SIGNAL_RULES["net_liquidity"])

    # ── MCM-Paritaet-Nachzug (16.08.2026): 4 Faktoren, die im Client seit
    # Wochen registriert waren (ko-indicators.json v2.2.0/v2.3.0), aber nie
    # nach Python portiert wurden — dieser Docstring behauptete "vollstaendig",
    # das war seit der ersten Client-Erweiterung nicht mehr korrekt. Siehe
    # MCM-PARITAET-KONZEPT.md fuer die Historie des ersten (04-Faktoren-)
    # Parity-Sprints vom 21.07. — dieser hier ist die Fortsetzung/Nachtrag.
    mi = market.get("moveIndex", {}) or {}
    mi_z = mi.get("zscore") if mi.get("ok") else None
    _add("move_index", mi_z, _MCM_SIGNAL_RULES["move_index"],
         label=(f"MOVE Index: {mi.get('current')} (Z={mi_z:+.2f}, P{mi.get('percentile')})" if mi_z is not None else None))

    div = (zsc.get("skew_vvix_divergence") or {})
    div_val = div.get("value") if div.get("ok") else None
    _add("skew_vvix_div", div_val, _MCM_SIGNAL_RULES["skew_vvix_div"],
         label=(f"SKEW/VVIX-Divergenz: {div_val} → {div.get('signal')}" if div_val is not None else None))

    bo = market.get("breadthOsc", {}) or {}
    bo_val = bo.get("oscillator")
    _add("breadth_osc", bo_val, _MCM_SIGNAL_RULES["breadth_osc"],
         label=(f"UIQ Breadth-Oszillator (McClellan): {bo_val} ({bo.get('ema19')}/{bo.get('ema39')} EMA19/39)" if bo_val is not None else None))

    dd = market.get("distributionDays", {}) or {}
    dd_max_val = dd.get("dd_max")
    _add("distribution_days", dd_max_val, _MCM_SIGNAL_RULES["distribution_days"],
         label=(f"Distribution Days (25T, O'Neil/IBD): SPY {dd.get('dd_spy')} / QQQ {dd.get('dd_qqq')} ({dd.get('dd_severity')})" if dd_max_val is not None else None))

    # ── Konjunktur-Indikatoren (17.08.2026, Axel-Anfrage) ────────────────────
    nfci = fred.get("nfci", {}) or {}
    nfci_val = nfci.get("current") if nfci.get("ok") else None
    _add("nfci", nfci_val, _MCM_SIGNAL_RULES["nfci"],
         label=(f"NFCI (Chicago Fed): {nfci_val:+.3f} (Z={nfci.get('zscore')})" if nfci_val is not None else None))

    cpi = fred.get("core_cpi_yoy", {}) or {}
    cpi_val = cpi.get("current") if cpi.get("ok") else None
    _add("core_cpi_yoy", cpi_val, _MCM_SIGNAL_RULES["core_cpi_yoy"],
         label=(f"US Core CPI YoY: {cpi_val}%" if cpi_val is not None else None))

    unemp = fred.get("unemployment", {}) or {}
    sahm_val = unemp.get("sahmRule") if unemp.get("ok") else None
    _add("sahm_rule", sahm_val, _MCM_SIGNAL_RULES["sahm_rule"],
         label=(f"Sahm-Rule: {sahm_val:+.2f} Pkt (Arbeitslosenrate {unemp.get('current')}%, Trigger ≥0.50)" if sahm_val is not None else None))

    cli = fred.get("oecd_cli", {}) or {}
    cli_score = cli.get("quadrantScore") if cli.get("ok") else None
    _add("oecd_cli_score", cli_score, _MCM_SIGNAL_RULES["oecd_cli_score"],
         label=(f"OECD Composite Leading Indicator (USA): {cli.get('current')} → {cli.get('signal')}" if cli_score is not None else None))

    truck = fred.get("heavy_truck", {}) or {}
    truck_trend = truck.get("trend_3m_pct") if truck.get("ok") else None
    _add("heavy_truck_trend", truck_trend, _MCM_SIGNAL_RULES["heavy_truck_trend"],
         label=(f"Heavy Truck Sales (10M-Schnitt, 3M-Trend): {truck_trend:+.1f}% → {truck.get('signal')}" if truck_trend is not None else None))

    # Rein informativ, kein caution/risk-Signal (Rotationsrichtung ist nicht
    # per se "gut" oder "schlecht" — Interpretation bleibt der KI-Prosa
    # überlassen, analog zum bestehenden qqq_markov-Faktor).
    sd = market.get("stapleDiscretionary", {}) or {}
    if sd.get("ok"):
        factors["staples_discretionary"] = {
            "value": sd.get("trend"), "signal": None,
            "label": f"Consumer Staples vs. Discretionary (XLP/XLY): {sd.get('ratio')} — 5T {sd.get('chg5d')}% / 20T {sd.get('chg20d')}% ({sd.get('trend')})",
        }
    gv = market.get("growthValue", {}) or {}
    if gv.get("ok"):
        factors["growth_value"] = {
            "value": gv.get("trend"), "signal": None,
            "label": f"Growth vs. Value (IWF/IWD): {gv.get('ratio')} — 5T {gv.get('chg5d')}% / 20T {gv.get('chg20d')}% ({gv.get('trend')})",
        }

    # Calendar-Faktoren
    events = _mcm_load_macro_calendar()
    now_utc = datetime.now(timezone.utc)
    for fid, cfg in _MCM_CALENDAR_FACTORS.items():
        r = _mcm_eval_calendar_factor(cfg, events, now_utc)
        if r:
            factors[fid] = r
            if r["signal"] == "caution":
                caution.append(fid)
            elif r["signal"] == "risk":
                risk.append(fid)

    risk_level = "high" if risk else ("elevated" if len(caution) >= 2 else "low")
    return {
        "regime": regime,
        "factors": factors,
        "summary": {"risk_level": risk_level, "caution_flags": caution, "risk_flags": risk},
    }


def calc_server_strategy_gates(regime, ctx):
    """Pendant zu KoMarketState.calcStrategyGates() im JS-Port. Nur Farben +
    Downgrades — Notes/Labels bleiben UI-Domäne (Frontend zeigt sie an)."""
    base = _MCM_REGIME_GATES.get(regime or "NEUTRAL", _MCM_REGIME_GATES["NEUTRAL"])
    strategies = dict(base["strategies"])  # Kopie
    downgrades = []
    if ctx and ctx.get("factors"):
        for fid, affected in _MCM_DOWNGRADE_RULES:
            f = ctx["factors"].get(fid)
            if not f or not f.get("signal") or f["signal"] == "ok":
                continue
            for s in affected:
                if s not in strategies:
                    continue
                cur = strategies[s]
                if f["signal"] == "caution" and cur == "green":
                    strategies[s] = "amber"
                    downgrades.append({"strategy": s, "from": "green", "to": "amber", "factor": fid})
                elif f["signal"] == "risk" and cur in ("green", "amber"):
                    strategies[s] = "red"
                    downgrades.append({"strategy": s, "from": cur, "to": "red", "factor": fid})
    return {"action": base["action"], "strategies": strategies, "downgrades": downgrades}



def _nv(v):
    """None/fehlend -> 'n/v' (dict.get liefert bei explizitem None kein Default)."""
    return "n/v" if v is None else v


def _prompt_line_hy(hy):
    """v5.49.0 (#109/B5, #88): HY-Spread als lesbare Zeile statt str(dict); Niveau-Signal
    und relative Lage (Z-Regel des MCM) getrennt benannt."""
    if not isinstance(hy, dict) or not hy.get("ok"):
        return "HY-Spread: n/v"
    z = hy.get("zscore")
    z_txt = f"{z:+.2f}" if isinstance(z, (int, float)) else "n/v"
    line = (f"HY-Spread (ICE BofA US High Yield): {_nv(hy.get('current'))} % "
            f"(Stand {_nv(hy.get('date'))}; Z-Score {z_txt}, Perzentil {_nv(hy.get('percentile'))} "
            f"über {_nv(hy.get('n_obs'))} Beobachtungen) → Niveau-Signal: {_nv(hy.get('signal'))}")
    if hy.get("signal_relative") is not None:
        line += f"; relative Lage (Z-Regel wie MCM): {hy.get('signal_relative')}"
    return line


def _prompt_line_net_liquidity(nl):
    """v5.49.0 (#109): Net Liquidity als lesbare Zeile statt str(dict)."""
    if not isinstance(nl, dict) or not nl.get("ok"):
        return "Net Liquidity (Fed): n/v"
    t = nl.get("trend_4w")
    t_txt = f"{t:+.1f}" if isinstance(t, (int, float)) else "n/v"
    return (f"Net Liquidity (Fed-Bilanz − TGA − RRP): {_nv(nl.get('current'))} Mrd USD "
            f"(Stand {_nv(nl.get('date'))}; 4-Wochen-Trend {t_txt} Mrd USD) → {_nv(nl.get('signal'))}")


def _prompt_line_vix_term(vt):
    """v5.49.0 (#109/B12): Termstruktur als VIX3M/VIX mit den Baendern von
    classify_regime_v2 (<0,98 / 0,98–1,05 / >=1,05). Das Legacy-Feld vt["ratio"]
    (VIX/VIX3M) und vt["structure"] bleiben im Master unveraendert."""
    vix, v3 = (vt or {}).get("vix"), (vt or {}).get("vix3m")
    if not isinstance(vix, (int, float)) or not isinstance(v3, (int, float)) or vix <= 0:
        return "VIX-Termstruktur: n/v"
    r = round(v3 / vix, 3)
    if r < 0.98:
        band = "invers/Backwardation (Band < 0,98)"
    elif r < 1.05:
        band = "flach (Band 0,98–1,05)"
    else:
        band = "Contango (Band ≥ 1,05)"
    lage = "VIX über VIX3M" if vix > v3 else ("VIX unter VIX3M" if vix < v3 else "VIX gleich VIX3M")
    return (f"VIX-Termstruktur: VIX3M/VIX = {r} → {band}; {lage} "
            f"(Bänder wie Regime-Formel classify_regime_v2)")


def _prompt_line_dix_etf(dix_gex):
    """v5.49.0 (#114): DIX ETF-Korb nur mit Datenstand und Korbgroesse; sonst immer
    eine ausdrueckliche n/v-Zeile (REVIEW-01 Punkt 4)."""
    dg = dix_gex or {}
    if dg.get("dixEtfBasket") is not None:
        basket = dg.get("dixEtfBasketPerTicker") or {}
        size = dg.get("dixEtfBasketSize") or len(basket) or "?"
        names = "/".join(sorted(basket)) if basket else "SPY/QQQ/IWM/DIA"
        return (f"DIX-Proxy (ETF-Korb {names}, {size} ETFs; FINRA Off-Exchange-Short-Volume-Quote, "
                f"{_nv(dg.get('dixEtfBasketSource'))}, Stand {_nv(dg.get('dixEtfBasketDate'))}): "
                f"{dg.get('dixEtfBasket')}%")
    why = dg.get("dixEtfBasketStaleReason") or dg.get("dixEtfBasketUnavailableReason")
    stand = f" (letzter Datenstand {dg.get('dixEtfBasketStaleDate')})" if dg.get("dixEtfBasketStaleDate") else ""
    return (f"DIX (ETF-Korb): n/v{stand}" + (f" — {why}" if why else "")
            + ". NIEMALS einen Wert nennen oder schätzen.")


# v5.51.0 (#110, Schritt 3-S): Tearsheet-Block — nur Projektion vorhandener Master-Felder.
# Feldlisten sind der Datenvertrag mit dem Client (Konzept 04 §1/§3 T); fehlende Quellfelder -> None.
TEARSHEET_BLOCK_VERSION = 1
_TEARSHEET_FIELDS = {
    "vixTerm":          ("vixTerm",
                         ("vix", "vix3m", "ratio_3m_spot", "structure", "signal")),
    "pcr":              ("pcr",
                         ("pcr", "source", "proxy", "signal", "date")),
    "dixGex":           ("dixGex",
                         ("dix", "gex", "date", "source", "dixSource", "proxy",
                          "dixEtfBasket", "dixEtfBasketDate", "dixEtfBasketSource", "dixEtfBasketSize")),
    "iosMarket":        ("iosMarket",
                         ("iosMarketScore", "iosMarketRating", "iosMarketDecision", "iosMarketMode",
                          "iosMarketTrend", "iosMarketBreadth", "iosMarketRisk",
                          "iosMarketMom", "iosMarketRotation")),
    "distributionDays": ("distributionDays",
                         ("dd_spy", "dd_qqq", "dd_max", "dd_score", "dd_alert", "dd_severity", "dd_lookback")),
}
_TEARSHEET_SECTOR_FIELDS = ("rs5", "rs20", "rs60", "trend")


def build_tearsheet_block(master):
    """Projektion fuer das Client-Tearsheet (Schritt 3-S). Liest nur, schreibt nichts in master.
    Jeder Teilblock ist ein dict mit genau den Feldern aus _TEARSHEET_FIELDS (fehlend -> None)
    oder None, wenn die Quelle im Master fehlt bzw. kein dict ist. sectorRS kommt von der
    obersten Master-Ebene (master["sectorRS"]), alle anderen aus master["market"]."""
    market = master.get("market") or {}
    out = {"version": TEARSHEET_BLOCK_VERSION}
    for name, (key, fields) in _TEARSHEET_FIELDS.items():
        src = market.get(key)
        out[name] = {f: src.get(f) for f in fields} if isinstance(src, dict) else None
    srs = master.get("sectorRS")
    if isinstance(srs, dict):
        out["sectorRS"] = {sym: {f: v.get(f) for f in _TEARSHEET_SECTOR_FIELDS}
                           for sym, v in srs.items() if isinstance(v, dict)}
    else:
        out["sectorRS"] = None
    return out


def _tearsheet_block_safe(master):
    """Fehlerisolierung (Konzept 04 §2): ein Fehler im Block-Bau gefaehrdet den Snapshot nie.
    Die Transportprobe (gleiche Serialisierung wie push_to_cloudflare_kv, zusaetzlich ohne
    NaN/Infinity) laeuft hier mit: ein Wert, der nicht als JSON geschrieben werden kann, fuehrt
    zu {"_error": ...} statt zu einem Fehler beim KV-Schreiben des ganzen Snapshots (REVIEW-04)."""
    try:
        block = build_tearsheet_block(master)
        json.dumps(_json_safe(block), ensure_ascii=False, allow_nan=False)
        return block
    except Exception as e:  # bewusst breit: der Snapshot hat Vorrang
        log.warning(f"  [SNAPSHOT] Tearsheet-Block fehlgeschlagen: {e}")
        return {"version": TEARSHEET_BLOCK_VERSION, "_error": f"{type(e).__name__}: {e}"}


def generate_daily_snapshot(master):
    """Generiert das Morning Briefing serverseitig via Anthropic API.

    Input:  master (vollstaendiger Aggregator-Output nach main())
    Output: daily_market_snapshot-Dict fuer KV-Push
    Fehler: fehlerisoliert - Exception bricht main() nie ab.

    BUGFIX (14.07.2026, Axel-Review v323): Vor diesem Fix waren VIX/Regime/PCR
    IMMER "n/v" im Briefing, unabhaengig von der tatsaechlichen Datenlage —
    reine Feldpfad-Fehler, keine Timing-Probleme:
      - regime kam aus meta["regimeUsed"] (existiert dort nie, liegt in der
        Leaderboard-Rueckgabe) -> jetzt: master["masterShortlist_meta"] Fallback
        UND direkter Parameter (siehe main()-Aufrufstelle, dort korrekt injiziert)
      - VIX kam aus snapshot["vix"] (kein VIX-Symbol in fetch_market_snapshot())
        -> jetzt: vixTerm["vix"] (fetch_vix_term() liefert den echten Wert)
      - PCR kam aus pcr["pcr_equity"]/["pcr_index"] (Felder existieren nie im
        Schema, nur ein einzelner Blended-Wert pcr["pcr"]) -> jetzt: pcr["pcr"]
        direkt, ein Wert statt Equity/Index-Split
    MCM-PORT (14.07.2026): market_context + calc_server_strategy_gates() bauen
    denselben Kontext wie der Client (axel-scanner v322/v323) — Prompt bekommt
    jetzt Signal-Flags (ok/caution/risk) + Calendar-Fenster + die bereits
    berechnete Ampel mit dem Auftrag, sie zu erklaeren statt zu widersprechen.
    """
    import urllib.request as _ur
    import json as _j

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        log.warning("  [SNAPSHOT] ANTHROPIC_API_KEY fehlt - uebersprungen")
        return {"ok": False, "reason": "no_api_key"}

    try:
        market    = master.get("market", {})
        snap      = market.get("snapshot", {})
        fg        = market.get("fearGreed", {})
        meta      = master.get("meta", {})
        # BUGFIX: regimeUsed korrekt lesen (siehe Docstring) — Aufruferstelle in
        # main() injiziert regimeUsed zusaetzlich in meta, siehe dortigen Patch.
        regime_aggregator = meta.get("regimeUsed") or "-"
        vix_term  = market.get("vixTerm", {}) or {}
        pcr_d     = market.get("pcr", {}) or {}
        # NEU (15.08.2026, Fortsetzung §5 Client-Fix vom selben Tag): dixGex lag
        # bereits vollstaendig in master["market"]["dixGex"] vor (siehe main()-
        # Merge), wurde aber bislang nie in mlines/den Prompt aufgenommen -
        # server-seitiger Prompt kannte DIX/GEX bis hierher ueberhaupt nicht.
        dix_gex   = market.get("dixGex", {}) or {}
        shortlist = master.get("masterShortlist", [])[:10]
        snap_ts   = meta.get("generated", "-")
        ltd       = meta.get("last_trading_day", "-")

        # regime_v2 (validiert 23.08.2026, s. Nachtrag REGIME-BACKTEST-
        # VALIDIERUNG.md) ist die EINZIGE Regime-Quelle (Server + Client) --
        # ersetzt die fruehere Divergenz zwischen KI-Text und Client-Badge
        # (bis 19.08.2026: regime_aggregator vs. determine_mse_regime(),
        # seit 23.08.2026 nicht mehr moeglich, da beide Pfade dieselbe
        # Formel nutzen).
        regime, _ = classify_regime_v2(
            vix_term.get('vix') if vix_term else None,
            vix_term.get('vix3m') if vix_term else None,
            dix_gex.get('gex'),
        )

        def _fmt(val, decimals=2, suffix=""):
            if val is None:
                return "n/v"
            try:
                return f"{round(float(val), decimals)}{suffix}"
            except Exception:
                return str(val)

        # ── MCM: market_context + deterministische Strategie-Gates ──────
        ctx   = build_server_market_context(master)
        ctx["regime"] = regime if regime != "-" else None
        gates = calc_server_strategy_gates(regime if regime != "-" else None, ctx)

        mlines = [
            f"SNAPSHOT-ZEITPUNKT: {snap_ts} UTC (Aggregator-Lauf, serverseitig)",
            f"LETZTER HANDELSTAG: {ltd}",
            "DATENBINDUNG: Ausschliesslich diese Messwerte - kein Trainingswissen.",
            "",
            "--- REGIME & TREND ---",
            f"Markt-Regime (MSE, client-aequivalent): {regime}",
        ]
        for key, label in [("spy", "SPY"), ("qqq", "QQQ"), ("iwm", "IWM")]:
            s = snap.get(key, {})
            if s.get("ok"):
                mlines.append(f"{label}: {_fmt(s.get('price'))} USD ({_fmt(s.get('chg_pct'), 2, '%')})")

        mlines += ["", "--- VOLATILITAET & SENTIMENT ---"]
        # BUGFIX: VIX aus vixTerm (fetch_vix_term()), nicht aus snapshot (kein VIX-Symbol dort)
        if vix_term.get("vix") is not None:
            mlines.append(f"VIX: {_fmt(vix_term.get('vix'))}")
        if vix_term.get("vix3m") is not None:
            mlines.append(f"VIX3M: {_fmt(vix_term.get('vix3m'))}")
        if vix_term.get("vix") is not None and vix_term.get("vix3m") is not None:
            mlines.append(_prompt_line_vix_term(vix_term))
        # BUGFIX: PCR-Schema hat nur einen Blended-Wert (pcr["pcr"]), keine Equity/Index-Trennung
        if pcr_d.get("pcr") is not None:
            mlines.append(f"Put/Call-Ratio: {_fmt(pcr_d.get('pcr'))} ({pcr_d.get('signal', '—')})")
        # NEU (15.08.2026): DIX/GEX (SqueezeMetrics, SPY-marktweit) - bisher komplett
        # gefehlt, obwohl Rohdaten laengst im master-Dict vorlagen (§5, s.o.).
        # v5.49.0 (REVIEW-02): nur bei Quelle SqueezeMetrics (wie Client index.html);
        # ein FINRA-Ersatzwert in "dix" (dixSource *_fallback) erscheint nicht unter diesem Namen.
        if (dix_gex.get("dix") is not None and dix_gex.get("source") == "squeezemetrics"
                and not str(dix_gex.get("dixSource") or "").endswith("_fallback")):
            mlines.append(f"DIX (SqueezeMetrics, SPY-marktweit): {_fmt(dix_gex.get('dix'))}%")
        if dix_gex.get("gex") is not None:
            mlines.append(f"GEX (SqueezeMetrics, Markt-Gamma): {_fmt(dix_gex.get('gex'), 3)} Mrd USD"
                          + (" [negativ = Gamma-Flip-Zone, erhoehtes Gap-Risiko]" if dix_gex.get("gex", 0) < 0 else ""))
        _dix_etf_line = _prompt_line_dix_etf(dix_gex)
        if _dix_etf_line:
            mlines.append(_dix_etf_line)
        # Fear & Greed — robuster Check: score muss vorhanden und eine Zahl sein
        fg_score = fg.get('score') if fg else None
        if fg_score is not None:
            mlines.append(f"Fear & Greed: {fg_score}/100 ({fg.get('rating', '-')})")
        # IOS Market Score — war bisher nicht in mlines! KI erfand ihn aus Training.
        ios_mkt = market.get("iosMarket") or {}
        ios_score = ios_mkt.get("iosMarketScore")
        if ios_score is not None:
            ios_rating = ios_mkt.get("iosMarketRating", "-")
            ios_decision = ios_mkt.get("iosMarketDecision", "-")
            mlines.append(f"IOS Market Score: {ios_score}/100 ({ios_rating} — {ios_decision})")

        mlines += ["", "--- MAKRO ---"]
        fred = market.get("fredMacro", {})
        if fred:
            mlines.append(_prompt_line_hy(fred.get("hy_spread")))
            mlines.append(_prompt_line_net_liquidity(fred.get("net_liquidity")))

        mlines += ["", "--- ROHSTOFFE & FX ---"]
        for key, label in [("gold", "Gold"), ("oil_wti", "Oel WTI"), ("btc", "Bitcoin")]:
            s = snap.get(key, {})
            if s.get("ok"):
                mlines.append(f"{label}: {_fmt(s.get('price'))} ({_fmt(s.get('chg_pct'), 2, '%')})")

        zscores   = market.get("zscores", {})
        sektor_rs = zscores.get("sector_rs", {})
        if sektor_rs:
            sorted_rs = sorted(sektor_rs.items(), key=lambda x: x[1] if x[1] else 0, reverse=True)
            top3  = ", ".join(f"{k}:+{v:.2f}" for k, v in sorted_rs[:3]  if v and v > 0)
            flop3 = ", ".join(f"{k}:{v:.2f}"  for k, v in sorted_rs[-3:] if v and v < 0)
            if top3:  mlines.append(f"Sektor RS Top:  {top3}")
            if flop3: mlines.append(f"Sektor RS Flop: {flop3}")

        if shortlist:
            mlines += ["", "--- TOP-10 SHORTLIST ---"]
            for t in shortlist:
                mlines.append(
                    f"{t.get('sym', '?')}: Score {t.get('score', '?')}/100,"
                    f" Strategie {t.get('strategy', '?')}"
                )

        # ── MCM: Context + berechnete Ampel als eigener Block ────────────
        mlines += ["", "--- MARKET CONTEXT (Single Source of Truth, MCM) ---"]
        mlines.append(f"Aggregiertes Risk-Level: {ctx['summary']['risk_level'].upper()}"
                      + (f" | Caution: {', '.join(ctx['summary']['caution_flags'])}" if ctx['summary']['caution_flags'] else "")
                      + (f" | Risk: {', '.join(ctx['summary']['risk_flags'])}" if ctx['summary']['risk_flags'] else ""))
        for fid, f in ctx["factors"].items():
            sig = f" [{f['signal'].upper()}]" if f.get("signal") else ""
            if f.get("label"):
                mlines.append(f"{f['label']}{sig}")
            else:
                mlines.append(f"{fid}: {f.get('value')}{sig}")
        mlines += ["", "--- STRATEGIE-AMPEL (bereits berechnet, regelbasiert) ---"]
        if gates["downgrades"]:
            dg_txt = " · ".join(f"{d['strategy']} {d['from']}->{d['to']} ({d['factor']})" for d in gates["downgrades"])
            mlines.append(f"Context-Downgrades: {dg_txt}")
        else:
            mlines.append("Keine Context-Downgrades — Regime-Basis-Gates gelten unveraendert.")
        gates_txt = ", ".join(f"{k}:{v}" for k, v in gates["strategies"].items())
        mlines.append(f"Berechnete Gates: {gates_txt}")
        mlines.append("AUFGABE: Deine Markteinschaetzung MUSS konsistent mit diesen Gates sein. Erklaere die Datenlage, die zu ihnen fuehrt — widersprich ihnen nicht.")

        messwerte = "\n".join(mlines)

        prompt = (
            "Du bist UIQ Market Analyst. Erstelle das Morning Briefing fuer heute.\n\n"
            "PFLICHTREGELN:\n"
            "- Ausschliesslich die unten stehenden Messwerte verwenden - KEIN Trainingswissen.\n"
            "- Keine Kurse, Zahlen oder Prozente erfinden. Fehlende Werte: n/v schreiben.\n"
            "- Ampeln (gruen/gelb/rot/leer) NUR aus den bereits berechneten Gates uebernehmen, nie selbst schaetzen.\n"
            "- JEDER Faktor aus MARKET CONTEXT mit Signal [CAUTION] oder [RISK] MUSS explizit im SENTIMENT-\n"
            "  oder MAKRO-KONDENSAT-Abschnitt namentlich genannt werden — unabhaengig davon, ob er in der\n"
            "  STRUKTUR-Liste unten als Pflichtinhalt aufgefuehrt ist. Diese Liste ist eine Mindestanforderung,\n"
            "  keine abschliessende Aufzaehlung. (16.08.2026: vorher stand ohne diese Regel im Ermessen der KI,\n"
            "  ob z.B. VVIX/SKEW/MOVE Index/Breadth-Oszillator bei caution/risk erwaehnt werden.)\n"
            "- Sprache: Deutsch, direkt, praezise. Keine Floskeln.\n\n"
            "STRUKTUR (immer diese Reihenfolge, siehe PFLICHTREGEL oben zu zusaetzlichen Pflichtnennungen):\n"
            "1. MARKTLAGE (3-4 Saetze): Regime + Trend + wichtigste Abweichung heute.\n"
            "2. SENTIMENT (2-3 Saetze, laenger falls zusaetzliche caution/risk-Faktoren zu nennen sind): VIX-Zone, PCR, DIX/GEX, Fear&Greed, IOS Market Score (jeweils falls in Messwerten vorhanden).\n"
            "3. MAKRO-KONDENSAT (2 Saetze, laenger falls zusaetzliche caution/risk-Faktoren zu nennen sind): HY-Spread + Net Liquidity.\n"
            "4. STRATEGIE-AMPEL (je Zeile: [Ampel] STRATEGIE - 1 Satz mit Messwert, Ampel-Farbe aus den berechneten Gates uebernehmen):\n"
            "   Momentum/SEPA | Swing-Trading | Mean Reversion Long | CSP/Wheel | Covered Call | KO-Long | KO-Short\n"
            "5. TOP-KANDIDATEN (max 5 Ticker, 1 Zeile: Ticker - Strategie - Kernaussage)\n\n"
            + messwerte
        )

        body = _j.dumps({
            "model":      "claude-sonnet-4-6",
            "max_tokens": 4500,
            "messages":   [{"role": "user", "content": prompt}]
        }).encode()
        req2 = _ur.Request(
            "https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "Content-Type":      "application/json",
                "x-api-key":         api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST"
        )
        with _ur.urlopen(req2, timeout=90) as resp:
            rd = _j.loads(resp.read().decode())
            briefing_text = rd.get("content", [{}])[0].get("text", "")

        log.info(f"  [SNAPSHOT] Morning Briefing generiert ({len(briefing_text)} Zeichen)")
        return {
            "ok":               True,
            "generated":        snap_ts,
            "last_trading_day": ltd,
            "regime":           regime,             # MSE-Regime (client-aequivalent) — fuehrend fuer Anzeige/Text
            "regimeAggregator": regime_aggregator,   # Markov/VIX-Term-Heuristik — nur Referenz, s. Docstring
            "briefing":         briefing_text,
            "messwerte_lines":  len(mlines),
            "model":            "claude-sonnet-4-6",
            "marketContext":    ctx,     # MCM: fuer Frontend/Konsistenz-Checks verfuegbar
            "strategyGates":    gates,   # MCM: deterministische Ampel, identisch zur Client-Berechnung
            "finArchive":       master.get("finArchive", {}),   # Russell3000-Shard-Status (fin_layer)
            "ivArchive":        master.get("ivArchive",  {}),   # IV-Archiv-Status (iv_layer)
            "tearsheet":        _tearsheet_block_safe(master),  # v5.51.0 (#110): Projektion fuer Client-Tearsheet
        }
    except Exception as e:
        log.warning(f"  [SNAPSHOT] Fehler: {e}")
        return {"ok": False, "reason": f"exception: {e}"}


# ── HAUPTPROGRAMM ─────────────────────────────────────────────────────────────

# ═══════════════════════════════════════════════════════════════════════════════
# MARKET SNAPSHOT (v1.0, 26.07.2026)
# Schreibt alle berechneten Indikatoren aus results[] in einen eigenen KV-Key.
# Wird von externen Konsumenten (z.B. GuidelineIQ-Companion, künftige Apps)
# gelesen — unabhängig vom Track-Record und ohne zusätzliche API-Calls.
# Nutzt push_to_cloudflare_kv() für Konsistenz mit dem restlichen Aggregator.
# ═══════════════════════════════════════════════════════════════════════════════

def calc_score_divergences(regime: str, ios_market: dict, breadth_osc: dict) -> list:
    """Score-Paar-Divergenz-Detektor (SUITE.md Backlog #11, 28.07.2026).

    Prüft methodisch unabhängige Sub-Scores auf signifikante Widersprüche.
    Divergenzen sind kein Fehler — sie sind eigenständige Information:
    "Das Signal ist widersprüchlich, hier ist warum."

    Server-seitig verfügbare Paare (alle Inputs im nächtlichen Snapshot):
      1. Regime vs. IOS-Market-Score   — Makro-Klassifikation vs. Breiten-Score
      2. IOS-Trend vs. IOS-Breadth     — Trend-Leadership ohne Marktbreite
      3. Breadth-Oszillator vs. Regime — McClellan vs. Makro-Regime-Richtung

    Rückgabe: Liste von Divergenz-Objekten, leer wenn keine signifikante Divergenz.
    Jedes Objekt: {type, severity, scoreA, scoreB, delta, label, explanation}
    severity: "low" | "medium" | "high"
    """
    divergences = []

    def _add(dtype, severity, score_a, score_b, delta, label, explanation):
        divergences.append({
            "type":        dtype,
            "severity":    severity,
            "scoreA":      score_a,
            "scoreB":      score_b,
            "delta":       delta,
            "label":       label,
            "explanation": explanation,
        })

    regime_up = (regime or "NEUTRAL").upper()
    is_bull   = any(x in regime_up for x in ("BULL", "POST_PANIC"))
    is_stress = any(x in regime_up for x in ("STRESS", "BEAR"))

    ios       = ios_market or {}
    ios_score = ios.get("iosMarketScore")       # 0–100
    ios_trend = ios.get("iosMarketTrend")       # 0–35
    ios_bread = ios.get("iosMarketBreadth")     # 0–25
    ios_dec   = ios.get("iosMarketDecision", "") # "SELEKTIV — Qualitäts-Setups begünstigt" etc.

    mcl       = (breadth_osc or {}).get("mclellan")  # McClellan-Wert, kann None sein

    # ── Paar 1: Regime vs. IOS-Market-Score ──────────────────────────────────
    # Klassischer Widerspruch aus SUITE.md #11:
    # MSE zeigt STRESS, IOS zeigt Kaufsignal — oder umgekehrt.
    if ios_score is not None:
        if is_stress and ios_score >= 65:
            # Regime warnt, IOS-Score kauft — gefährliche Diskrepanz
            sev = "high" if ios_score >= 75 else "medium"
            _add(
                dtype="regime_vs_ios",
                severity=sev,
                score_a=regime_up,
                score_b=ios_score,
                delta=ios_score,
                label=f"Regime {regime_up} ↔ IOS {ios_score}/100 ({ios_dec})",
                explanation=(
                    f"Das Makro-Regime ({regime_up}) signalisiert erhöhtes Risiko, "
                    f"während der IOS-Market-Score ({ios_score}/100) gleichzeitig "
                    f"\"{ios_dec}\" anzeigt. Beide Scores sind methodisch unabhängig: "
                    f"das Regime basiert auf VIX-Termstruktur, der IOS-Score auf "
                    f"Trend/Breadth/Rotation/Risk-Subkomponenten. Die Divergenz deutet "
                    f"auf eine gespaltene Marktlage hin — selektiver Einsatz empfohlen, "
                    f"kein breites Exposure."
                ),
            )
        elif is_bull and ios_score <= 40:
            # Regime bullisch, IOS-Score schwach — Bull-Trap-Risiko
            sev = "high" if ios_score <= 30 else "medium"
            _add(
                dtype="regime_vs_ios",
                severity=sev,
                score_a=regime_up,
                score_b=ios_score,
                delta=100 - ios_score,
                label=f"Regime {regime_up} ↔ IOS {ios_score}/100 ({ios_dec})",
                explanation=(
                    f"Das Makro-Regime ({regime_up}) ist bullisch (VIX-Termstruktur "
                    f"im Contango), aber der IOS-Market-Score ({ios_score}/100) zeigt "
                    f"schwache interne Marktdynamik. Mögliche Ursache: "
                    f"Regime-Klassifikation reagiert schneller auf Makro-Normalisierung "
                    f"als die Breiten-/Rotations-Metriken des IOS. "
                    f"Strategie-Timing mit Vorsicht: Regime-Gate allein reicht nicht."
                ),
            )

    # ── Paar 2: IOS-Trend vs. IOS-Breadth ────────────────────────────────────
    # "Leadership-Rallye ohne Breite" — klassisches Warnsignal vor Trendumkehr.
    # Wenige große Titel ziehen den Index, Mehrheit der Ticker schwächelt.
    if ios_trend is not None and ios_bread is not None:
        trend_pct = ios_trend / 35   # normiert 0–1
        bread_pct = ios_bread / 25   # normiert 0–1
        gap = trend_pct - bread_pct  # positiv = Trend stärker als Breite

        if gap >= 0.35:  # mind. 35%-Punkte Differenz (normiert)
            sev = "high" if gap >= 0.55 else "medium"
            _add(
                dtype="trend_vs_breadth",
                severity=sev,
                score_a=round(ios_trend, 1),
                score_b=round(ios_bread, 1),
                delta=round(gap * 100, 1),
                label=f"IOS-Trend {ios_trend}/35 ↔ IOS-Breadth {ios_bread}/25",
                explanation=(
                    f"Der IOS-Trend-Score ({ios_trend}/35) ist deutlich stärker als "
                    f"der IOS-Breadth-Score ({ios_bread}/25) — klassisches Zeichen "
                    f"einer Leadership-Rallye ohne breite Marktpartizipation. "
                    f"Wenige Sektoren/Titel treiben den Trend, die Mehrheit des "
                    f"Marktes partizipiert nicht. Historisch erhöhtes Umkehrrisiko, "
                    f"besonders für Breakout- und Momentum-Setups."
                ),
            )
        elif gap <= -0.35:
            # Breite stark, Trend schwach — ungewöhnlich bullische Internals ohne Trend
            sev = "medium"
            _add(
                dtype="trend_vs_breadth",
                severity=sev,
                score_a=round(ios_trend, 1),
                score_b=round(ios_bread, 1),
                delta=round(abs(gap) * 100, 1),
                label=f"IOS-Breadth {ios_bread}/25 ↔ IOS-Trend {ios_trend}/35",
                explanation=(
                    f"Der IOS-Breadth-Score ({ios_bread}/25) übersteigt deutlich "
                    f"den IOS-Trend-Score ({ios_trend}/35). Breite Marktpartizipation "
                    f"ohne klaren Trend-Anker. Mögliches Frühzeichen einer "
                    f"Trendwende (Akkumulations-Phase) oder Mean-Reversion-Umfeld. "
                    f"Swing- und MR-Strategien bevorzugen, Momentum-Setups abwarten."
                ),
            )

    # ── Paar 3: Breadth-Oszillator (McClellan) vs. Regime ────────────────────
    # McClellan misst kurzfristige Advance/Decline-Dynamik (~19/39T EMA).
    # Starke Divergenz zum Regime deutet auf Regime-Lag oder Trendwende hin.
    if mcl is not None:
        if is_stress and mcl >= 40:
            # Regime warnt, McClellan zeigt Erholung — Post-Panic-Kandidat?
            sev = "high" if mcl >= 80 else "medium"
            _add(
                dtype="breadth_vs_regime",
                severity=sev,
                score_a=regime_up,
                score_b=round(mcl, 1),
                delta=round(mcl, 1),
                label=f"McClellan +{round(mcl,1)} ↔ Regime {regime_up}",
                explanation=(
                    f"Der McClellan-Breadth-Oszillator ({round(mcl,1):+.1f}) zeigt "
                    f"starke Advance-Dominanz, während das Makro-Regime ({regime_up}) "
                    f"noch Stress signalisiert. Mögliche Interpretation: "
                    f"Breadth erholt sich früher als VIX-Termstruktur normalisiert — "
                    f"klassisches POST_PANIC-Muster. Mean-Reversion-Setups prüfen, "
                    f"Regime-Upgrade beobachten."
                ),
            )
        elif is_bull and mcl <= -40:
            # Regime bullisch, McClellan zeigt breite Schwäche
            sev = "high" if mcl <= -80 else "medium"
            _add(
                dtype="breadth_vs_regime",
                severity=sev,
                score_a=regime_up,
                score_b=round(mcl, 1),
                delta=round(abs(mcl), 1),
                label=f"McClellan {round(mcl,1):.1f} ↔ Regime {regime_up}",
                explanation=(
                    f"Der McClellan-Breadth-Oszillator ({round(mcl,1):+.1f}) zeigt "
                    f"breite Marktveräußerung, während das Makro-Regime ({regime_up}) "
                    f"noch bullisch klassifiziert. VIX-Termstruktur reagiert oft "
                    f"verzögert auf interne Marktbewegungen. "
                    f"Regime-Downgrade-Risiko erhöht — Positionsgrößen reduzieren, "
                    f"Breakout-Setups pausieren."
                ),
            )

    return divergences


def calc_breadth_oscillator(results: list, tday: str, regime: str = None) -> dict:
    """UIQ Breadth-Oszillator nach McClellan-Methodik (27.07.2026, SUITE.md Backlog #12).

    Berechnet aus dem Scan-Universum (~700 Ticker) täglich Advances/Declines und
    daraus den McClellan-Oszillator (EMA19 − EMA39 der Net-Advance-Zeitreihe).
    Kein externer Datenfeed — Rohdaten stammen aus dem nächtlichen Ticker-Scan
    (process_ticker() setzt advance=True/False/None pro Ticker).

    Abgrenzung: Eigenes UIQ-Universum (~700 Titel), NICHT der offizielle NYSE-NYMO.
    Intern konsistent; für UIQ-Strategie-Logik ausreichend.

    Signallogik (bewusst einfach):
      > +50  SEHR_BULLISH — breite Marktbeteiligung, seltenes Signal
      > +10  BULLISH      — Mehrheit advances
      -10…+10 NEUTRAL
      < -10  BEARISH      — Mehrheit declines
      < -50  SEHR_BEARISH — breite Kapitulation
    """
    BREADTH_DIR = "data/breadth_history"

    # ── Schritt 1: Heutige Advance/Decline aus results ────────────────────────
    advances  = sum(1 for r in results if r.get("advance") is True)
    declines  = sum(1 for r in results if r.get("advance") is False)
    unchanged = len(results) - advances - declines
    net_ad    = advances - declines
    total     = advances + declines
    ad_ratio  = round(advances / total, 3) if total > 0 else None

    log.info(f"[BREADTH] {tday}: ▲{advances} ▼{declines} ≡{unchanged} | NetAD={net_ad:+d}")

    # ── Schritt 2: Tages-Eintrag ins Archiv schreiben ────────────────────────
    try:
        import os as _os
        _os.makedirs(BREADTH_DIR, exist_ok=True)
        today_path = _os.path.join(BREADTH_DIR, f"{tday}.json")
        with open(today_path, "w") as _f:
            json.dump({
                "date":       tday,
                "advances":   advances,
                "declines":   declines,
                "unchanged":  unchanged,
                "net_ad":     net_ad,
                "ad_ratio":   ad_ratio,
                "total":      total,
                "regimeUsed": regime or "unknown",
            }, _f)
    except Exception as _e:
        log.warning(f"[BREADTH] Archiv-Write fehlgeschlagen: {_e}")

    # ── Schritt 3: Archiv laden (chronologisch) ───────────────────────────────
    archive = []
    try:
        import glob as _glob, os as _os
        for fp in sorted(_glob.glob(_os.path.join(BREADTH_DIR, "*.json"))):
            try:
                with open(fp) as _f:
                    archive.append(json.load(_f))
            except Exception:
                continue
    except Exception:
        pass

    archive_days   = len(archive)
    net_ad_series  = [e["net_ad"] for e in archive]

    # ── Regime-Streak: konsekutive Tage mit identischem Regime ───────────────
    regime_streak = 0
    if regime and archive:
        for _entry in reversed(archive):
            if _entry.get("regimeUsed") == regime:
                regime_streak += 1
            else:
                break

    # ── Schritt 4: EMA19 und EMA39 → McClellan-Oszillator ───────────────────
    def _ema(values, period):
        if not values:
            return []
        k = 2.0 / (period + 1)
        out = [float(values[0])]
        for v in values[1:]:
            out.append(v * k + out[-1] * (1.0 - k))
        return out

    ema19_s = _ema(net_ad_series, 19)
    ema39_s = _ema(net_ad_series, 39)

    ema19      = round(ema19_s[-1], 2) if ema19_s else None
    ema39      = round(ema39_s[-1], 2) if ema39_s else None
    oscillator = round(ema19 - ema39, 2) if (ema19 is not None and ema39 is not None) else None

    if oscillator is None:        signal = "N/A"
    elif oscillator > 50:         signal = "SEHR_BULLISH"
    elif oscillator > 10:         signal = "BULLISH"
    elif oscillator > -10:        signal = "NEUTRAL"
    elif oscillator > -50:        signal = "BEARISH"
    else:                         signal = "SEHR_BEARISH"

    log.info(f"[BREADTH] McClellan={oscillator} | EMA19={ema19} EMA39={ema39} | "
             f"Signal={signal} | {archive_days}T Archiv | Streak={regime_streak}T")

    return {
        "mclellan":    oscillator,   # Primär-Key für calc_score_divergences + Frontend
        "oscillator":  oscillator,   # Alias (Rückwärtskompatibilität)
        "ema19":       ema19,
        "ema39":       ema39,
        "advances":    advances,
        "declines":    declines,
        "unchanged":   unchanged,
        "adRatio":     ad_ratio,
        "netAd":       net_ad,
        "signal":      signal,
        "archiveDays": archive_days,
        "regimeStreak": regime_streak,
    }


def _write_market_snapshot(results: list, tday: str) -> bool:
    if not results:
        log.warning("[MARKET] results[] leer — Market-Snapshot übersprungen.")
        return False

    def pick(r, *keys):
        """Erstes verfügbares Feld aus r, probiert alle Namens-Varianten."""
        for k in keys:
            if k in r and r[k] is not None:
                return r[k]
        return None

    tickers_out = []
    for r in results:
        sym = r.get("sym") or r.get("symbol") or r.get("ticker")
        price = r.get("price") or r.get("close") or r.get("lastPrice")
        if not sym or price is None:
            continue
        tickers_out.append({
            # -- Basis -----------------------------------------------------
            "symbol":             sym,
            "price":              float(price),
            "regime":             pick(r, "regime", "markovRegime", "trend"),
            "grade":              pick(r, "grade"),
            "compositeScore":     pick(r, "compositeScore", "score", "totalScore"),
            # -- Options-Strategie-Scores (v3: Kern fuer CSP/CC-Consumer) ---
            "scoreCsp":           pick(r, "scoreCsp", "score_csp"),
            "scoreCc":            pick(r, "scoreCc", "score_cc"),
            # -- Implizite Volatilitaet ------------------------------------
            # ivRank/ivPercentile bleiben vorerst None: IV-Archiv braucht
            # 30 Handelstage, Stand 26.07.2026 sind es 15. Fuellen sich ab
            # ca. Mitte August selbst. ivAtm/ivExpiry sind der Ersatz bis dahin.
            "ivAtm":              pick(r, "ivAtm", "iv_atm"),
            "ivDte":              pick(r, "ivDte", "iv_dte"),
            "ivExpiry":           pick(r, "ivExpiry", "iv_expiry"),
            "ivRank":             pick(r, "ivRank", "iv_rank"),
            "ivPercentile":       pick(r, "ivPercentile", "iv_percentile"),
            # -- Historische Volatilitaet / Range ---------------------------
            "hvp":                pick(r, "hvp", "HVP", "hist_vol_pct"),
            "hv10":               pick(r, "hv10", "hv_10"),
            "atr":                pick(r, "atr", "atr14", "ATR"),
            # -- Strike-Anker ----------------------------------------------
            # chanHigh3sd/chanLow3sd = 3-Sigma-Band des Regressionskanals;
            # liefert die statistische Bandbreite direkt (besser als ATR allein).
            "chanHigh3sd":        pick(r, "chanHigh3sd", "chan_high_3sd"),
            "chanLow3sd":         pick(r, "chanLow3sd", "chan_low_3sd"),
            "high52":             pick(r, "high52", "high_52"),
            "low52":              pick(r, "low52", "low_52"),
            "pctFromHigh52":      pick(r, "pctFromHigh52", "pct_from_high52"),
            "distToPocPct":       pick(r, "distToPocPct", "dist_to_poc_pct"),
            # -- Assignment-Naehe ------------------------------------------
            "nearestSellStopPct": pick(r, "nearestSellStopPct"),
            "nearestBuyStopPct":  pick(r, "nearestBuyStopPct"),
            "dist50":             pick(r, "dist50", "dist_50"),
            "dist200":            pick(r, "dist200", "dist_200"),
            # -- Risikoflags -----------------------------------------------
            "squeezeRisk":        pick(r, "squeezeRisk", "squeeze_risk"),
            "warnLevel":          pick(r, "warnLevel", "warn_level"),
            "overheat":           pick(r, "overheat"),
            # -- Trend / Momentum ------------------------------------------
            "ema50":              pick(r, "ema50", "EMA50"),
            "ema200":             pick(r, "ema200", "EMA200"),
            "sma150":             pick(r, "sma150", "SMA150", "sma_150"),
            "ema200SlopeUp":      pick(r, "ema200SlopeUp"),
            "rsi14":              pick(r, "rsi14", "rsi", "RSI"),
            "macdLine":           pick(r, "macdLine", "macd_line"),
            "macdSignal":         pick(r, "macdSignal", "macd_signal"),
            "macdHist":           pick(r, "macdHist", "macd_hist"),
            "bbPos":              pick(r, "bbPos", "bb_pos"),
            "zScore":             pick(r, "zScore", "z_score"),
            # -- Liquiditaet -----------------------------------------------
            "volRatio":           pick(r, "volRatio", "volumeRatio", "vol_ratio"),
            "avgVol20":           pick(r, "avgVol20", "avg_vol20"),
            # -- RS-Rank Score (IOS Konzept-Integration, August 2026) ------
            "rsScore":            pick(r, "rsScore"),      # 0-100, kombiniert SPY+IWM
            "rsScoreSpy":         pick(r, "rsScoreSpy"),   # 0-100 vs. SPY
            "rsScoreIwm":         pick(r, "rsScoreIwm"),   # 0-100 vs. IWM
            "rsNewHigh":          pick(r, "rsNewHigh"),    # bool: RS-Line auf 63T-Hoch
            "rsGrade":            pick(r, "rsGrade"),      # A+/A/B.../F
            # -- Anchored VWAP (Zeiierman-Konzept, August 2026) -----------
            "avwap":              pick(r, "avwap"),            # EWMA-VWAP ab 52W-Tief
            "avwapAnchorDate":    pick(r, "avwapAnchorDate"),  # Datum des Ankerpunkts
            "avwapAnchorPrice":   pick(r, "avwapAnchorPrice"), # Preis am Ankerpunkt (52W-Low)
            "distToAvwapPct":     pick(r, "distToAvwapPct"),   # % Abstand Kurs zu AVWAP
            "avwapAbove":         pick(r, "avwapAbove"),        # bool: Kurs über AVWAP
            "avwapSlope":         pick(r, "avwapSlope"),        # % Änderung AVWAP über 5 Bars
            # -- Order Blocks (Hybrid Detector, August 2026) ---------------
            "obBullHigh":         pick(r, "obBullHigh"),    # Oberkante bester Bullish OB
            "obBullLow":          pick(r, "obBullLow"),     # Unterkante
            "obBullDate":         pick(r, "obBullDate"),    # Datum der OB-Entstehung
            "obBullScore":        pick(r, "obBullScore"),   # qualityScore
            "obBullDistPct":      pick(r, "obBullDistPct"), # % Abstand Kurs zu OB
            "obBullMitPct":       pick(r, "obBullMitPct"),  # % Mitigation 0-100
            "obBullVolPct":       pick(r, "obBullVolPct"),  # Bull-Volumen-Anteil %
            "obBearHigh":         pick(r, "obBearHigh"),
            "obBearLow":          pick(r, "obBearLow"),
            "obBearDate":         pick(r, "obBearDate"),
            "obBearScore":        pick(r, "obBearScore"),
            "obBearDistPct":      pick(r, "obBearDistPct"),
            "obBearMitPct":       pick(r, "obBearMitPct"),
            "obBearVolPct":       pick(r, "obBearVolPct"),  # Bear-Volumen-Anteil %
            "obBullCount":        pick(r, "obBullCount"),   # Anzahl aktiver Bull-OBs
            "obBearCount":        pick(r, "obBearCount"),
            # -- TVA Indicators (August 2026) ----------------------------
            "adx":                pick(r, "adx"),              # ADX-Wert (Trend-Stärke 0-100)
            "diPlus":             pick(r, "diPlus"),           # DI+ (Aufwärtsdruck)
            "diMinus":            pick(r, "diMinus"),          # DI- (Abwärtsdruck)
            "efficiencyRatio":    pick(r, "efficiencyRatio"),  # ER 0-1 (Trend-Effizienz)
            "tvaRegime":          pick(r, "tvaRegime"),        # 8-Regime-Klassifikation
            "tvaRegimeConf":      pick(r, "tvaRegimeConf"),    # Konfidenz 0-100%
            "chopIndex":          pick(r, "chopIndex"),        # Chop 0-100 (hoch=choppy)
            "chopLabel":          pick(r, "chopLabel"),        # None/Low/Moderate/High/Extreme
            # -- TVA Sprint A (August 2026) --------------------------------
            "trendScore":         pick(r, "trendScore"),       # f_stdTrendScore −100..+100
            "confluenceScore":    pick(r, "confluenceScore"),  # f_confluenceScore 0-100 (5 Faktoren)
            # -- Earnings Calendar (August 2026) -------------------------
            "earningsDate":       pick(r, "earningsDate"),   # ISO-Datum nächste Earnings
            "earningsDTE":        pick(r, "earningsDTE"),    # Tage bis Earnings
            "earningsEPS":        pick(r, "earningsEPS"),    # EPS-Schätzung
            "earningsRevEst":     pick(r, "earningsRevEst"), # Revenue-Schätzung
            # Hinweis: kein "timestamp" pro Ticker — identisch fuer alle 700
            # und bereits im Header als "run". Spart ~35 KB pro Snapshot.
        })

    if not tickers_out:
        log.warning("[MARKET] Keine Ticker mit sym+price — Market-Snapshot übersprungen.")
        return False

    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    snapshot = {
        "v":       3,          # Schema v3 (26.07.2026): Options-Feldset (CSP/CC)
        "tday":    tday,       # letzter echter Handelstag (nicht notwendig = heute)
        "run":     run_ts,     # tatsächlicher Lauf-Zeitpunkt (kann Wochenende sein)
        "count":   len(tickers_out),
        "tickers": tickers_out,
    }

    # Datumsbezogener Key: market:snapshot:YYYY-MM-DD (letzter Handelstag).
    # Doppelpunkt-Schema konsistent zu tr:snap:*/tr:eval:* (26.07.2026).
    kv_key = f"market:snapshot:{tday}"
    ok = push_to_cloudflare_kv(snapshot, key=kv_key)

    # Alias-Key: market:snapshot:latest — immer aktuellster Lauf, unabhaengig vom
    # Kalendertag. Frontend liest diesen Key zuerst → funktioniert an Wochenenden
    # und Feiertagen ohne Sonderfallbehandlung, solange der letzte Werktag-Lauf
    # erfolgreich war. Das Feld "tday" im Payload zeigt den echten Handelstag.
    if ok:
        push_to_cloudflare_kv(snapshot, key="market:snapshot:latest")
        log.info(f"[MARKET] ✅ market:snapshot:{tday} + market:snapshot:latest — "
                 f"{len(tickers_out)} Ticker, {len(tickers_out[0])-3} Felder/Ticker")
    return ok


def main():
    start_time = time.time()
    import time as _time
    _t0 = _time.time()
    def _t(label):
        elapsed = round(_time.time() - _t0, 1)
        print(f"[T+{elapsed}s] {label}", flush=True)
    _t(f"START — UnderlyingIQ Market Aggregator v{AGGREGATOR_VERSION}")
    log.info("=" * 60)
    log.info(f"UnderlyingIQ Market Aggregator v{AGGREGATOR_VERSION}")
    log.info(f"Start: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    log.info("=" * 60)

    # ── CODE-VERIFIKATION (Gemini-Empfehlung) ────────────────────────────────
    _src = open(__file__).read()
    _zl = _src.count(chr(10))
    _2y = '["2y", period' in _src
    _ema = 'c.get("ema50")' in _src
    _guard = 'available = len(closes)' in _src
    log.info(f"[VERIFY] Zeilen={_zl} | 2y_first={_2y} | ema50_in_shortlist={_ema} | adaptive_guard={_guard}")
    # ── ENDE VERIFIKATION ─────────────────────────────────────────────────────

    # 1. Ticker-Universum aufbauen
    tickers = build_ticker_universe()
    _t(f"Ticker-Universum: {len(tickers)} Titel")
    log.info(f"\n📋 Ticker-Universum: {len(tickers)} Titel")

    # NEU (30.06.2026): bekannte Universe-Liste separat in KV pushen — der ko-ai
    # Worker gleicht Extra-Ticker-Vorschläge (Fibo-Tab) dagegen ab, um Doppel-
    # Einreichungen für bereits vorhandene Ticker gar nicht erst in die Pending-
    # Review-Liste zu lassen (sonst unnötiger Admin-Aufwand für längst vorhandene
    # Ticker wie z.B. AAPL).
    push_to_cloudflare_kv(tickers, key="known_universe_tickers")

    # Krypto separat
    stock_tickers  = [t for t in tickers if not t.endswith("-USD")]
    crypto_tickers = [t for t in tickers if t.endswith("-USD")]
    log.info(f"   Aktien/ETFs: {len(stock_tickers)} | Krypto: {len(crypto_tickers)}")

    # 2. Marktdaten laden
    _t("VOR fetch_batch — Downloads starten jetzt")
    log.info(f"\n📥 Lade Marktdaten...")
    hist_data = fetch_batch(stock_tickers, period="1y", max_workers=12)  # OOM-Fix

    # Degradations-Check (SWOT №35, 07.08.2026): zu wenig valide Daten = yfinance-Problem
    # → Vortages-KV weiterverwenden statt Totalabbruch
    _valid_count = sum(1 for df in hist_data.values() if df is not None and len(df) >= 20)
    _total_count = len(stock_tickers)
    _valid_pct   = _valid_count / _total_count if _total_count > 0 else 0
    log.info(f"  Valide Ticker: {_valid_count}/{_total_count} ({_valid_pct:.0%})")

    if _valid_pct < 0.50:
        # Weniger als 50% valide = yfinance-Ausfall, nicht normale Datenlücken
        log.error(
            f"  ⚠️  DEGRADED MODE: Nur {_valid_pct:.0%} der Ticker valide — "
            f"yfinance-Problem vermutet. Vortages-KV wird beibehalten (kein Upload)."
        )
        # NACHGERUESTET (24.08.2026, Backlog №35-Vervollstaendigung): Der alte
        # Kommentar hier versprach "master['meta']['degraded'] = True wird
        # weiter unten gesetzt" -- strukturell unmoeglich, weil sys.exit()
        # VOR dem Bau des master-Dicts passiert. Ergebnis bisher: KV blieb
        # zwar unangetastet (kein Datenverlust), aber das Frontend hatte
        # KEINE Moeglichkeit, den Degraded-Zustand zu erkennen -- Nutzer sahen
        # kommentarlos veraltete Daten. Fix: separater, kleiner KV-Key
        # "degraded_status", unabhaengig von master_market_data, den das
        # Frontend zusaetzlich abfragen kann fuer einen Hinweis-Banner.
        _degraded_status = {
            "degraded":      True,
            "reason":        "yfinance_low_valid_pct",
            "validPct":      round(_valid_pct, 3),
            "validCount":    _valid_count,
            "totalCount":    _total_count,
            "detectedAt":    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        push_to_cloudflare_kv(_degraded_status, key="degraded_status")
        import sys
        sys.exit(0)   # Sauberer Exit: kein KV-Überschreiben, GHA-Run grün

    # Krypto mit 6 Monaten
    if crypto_tickers:
        log.info(f"   Lade Krypto-Daten ({len(crypto_tickers)} Ticker)...")
        crypto_data = fetch_batch(crypto_tickers, period="6mo", max_workers=5)  # OOM-Fix
        hist_data.update(crypto_data)

    # 3. Indikatoren berechnen
    log.info(f"\n⚙️  Berechne Indikatoren...")
    results = []
    errors  = []

    for ticker, df in hist_data.items():
        result = process_ticker(ticker, df)
        if "error" in result:
            errors.append(result)
        else:
            results.append(result)

    # ── RS-Rating Stufe 2: Perzentil-Ranking über das gesamte Scan-Universum ──────────
    # Wird genau EINMAL nach Abschluss der Ticker-Schleife berechnet.
    # Nur Ticker mit gültigem perfRsRaw nehmen am Ranking teil (>=6M-Daten).
    # rsRating 0-99 (Perzentil): 99 = stärkster Titel, 50 = Median.
    _rs_eligible = [(r, r["perfRsRaw"]) for r in results if r.get("perfRsRaw") is not None]
    if len(_rs_eligible) >= 2:
        _rs_sorted_vals = sorted(v for _, v in _rs_eligible)
        _n = len(_rs_sorted_vals)
        for r, raw in _rs_eligible:
            # bisect: Anzahl Werte strikt kleiner als raw = Rang (0-basiert)
            import bisect as _bisect
            rank = _bisect.bisect_left(_rs_sorted_vals, raw)
            r["rsRating"] = round(rank / (_n - 1) * 99) if _n > 1 else 50
        log.info(f"   [RS-Rating] {len(_rs_eligible)}/{len(results)} Ticker gerankt — "
                 f"Median-Raw: {round(_rs_sorted_vals[_n//2],2)}")
    else:
        log.warning(f"   [RS-Rating] Zu wenige Ticker mit perfRsRaw ({len(_rs_eligible)}) — übersprungen")
    # ── Ende RS-Rating Stufe 2 ────────────────────────────────────────────────────────────

    # ── RS-RANK SCORE (IOS Konzept-Integration, August 2026) ──────────────────────────────
    # Berechnung nach fetch_batch, da hist_data (SPY, IWM) jetzt verfügbar.
    # Schreibt rsScore/rsScoreSpy/rsScoreIwm/rsNewHigh/rsGrade in results[].
    log.info(f"\n📐 RS-Rank Score berechnen (SPY + IWM Benchmark)...")
    _spy_hist = hist_data.get("SPY")
    _iwm_hist = hist_data.get("IWM")
    _rs_rank_ok = 0
    _rs_rank_skip = 0
    if _spy_hist is not None and _iwm_hist is not None:
        for _r in results:
            _sym = _r.get("sym")
            _t_hist = hist_data.get(_sym)
            if _t_hist is None or _sym in ("SPY", "QQQ", "IWM", "RSP", "DIA", "VTI", "MDY", "IJR"):
                _rs_rank_skip += 1
                continue
            _rs = compute_rs_rank_score(_t_hist, _spy_hist, _iwm_hist)
            _r["rsScore"]    = _rs.get("rs_score")
            _r["rsScoreSpy"] = _rs.get("rs_score_spy")
            _r["rsScoreIwm"] = _rs.get("rs_score_iwm")
            _r["rsNewHigh"]  = _rs.get("rs_new_high")
            _r["rsGrade"]    = _rs.get("rs_grade")
            if _rs.get("rs_score") is not None:
                _rs_rank_ok += 1
            else:
                _rs_rank_skip += 1
        log.info(f"   [RS-Rank] ✅ {_rs_rank_ok} Ticker berechnet, {_rs_rank_skip} übersprungen")
    else:
        log.warning("   [RS-Rank] SPY oder IWM hist_data fehlt — RS-Rank Score übersprungen")
    # ── Ende RS-Rank Score ────────────────────────────────────────────────────────────────

    # ── EARNINGS CALENDAR (August 2026) ──────────────────────────────────────────────────────
    # Nach fetch_batch: Earnings für alle nicht-ETF/Krypto Ticker abrufen.
    # Ein yf.Ticker()-Call pro Ticker aber sequenziell — kein paralleler Overhead.
    # Batch-Size-Limit: max 200 Ticker um GHA-Timeout zu vermeiden.
    log.info(f"\n📅 Earnings Calendar abrufen (max 200 US-Aktien)...")
    _AVWAP_SKIP_SET_EARN = set(SECTOR_ETFS + CRYPTO_TICKERS)
    _earn_candidates = [
        r for r in results
        if r.get("sym") not in _AVWAP_SKIP_SET_EARN
        and not (r.get("sym") or "").endswith("-USD")
    ][:200]  # Limit auf 200 um Timeout zu vermeiden

    _earn_ok = 0
    _earn_skip = 0
    from earnings_status import classify_earnings as _classify_earn
    for _r in _earn_candidates:
        _sym = _r.get("sym")
        _earn = compute_earnings_calendar(_sym)
        _r["earningsDate"]   = _earn.get("earningsDate")
        _r["earningsDTE"]    = _earn.get("earningsDTE")
        _r["earningsEPS"]    = _earn.get("earningsEPS")
        _r["earningsRevEst"] = _earn.get("earningsRevEst")
        _r["earningsStatus"] = _classify_earn(True, _earn.get("earningsLookup"), _earn.get("earningsDTE"))  # v5.47.0
        if _earn.get("earningsDate"):
            _earn_ok += 1
        else:
            _earn_skip += 1
    log.info(f"   [Earnings] ✅ {_earn_ok} Dates gefunden, {_earn_skip} ohne Datum")
    # v5.47.0: Zustandsverteilung ueber ALLE Ergebnisse (additiv, nur Log)
    from collections import Counter as _Cnt
    log.info(f"   [Earnings] Status: {dict(_Cnt(r.get('earningsStatus') for r in results))}")
    # ── Ende Earnings Calendar ────────────────────────────────────────────────────────────────

    # ── IV-PERZENTIL-DATEN (06./07.09.2026, Axel-Fund) ──────────────────────────────────────
    # Echte implizite-Volatilitaets-Perzentil-Daten aus einem taeglich/woechentlich
    # aktualisierten oeffentlichen Fork (github.com/ahsub/options-vol-data, urspruenglich
    # github.com/lvg77/options-vol-data — Scraper war seit 03.08.2025 defekt, von Axel/Claude
    # repariert und geforkt). Liefert fuer ~5.400 Titel (inkl. ADRs) die Spalte
    # "days_percentile" im Format "597/45%ile" — d.h. die aktuelle implizite Volatilitaet
    # ist hoeher als 45% der letzten 597 Tageswerte. Das ist eine ECHTE IV-Perzentil-Kennzahl,
    # im Unterschied zu UIQs eigenem "hvp"-Feld (calc_hv_percentile(), Zeile ~6166), das ein
    # Perzentil der HISTORISCHEN (realisierten) Volatilitaet ist, nicht der impliziten.
    # WICHTIG: dies ist eine ERGAENZUNG, kein Ersatz — "hvp" bleibt unveraendert bestehen und
    # dient weiterhin als Fallback fuer alle Ticker, die in der externen Quelle nicht enthalten
    # sind (die Quelle deckt kein 1:1-identisches Universum ab). Neue Felder bewusst mit "ivp"-
    # Praefix benannt, um jede Verwechslung mit dem bestehenden "hvp"-Feld auszuschliessen.
    # Ein einzelner Bulk-Fetch fuer ALLE Ticker (nicht pro Ticker), analog zum RS-Rating-Muster.
    log.info(f"\n📈 IV-Perzentil-Daten abrufen (externe Quelle, ein Bulk-Fetch)...")
    _ivp_lookup = fetch_iv_percentile_data()
    _ivp_ok = 0
    _ivp_skip = 0
    if _ivp_lookup:
        for _r in results:
            _sym = _r.get("sym")
            _ivp = _ivp_lookup.get(_sym)
            if _ivp:
                _r["ivpPercentile"] = _ivp.get("percentile")
                _r["ivpDays"]       = _ivp.get("days")
                _r["ivpCurIv"]      = _ivp.get("cur_iv")
                _r["ivpHv20"]       = _ivp.get("hv20")
                _r["ivpHv50"]       = _ivp.get("hv50")
                _r["ivpHv100"]      = _ivp.get("hv100")
                _r["ivpUpdate"]     = _ivp.get("update")
                _ivp_ok += 1
            else:
                _r["ivpPercentile"] = None
                _r["ivpDays"]       = None
                _r["ivpCurIv"]      = None
                _r["ivpHv20"]       = None
                _r["ivpHv50"]       = None
                _r["ivpHv100"]      = None
                _r["ivpUpdate"]     = None
                _ivp_skip += 1
        log.info(f"   [IVP] ✅ {_ivp_ok} Ticker mit echten IV-Perzentil-Daten, "
                 f"{_ivp_skip} ohne Treffer (hvp bleibt dort als Fallback aktiv)")
    else:
        # Fetch fehlgeschlagen (Netzwerk, leere/kaputte CSV, Quelle down) — NIEMALS den
        # gesamten Aggregator-Lauf deswegen abbrechen. Alle Ticker bekommen None fuer die
        # neuen Felder, hvp bleibt ueberall als Fallback aktiv, wie schon vor dieser Aenderung.
        for _r in results:
            _r["ivpPercentile"] = None
            _r["ivpDays"]       = None
            _r["ivpCurIv"]      = None
            _r["ivpHv20"]       = None
            _r["ivpHv50"]       = None
            _r["ivpHv100"]      = None
            _r["ivpUpdate"]     = None
        log.warning("   [IVP] Abruf fehlgeschlagen oder leer — alle Ticker auf hvp-Fallback")
    # ── Ende IV-Perzentil-Daten ──────────────────────────────────────────────────────────────

    # ── DISTRIBUTION DAYS (IOS Konzept-Integration, August 2026) ─────────────────────────
    # O'Neil/IBD: Index fällt >0.2% bei höherem Vol = institutionelles Verkaufen.
    # 4–5 DD in 25 Tagen = Watch, ≥6 DD = Danger.
    log.info(f"\n📊 Distribution Days berechnen (SPY + QQQ, 25T Lookback)...")
    _qqq_hist = hist_data.get("QQQ")
    if _spy_hist is not None and _qqq_hist is not None:
        distribution_days = compute_distribution_days(_spy_hist, _qqq_hist, lookback=25)
        log.info(f"   [DD] SPY: {distribution_days['dd_spy']} | QQQ: {distribution_days['dd_qqq']} "
                 f"| Severity: {distribution_days['dd_severity']} | Score: {distribution_days['dd_score']}")
        if distribution_days["dd_alert"]:
            log.warning(f"   [DD] ⚠️  DISTRIBUTION SIGNAL — {distribution_days['dd_severity'].upper()}: "
                        f"≥4 DD in 25 Tagen erkannt!")
    else:
        distribution_days = {"dd_spy": None, "dd_qqq": None, "dd_score": None,
                             "dd_alert": False, "dd_severity": "None"}
        log.warning("   [DD] SPY oder QQQ hist_data fehlt — Distribution Days übersprungen")
    # ── Ende Distribution Days ────────────────────────────────────────────────────────────

    _t(f"NACH fetch_batch — {len(results)} OK / {len(errors)} Fehler")
    log.info(f"   ✅ Erfolgreich: {len(results)} | ❌ Fehler: {len(errors)}")
    # Bars-Statistik (Gemini-Diagnose)
    _bars_all = [r.get("bars", 0) for r in results if r.get("bars")]
    if _bars_all:
        import numpy as _np
        log.info(f"   [DIAGNOSE] Ø-Bars: {_np.mean(_bars_all):.0f} | max: {max(_bars_all)} | >300: {sum(1 for b in _bars_all if b>300)}/{len(_bars_all)}")

    # 4. Externe Datenquellen
    log.info(f"\n🌐 Externe Datenquellen...")
    _t("Externe APIs: DIX/GEX, PCR, VIX, Fear&Greed, CAPE")
    dix_gex  = fetch_dix_gex() or {}   # Fallback auf leeres Dict wenn API nicht verfügbar
    pcr      = fetch_pcr_cboe() or {}   # CBOE-Versuch; Proxy-Fallback nach mse_history (s.u.)
    vix_term    = fetch_vix_term()
    vvix_skew_term = fetch_vvix_skew_live()
    # ── Market Snapshot: Single Source of Truth für alle Live-Preise ──────────
    log.info(f"  Market Snapshot (SPY/QQQ/Gold/Öl/Krypto/EU-Indizes)…")
    market_snapshot = fetch_market_snapshot()
    # Fear & Greed
    log.info(f"  Fear & Greed Index...")
    fear_greed  = fetch_fear_greed()
    # v4.3: Shiller CAPE gestrichen (80/20-Entscheidung 02.07.2026) — alle drei
    # Quellen defekt (FRED-Serie "CAPE" existiert nicht, multpl-Scrape fragil,
    # SPY-P/E-Fallback leer) UND kein kausaler Einfluss auf 2-30-Tage-Setups.
    # F&G Proxy-Fallback: v4.2 nach Schritt 5b verschoben — sector_rs existiert
    # hier noch nicht (latenter NameError-Crash bei CNN-API-Ausfall behoben).
    # IOS Market Score (Club-Integration)
    log.info(f"\n🏛️  IOS Market Score berechnen (Breadth/Rotation/Risk)...")
    ios_market = calc_ios_market_score(hist_data, vix_term)
    log.info(f"  Lade MSE History (VVIX/SKEW/VIX 252T für Z-Score-Kontext)...")
    mse_history = fetch_mse_history(days=252)

    # PCR-Proxy-Fallback: CBOE lieferte nichts (403) → intern aus VIX + VVIX ableiten
    if not pcr:
        log.info(f"  PCR-Proxy: berechne aus VIX-Termstruktur + VVIX (kein externer Call)...")
        pcr = calc_pcr_proxy(vix_term, mse_history) or {}

    # ── Makro Z-Scores: Abstraktions-Schicht für Deep-Reasoning ──────────────
    log.info(f"  Berechne Makro Z-Scores + Perzentile (252T-Kontext)...")
    macro_zscores = calc_macro_zscores(mse_history, pcr, vix_term, vvix_skew_term)

    # ── FINRA DIX-Proxy (ETF-Korb) ───────────────────────────────────────────
    # v5.49.0 (#114): Ablauf in _assemble_finra_dix() (testbar): CSV -> bei Fehlschlag
    # Aktualitaetspruefung -> Ablage unter dixEtfBasket* (OAuth-Ersatzweg nicht mehr im Ablauf).
    _assemble_finra_dix(dix_gex, fetch_finra_dix_csv)

    # BUGFIX (16.07.2026, Axel-Anfrage): "ETF-Modul-Lösung" statt Einzelfall —
    # vorher nur XLK als Proof-of-Concept. Liste identisch zur bereits
    # bestehenden Sektor-Überhitzung-Liste in axel-scanner (index.html
    # ~Zeile 15607), damit ALLE dort klickbaren Sektor-ETFs auch hier Holdings
    # bekommen. build_sector_holdings() war schon immer generisch parametrisiert
    # (etf_ticker, xlsx_path) — nur der Aufruf war XLK-only. Jetzt Config-Liste
    # + Schleife. Pro ETF: erst automatischer Download-Versuch von der
    # oeffentlichen SSGA-URL (Standardmuster fuer alle SPDR-Sektor-ETFs),
    # bei Fehlschlag Fallback auf lokal abgelegte Datei (wie bisher bei XLK) —
    # SO bleibt die bisherige manuelle Vorgehensweise als Sicherheitsnetz
    # bestehen, falls der automatische Download aus irgendeinem Grund (Bot-
    # Schutz, URL-Aenderung bei SSGA) nicht funktioniert.
    SECTOR_ETF_LIST = ["XLK", "XLY", "XLF", "XLE", "XLV", "XLI", "XLU", "XLP", "XLC", "XLB"]
    log.info(f"  Sektor-Holdings ({len(SECTOR_ETF_LIST)} ETFs, automatischer Download + lokaler Fallback)...")
    sector_holdings = {}
    for _etf in SECTOR_ETF_LIST:
        try:
            import os as _os
            _local_path = f"data/holdings_{_etf}.xlsx"
            _xlsx_path = None

            # Ausschliesslich lokale EMEA-UCITS-Dateien (data/holdings_{ETF}.xlsx).
            # US-SSGA-Download deaktiviert (19.07.2026): GHA kann ssga.com erreichen,
            # aber US-Format (CUSIP/SEDOL statt Security Name in Spalte 2) ist
            # inkompatibel mit parse_ssga_holdings_xlsx() — Parser ist auf EMEA-
            # UCITS-Format kalibriert (alle 10 ETFs, 149/150 Holdings korrekt gematchet).
            # Manuelle Aktualisierung: monatlich analog IWV-Holdings-Update.
            if _os.path.exists(_local_path):
                _xlsx_path = _local_path
                log.info(f"    {_etf}: lokale EMEA-Datei geladen ({_local_path})")

            if not _xlsx_path:
                log.warning(f"    {_etf}: weder automatischer Download noch lokale Datei verfuegbar — uebersprungen")
                continue

            _etf_holdings = build_sector_holdings(_etf, _xlsx_path, top_n=15)
            if _etf_holdings.get("ok"):
                sector_holdings[_etf] = _etf_holdings
                log.info(f"    {_etf}: {_etf_holdings['resolvedCount']}/{_etf_holdings['totalCount']} Ticker aufgelöst")
            else:
                log.warning(f"    {_etf}: Holdings-Aufbau fehlgeschlagen ({_etf_holdings.get('reason')})")
        except Exception as _etf_err:
            log.warning(f"    {_etf}: unerwarteter Fehler ({str(_etf_err)[:150]})")

    log.info(f"  FRED Makro-Parameter (HY-Spread, Net Liquidity)...")
    fred_macro = fetch_fred_macro()
    log.info(f"  MOVE Index (Treasury-Vol)...")
    move_index = fetch_move_index()

    # 5. Top-Signale ermitteln
    valid = [r for r in results if r.get("score") is not None]
    top40_long = sorted(
        [r for r in valid if r.get("score", 0) >= 50 and r.get("bullSignals", 0) >= 2],
        key=lambda x: x["score"], reverse=True
    )[:40]

    mean_reversion = sorted(
        [r for r in valid
         # Fix Gemini Review 3: overheat>=60 war falsch — MR braucht TIEFES overheat
         # Echte Kapitulation: RSI<35, weit unter EMA200, BB unten
         if r.get("rsi") is not None and r["rsi"] < 35
         and r.get("dist200") is not None and r["dist200"] < -8   # min 8% unter EMA200
         and r.get("bbPos") is not None and r["bbPos"] < 0.20
         and r.get("score", 0) >= 15],   # mind. leichtes Signal
        key=lambda x: x.get("rsi", 99)   # nach RSI sortieren (niedrigster zuerst)
    )[:20]

    # Markt-Regime aus VIX-Term-Structure ableiten (fuer Leaderboard-Filter)
    # regime_v2 (validiert 23.08.2026) -- ersetzt die reine v1-Ratio-Formel,
    # s. REGIME-BACKTEST-VALIDIERUNG.md Nachtrag. dix_gex ist an dieser
    # Stelle bereits im Scope (dix_gex = fetch_dix_gex() or {}).
    _vix_val = vix_term.get('vix') if vix_term else None
    _vix3m_val = vix_term.get('vix3m') if vix_term else None
    if not _vix_val and mse_history and mse_history.get('vix'):
        _vix_val = mse_history['vix'][-1]
    if not _vix3m_val and mse_history and mse_history.get('vixRatio') and _vix_val:
        _vix3m_val = mse_history['vixRatio'][-1] * _vix_val  # Rueckrechnung falls nur Ratio vorliegt

    market_regime_str, _regime_ratio = classify_regime_v2(
        _vix_val, _vix3m_val, dix_gex.get('gex')
    )
    log.info(f'  Markt-Regime (v2): {market_regime_str} | Ratio: {_regime_ratio} | GEX: {dix_gex.get("gex")}')

    # Regime-History-Flag (Backlog №29, v5.29.0): Übergangsvektor aus mse_history
    # Brücke bis MCM-HMM ab ~01.10.2026 (ML_KONZEPT.md §3b)
    regime_context = calc_regime_history_flag(mse_history, market_regime_str)

    # 5a. Options-Watchlist (Top-50, Gemini-Architektur) ────────────────────────
    log.info(f"\n🎯 Options-Watchlist berechnen (3 Strategien)...")

    # Preisfilter entfernt (war $10-$800 → schloss BRK.A, NVO etc. aus)
    # Optionsliquidität wird durch Ticker-Universum (US_ADR) sichergestellt

    options_candidates = []
    for r in valid:
        sym   = r.get("sym", "")
        price = r.get("price") or 0

        # Gemini Fix 1: Nur US-Ticker (kein .DE, .L, .PA etc. oder Krypto mit -)
        if "." in sym or "-" in sym:
            continue

        # Preis-Filter
        # Kein Preisfilter — wird durch US-ADR Universum sichergestellt
        # Sanity: Preise über $50k = Datenfehler (BRK.A-Klasse)
        if (r.get("price") or 0) > 50000: continue

        # HVP muss vorhanden sein
        if r.get("hvp") is None:
            continue

        # Berechne alle 3 Strategy-Scores (Gemini-Modelle)
        s_csp    = score_options_csp(r)
        s_cc     = score_options_covered_call(r)
        s_spread = score_options_credit_spread(r)
        s_collar = score_options_collar(r, market_regime=market_regime_str)

        # ── DIAGNOSE-LOG (erste 5 Ticker) ────────────────────────────────
        if len(options_candidates) < 3 or sym in ("DDOG","BAH","AAPL","MSFT","NVO"):
            log.info(f"  [OPT-DIAG] {sym}: price={price:.1f} "
                     f"ema200={r.get('ema200')} hvp={r.get('hvp')} "
                     f"rsi={r.get('rsi')} bbPos={r.get('bbPos')} "
                     f"regime={r.get('regime')} "
                     f"→ CSP={s_csp} CC={s_cc} Spr={s_spread}")
        # ── ENDE DIAGNOSE ─────────────────────────────────────────────────

        # Mindestens eine Strategie muss > 0 sein
        if max(s_csp, s_cc, s_spread) == 0:
            continue

        options_candidates.append({
            "sym":         sym,
            "price":       price,
            "hvp":         r.get("hvp"),
            "hv10":        r.get("hv10"),
            "rsi":         r.get("rsi"),
            "atr":         r.get("atr"),
            "dist200":     round(r.get("dist200") or 0, 1),
            "score":       r.get("score"),
            "grade":       r.get("grade"),
            "regime":      r.get("regime"),
            "scoreCsp":    s_csp,
            "scoreCc":     s_cc,
            "scoreSpread": s_spread,
            "scoreCollar": s_collar,
            # NEU (30.06.2026): Fibo-Setup/Score mit ausgeben — macht den in
            # score_options_csp()/score_options_covered_call() eingerechneten
            # Fibo-Boost im Output nachvollziehbar (vorher nur intern verwendet,
            # nicht sichtbar -> Boost-Wirkung liess sich nicht isoliert pruefen).
            "fSetup":      r.get("f_setup"),
            "fScore":      r.get("f_score"),
            # NEU (07.09.2026, Axel-Fund — Options-Desk-Live-Test zeigte gar
            # keinen IVP-Bezug, obwohl der Aggregator und Alpha-Desk-Pfad
            # bereits funktionierten): ACHTE unabhaengige Fundstelle desselben
            # Musters — diese options_candidates-Konstruktion (Quelle fuer den
            # options_watchlist-KV-Key, den runOptionsKiBriefing() im Options-
            # Desk-Tab liest) hatte NIE die neuen ivp*-Felder uebernommen.
            "ivpPercentile": r.get("ivpPercentile"),
            "ivpDays":       r.get("ivpDays"),
            "ivpCurIv":      r.get("ivpCurIv"),
            # ERGAENZT (Feld-Audit-Vollcheck, echter Fund): ema200 stand direkt
            # daneben im Diagnose-Log dieser Funktion ("ema200={r.get('ema200')}"),
            # wurde aber nie ins Dict selbst uebernommen — ohne den rohen Wert
            # kann der EIC-Master-Prompt (§23, Strike-Berechnung) keinen konkreten
            # $-Strike nennen, ohne dass das Modell aus dist200 (%) selbst
            # zurueckrechnen muesste.
            "ema200":        r.get("ema200"),
            # Bester Score fuer Sortierung
            "optsScore":   max(s_csp, s_cc, s_spread, s_collar),
        })

    # Sortierung: bester Strategie-Score zuerst, Top-50
    # Macro Risk Overlay anwenden (GEX/PCR-Skalierung) — Gemini-Blueprint
    options_candidates = apply_macro_risk_overlay(options_candidates, dix_gex, pcr)
    # IOS Market Score Overlay (Club-Integration)
    options_candidates = apply_ios_market_overlay(options_candidates, ios_market)

    options_watchlist = sorted(
        options_candidates,
        key=lambda x: x["optsScore"],
        reverse=True
    )[:50]

    log.info(f"   ✅ Options-WL: {len(options_watchlist)} US-Kandidaten "
             f"(aus {len(valid)} validen Tickern)")
    if options_watchlist:
        top3 = [f"{r['sym']}(CSP:{r['scoreCsp']}/CC:{r['scoreCc']}/Spr:{r['scoreSpread']})"
                for r in options_watchlist[:3]]
        log.info(f"   Top-3: {', '.join(top3)}")

    # 5b. Sektor Relative Stärke vs. SPY berechnen
    log.info(f"\n📐 Berechne Sektor Relative Stärke...")
    sector_rs = {}
    rs_sorted = []   # Fix A: initialisieren — wird nur befüllt wenn SPY-Daten vorhanden
    spy_data  = hist_data.get("SPY")
    if spy_data is not None and len(spy_data) >= 6:
        spy_closes = list(spy_data["Close"].dropna())
        spy_ret5  = (spy_closes[-1] / spy_closes[-6] - 1) * 100 if len(spy_closes) >= 6 else 0
        spy_ret20 = (spy_closes[-1] / spy_closes[-21] - 1) * 100 if len(spy_closes) >= 21 else 0
        spy_ret60 = (spy_closes[-1] / spy_closes[-61] - 1) * 100 if len(spy_closes) >= 61 else 0

        for etf in RS_SECTOR_ETFS:
            etf_data = hist_data.get(etf)
            if etf_data is None or len(etf_data) < 6:
                continue
            etf_closes = list(etf_data["Close"].dropna())
            try:
                ret5  = (etf_closes[-1] / etf_closes[-6] - 1) * 100  if len(etf_closes) >= 6  else None
                ret20 = (etf_closes[-1] / etf_closes[-21] - 1) * 100 if len(etf_closes) >= 21 else None
                ret60 = (etf_closes[-1] / etf_closes[-61] - 1) * 100 if len(etf_closes) >= 61 else None

                rs5  = round(ret5  - spy_ret5,  2) if ret5  is not None else None
                rs20 = round(ret20 - spy_ret20, 2) if ret20 is not None else None
                rs60 = round(ret60 - spy_ret60, 2) if ret60 is not None else None

                # Trend: steigend wenn RS5 > RS20
                trend = "steigend" if rs5 and rs20 and rs5 > rs20 else "fallend"

                sector_rs[etf] = {
                    "sym":   etf,
                    "price": round(etf_closes[-1], 2),
                    "rs5":   rs5,   # 5T RS vs SPY
                    "rs20":  rs20,  # 20T RS vs SPY
                    "rs60":  rs60,  # 60T RS vs SPY
                    "ret5":  round(ret5, 2)  if ret5  else None,
                    "ret20": round(ret20, 2) if ret20 else None,
                    "trend": trend,
                    # Rotation Signal: positiv RS + steigend = Geld fließt rein
                    "inflow": rs5 is not None and rs5 > 0 and trend == "steigend",
                }
            except Exception as e:
                log.warning(f"  RS Fehler {etf}: {e}")

        # Top Sektoren nach RS5 sortiert
        rs_sorted = sorted(
            [v for v in sector_rs.values() if v.get("rs5") is not None],
            key=lambda x: x["rs5"], reverse=True
        )
        log.info(f"  Top-3 Sektoren (RS5): {[r['sym'] for r in rs_sorted[:3]]}")

    # F&G Proxy wenn CNN nicht verfügbar (v4.2: hierher verschoben — am alten
    # Aufrufort in Schritt 4 war sector_rs noch nicht definiert → NameError
    # bei CNN-API-Ausfall. Jetzt fließt die Marktbreite korrekt in den Proxy ein.)
    if not fear_greed:
        fear_greed = calc_fg_proxy(vix_term, pcr, sector_rs)
        log.info(f"  Fear & Greed Proxy: {fear_greed.get('score')} ({fear_greed.get('rating')})")


    # Fix A: rs_sorted wird nur innerhalb von `if spy_data is not None` befüllt
    # → außerhalb des Blocks nur loggen wenn vorhanden (verhindert NameError/UnboundLocalError)
    if rs_sorted:
        log.info(f"  Schwächste (RS5):     {[r['sym'] for r in rs_sorted[-3:]]}")
    else:
        log.info("  Schwächste (RS5):     — (SPY-Daten fehlen, Sektor-RS übersprungen)")

    # 5c. Konjunktur-Ratio-Signale (17.08.2026, Axel-Anfrage) ─────────────────
    # Beide Ticker-Paare sind bereits im Universum, keine neuen API-Calls.
    log.info(f"\n📊 Konjunktur-Ratio-Signale (Staples/Discretionary, Growth/Value)...")
    staples_discretionary = calc_ratio_signal(hist_data, "XLP", "XLY", "Consumer Staples vs. Discretionary")
    growth_value          = calc_ratio_signal(hist_data, "IWF", "IWD", "Growth vs. Value")
    if staples_discretionary.get("ok"):
        log.info(f"  Staples/Discretionary: {staples_discretionary['ratio']} "
                 f"(5T {staples_discretionary['chg5d']}% / 20T {staples_discretionary['chg20d']}%) — {staples_discretionary['trend']}")
    else:
        log.warning(f"  Staples/Discretionary übersprungen: {staples_discretionary.get('reason')}")
    if growth_value.get("ok"):
        log.info(f"  Growth/Value: {growth_value['ratio']} "
                 f"(5T {growth_value['chg5d']}% / 20T {growth_value['chg20d']}%) — {growth_value['trend']}")
    else:
        log.warning(f"  Growth/Value übersprungen: {growth_value.get('reason')}")

    # 5d. Swing-Trading Kandidaten
    swing_candidates = sorted(
        [r for r in valid
         if r.get("score", 0) >= 45
         and r.get("bullSignals", 0) >= 1
         and r.get("rsi") is not None and r["rsi"] < 60
         and r.get("macdHist") is not None],
        key=lambda x: x.get("score", 0), reverse=True
    )[:20]

    # 5e. Datenfreshe validieren
    log.info(f"\n🗓️  Validiere Datenfreshe...")
    last_trading_day = validate_data_freshness(results)
    log.info(f"  Referenz-Handelstag: {last_trading_day}")

    # D26-Diagnose (v5.48.0, REIN BEOBACHTEND): kein Gate, keine Korrektur, kein Abbruch.
    # Ein Fehler in der Diagnose darf den Produktionslauf nie beeintraechtigen.
    try:
        data_integrity = calc_data_integrity(results, last_trading_day)
        _di_lr = data_integrity["lastRowIncomplete"]
        _di_ah = data_integrity["labelAheadOfTickerData"]["us"]
        log.info(f"  [D26-DIAG] Unvollstaendige Letztzeile — US: {_di_lr['us']['n']}/{_di_lr['us']['of']} "
                 f"({_di_lr['us']['sharePct']} %) · SPY: {_di_lr['spy']} · "
                 f"Nicht-US: {_di_lr['nonUs']['n']}/{_di_lr['nonUs']['of']} · "
                 f"Label vor Ticker-Daten (US): {_di_ah['n']}/{_di_ah['of']} ({_di_ah['sharePct']} %)")
        if data_integrity["flags"]:
            log.warning(f"  ⚠ [D26-DIAG] Beobachtung: {data_integrity['flags']} — rein diagnostisch, "
                        f"keine Daten wurden veraendert (s. v5.48.0).")
    except Exception as _di_err:
        log.warning(f"  [D26-DIAG] Diagnose uebersprungen (nicht kritisch): {_di_err}")
        data_integrity = {"schema": "data_integrity/1", "flags": [], "error": str(_di_err)[:120]}

    # ── Breadth-Oszillator (McClellan, SUITE.md Backlog #12, 27.07.2026) ──────
    log.info(f"\n📊 Breadth-Oszillator (McClellan)...")
    # MCM-Regime (bereits berechnet) für Breadth-Archiv verwenden — NICHT Ticker-Markov
    # Fix 28.07.2026: _dominant_regime war Ticker-Markov ("bull"/"side"/"bear"),
    # market_regime_str ist das korrekte globale MCM-Regime ("BULL_QUIET" etc.)
    breadth_osc = calc_breadth_oscillator(results, last_trading_day, regime=market_regime_str)

    # ── Score-Paar-Divergenz-Signal (SUITE.md Backlog #11, 28.07.2026) ────────
    # Methodisch unabhängige Sub-Scores werden auf Widersprüche geprüft.
    # Ergebnis: master.market.scoreDivergences[] — für MCM-Panel + Morning Briefing.
    score_divergences = calc_score_divergences(
        market_regime_str, ios_market, breadth_osc
    )
    log.info(f"  [DIVERGENCE] {len(score_divergences)} Divergenz(en) erkannt: "
             f"{[d['type'] for d in score_divergences] or 'keine'}")

    # 6. Master-JSON zusammenbauen
    elapsed = round(time.time() - start_time, 1)
    master  = {
        "schema": {
            "version":       "3.0",
            "description":   "UnderlyingIQ Master Market Data — Multi-Strategy Leaderboard Engine",
            "generated_by":  "ko-aggregator / market_aggregator.py",
            "documentation": {
                "meta":       "Run-Metadaten: Zeitstempel, Ticker-Anzahl, Fehler, Laufzeit",
                "market":     "Makro-Indikatoren: dixGex (Dark Pool), pcr (Put/Call), vixTerm (VIX-Termstruktur), mseHistory (30T VVIX/SKEW/VIX)",
                "leaderboards": {
                    "long_minervini":   "Minervini SEPA Score 0-100: Stage2-Uptrend, 52W-Hoch-Naehe, Volumen-Akkumulation",
                    "long_swing":       "Swing-Pullback Score 0-100: EMA50-Bounce, RSI 30-50, Bollinger-Kompression",
                    "long_mr":          "Mean Reversion Long Score 0-100: Extreme Kapitulation >2 ATR unter EMA200, RSI<30",
                    "long_dividend":    "Dividend Income Score 0-100: divYield 2-6%, payoutRatio <75%, FCF-gedeckt, Qualitaetsfilter (ROE, D/E)",
                    "long_value":       "Value Score 0-100: peForward <20, pb <3, fcfYield >3%, ROE >10%, Analyst-Upside als Catalyst",
                    "short_breakdown":  "Short Breakdown Score 0-100: Downtrend unter EMA200, OBV faellt, Markov baerig, RSI 28-60",
                    "short_fading":     "Short Fading Score 0-100: FOMO-Top >2.5 ATR ueber EMA200, RSI>68, Kauf-Erschoepfung",
                },
                "masterShortlist": "Top 15-20 regime-adaptive Kandidaten. KI-Felder (trigger/stopLoss/target/crv/holdingDays/positionPct/leverageRec) nur bei ANTHROPIC_API_KEY vorhanden",
                "strategyMeta":    "Regime-Klassifikation und KI-Enrichment Status",
                "tickers":         "Alle 716 Ticker mit vollstaendigen Indikatoren",
                "ticker_fields": {
                    "sym":          "Yahoo Finance Symbol",
                    "price":        "Letzter Schlusskurs (USD/EUR)",
                    "ema50":        "EMA 50 Tage",
                    "ema200":       "EMA 200 Tage",
                    "atr":          "Average True Range 14T",
                    "rsi":          "RSI 14T",
                    "macdHist":     "MACD Histogramm (12/26/9)",
                    "obvTrend":     "OBV-Trend 5T (positiv=bullisch)",
                    "bbPos":        "Bollinger Band Position 0-1 (0=unten, 1=oben)",
                    "overheat":     "Ueberhitzungs-Score 0-100",
                    "regime":       "Markov Regime: bull/side/bear",
                    "pBull2Bear":   "Markov Transition-Wahrscheinlichkeit Bull->Bear (0-1)",
                    "score":        "Composite Long-Score 0-100 (Basis-Metrik)",
                    "grade":        "A+/A/B/C/D/F",
                    "high52":       "52-Wochen Hoch",
                    "low52":        "52-Wochen Tief",
                    "pctFromHigh52":"Abstand vom 52W-Hoch in %",
                    "dist50":       "Abstand EMA50 in %",
                    "dist200":      "Abstand EMA200 in %",
                    "volRatio":     "Volumen-Verhaeltnis vs. 20T-Durchschnitt",
                    "sMinervini":   "Strategie-Score Minervini 0-100",
                    "sSwing":       "Strategie-Score Swing 0-100",
                    "sMrLong":      "Strategie-Score Mean Reversion Long 0-100",
                    "sBreakdown":   "Strategie-Score Short Breakdown 0-100",
                    "sFading":      "Strategie-Score Short Fading 0-100",
                    "shortDir":     "Short-Richtung: BREAKDOWN oder FADING",
                },
                "regime_values": {
                    "BULL_QUIET":           "Contango + VIX<25: Trendfolge freigegeben",
                    "BULL_FRAGILE":         "Contango + VIX>25: Trendfolge mit engeren Stops",
                    "POST_PANIC_REVERSION": "Uebergang von Backwardation zu Contango: MR + CSP optimal",
                    "STRESS_UNSTABLE":      "Backwardation (VIX>VIX3M): Short + MR Long prioritaet",
                    "NEUTRAL":              "Kein klares Signal",
                },
            },
        },
        "meta": {
            "version":      AGGREGATOR_VERSION,
            "generated":    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_s":    elapsed,
            "total":        len(results),
            "errors":       len(errors),
            "tickers_ok":   len(results),
            "last_trading_day": str(get_last_trading_day()),
            "last_trading_day_source": _LAST_TRADING_DAY_SOURCE,   # v5.50.0 (#107): nach obigem Aufruf
            "data_integrity":   data_integrity,   # v5.48.0: D26-Diagnose, rein beobachtend
        },
        "market": {
            "dixGex":     dix_gex,
            "pcr":        pcr,
            "vixTerm":    vix_term,
            "mseHistory":    mse_history,
            "regimeContext": regime_context,  # Backlog №29: Übergangsvektor RECOVERING/DETERIORATING/STABLE
            "iosMarket":  ios_market,
            "fearGreed":  fear_greed,
            "snapshot":   market_snapshot,   # Single Source of Truth: alle Live-Preise
            "zscores":    macro_zscores,     # Z-Scores + Perzentile (252T) für Deep-Reasoning
            "fredMacro":  fred_macro,        # HY-Spread + Net Liquidity + Konjunktur-Indikatoren (FRED, 17.08.2026 erweitert)
            "moveIndex":  move_index,        # Treasury-Volatilität (Renten-VIX)
            "stapleDiscretionary": staples_discretionary,  # Konjunktur-Indikator (17.08.2026, Axel-Anfrage)
            "growthValue":         growth_value,           # Konjunktur-Indikator (17.08.2026, Axel-Anfrage)
            "sectorHoldings": sector_holdings, # ETF-Holdings-Klickthrough (Proof-of-Concept, nur XLK, 11.07.2026)
            "breadthOsc":        breadth_osc,        # McClellan Breadth-Oszillator (27.07.2026, Backlog #12)
            "scoreDivergences":  score_divergences,  # Score-Paar-Divergenzen (28.07.2026, Backlog #11)
            "distributionDays":  distribution_days,  # O'Neil/IBD Distribution Days (IOS, August 2026)
        },
        "top40":          [{"sym": r["sym"], "score": r["score"], "grade": r["grade"],
                            "price": r["price"], "bullSignals": r["bullSignals"],
                            "regime": r["regime"], "overheat": r["overheat"]}
                           for r in top40_long],
        "meanReversion":  [{"sym": r["sym"], "overheat": r["overheat"], "rsi": r["rsi"],
                            "bbPos": r["bbPos"], "price": r["price"]}
                           for r in mean_reversion],
        "sectorWatchlists": {
            name: [next((r for r in results if r["sym"] == t), {"sym": t, "error": "no_data"})
                   for t in tickers]
            for name, tickers in SECTOR_WATCHLISTS.items()
        },
        "markets": {
            # Phase C (24.09.2026): dax40/mdax/tecdax/eurostoxx/intl_eu/ftse100/
            # stoxx_eu entfernt (kein Leser, s. Changelog v5.44.0)
            "sp500":    [r for r in results if r["sym"] in SP500_TICKERS],
            "nasdaq100":[r for r in results if r["sym"] in NASDAQ100_EXTRA],
            "intl":     [r for r in results if r["sym"] in INTL_TIER1],
            "bear_us":  [r for r in results if r["sym"] in BEAR_US_TICKERS],
            "bear_eu":  [r for r in results if r["sym"] in BEAR_DE_EU_TICKERS],
            "etfs_exus":[r for r in results if r["sym"] in SECTOR_ETFS_EXUS],
            "etfs":     [r for r in results if r["sym"] in SECTOR_ETFS],
            "crypto":   [r for r in results if r["sym"] in CRYPTO_TICKERS],
        },
        "sectorRS":       sector_rs,   # Sektor Relative Stärke vs. SPY
        "swingCandidates": [{"sym": r["sym"], "score": r["score"], "price": r["price"],
                             "rsi": r["rsi"], "macdHist": r.get("macdHist"), "regime": r["regime"]}
                            for r in swing_candidates],
        "tickers":        results,  # Alle Ergebnisse
    }

    # ── STRATEGIE LEADERBOARDS & MASTER SHORTLIST ───────────────────────────
    import os as _os
    _ant_key = _os.environ.get("ANTHROPIC_API_KEY") or _os.environ.get("ANT_KEY")
    strategy_data = build_leaderboards(results, market_regime=market_regime_str)

    # ── MULTI-LEG-PREFILTER (Stufe 1 des zweistufigen Siebs, 24.08.2026) ────
    # Marktweite Season (1a) + Pro-Ticker-Vorfilter (1b) für die 5 Multi-Leg-
    # Strategien aus multileg-strategien-konzept.md. Ersetzt NICHT die
    # bestehenden CSP/CC/Collar-Leaderboards — eigener Block, weil diese
    # Strategien noch keine eigenen Scorer haben (Stufe 2 / Chain-Daten
    # noch offen, s. Kommentar am Anfang von calc_multileg_season()).
    _multileg_season = calc_multileg_season(vix_term or {}, macro_zscores or {})
    _multileg_shortlist = build_multileg_shortlist(results, _multileg_season)
    log.info(f"  [MULTILEG] Season: " +
             ", ".join(f"{k}={'aktiv' if v['active'] else 'inaktiv'}" for k, v in _multileg_season.items()))
    log.info(f"  [MULTILEG] Shortlist-Größen: " +
             ", ".join(f"{k}={len(v)}" for k, v in _multileg_shortlist.items()))

    # ── DIAGNOSE-LOG (temporär) ──────────────────────────────────────────────
    _ms_raw = strategy_data.get("masterShortlist", [])
    if _ms_raw:
        _s0 = _ms_raw[0]
        log.info(f"  [DIAG] masterShortlist[0] Felder: {len(_s0.keys())} — {list(_s0.keys())[:8]}")
        log.info(f"  [DIAG] ema50={_s0.get('ema50')} hvp={_s0.get('hvp')} sMinervini={_s0.get('sMinervini')}")
    _sample_hvp = [(r.get('sym'), r.get('hvp'), r.get('bars')) for r in results[:5]]
    log.info(f"  [DIAG] results[0:5] hvp+bars: {_sample_hvp}")
    _sample_ema = [(r.get('sym'), r.get('ema50')) for r in results[:3]]
    log.info(f"  [DIAG] results[0:3] ema50: {_sample_ema}")
    # ── ENDE DIAGNOSE ────────────────────────────────────────────────────────
    leaderboards_obj  = strategy_data["leaderboards"]
    leaderboard_meta  = strategy_data.get("leaderboardMeta", {})   # v5.45.0
    master_shortlist  = strategy_data["masterShortlist"]
    log.info(f"\n🤖 KI-Enrichment Master Shortlist ({len(master_shortlist)} Kandidaten)...")
    if _ant_key:
        import asyncio
        # Fix Gemini Review 1: echtes vixTerm + dual-regime an KI übergeben
        # Fix B: vix_term kann None sein wenn fetch_vix_term() fehlschlägt
        _vt = vix_term or {}
        enrich_context = {
            **strategy_data,
            "vixTerm":      vix_term,                   # echte VIX-Termstruktur
            "vixRegime":    _vt.get("signal", "?"),     # CONTANGO/BACKWARDATION/NORMAL
            "vixActual":    _vt.get("vix", "?"),
            "vix3mActual":  _vt.get("vix3m", "?"),
            "ratioActual":  _vt.get("ratio", "?"),
        }
        master_shortlist = asyncio.run(
            enrich_shortlist_with_ai(master_shortlist, enrich_context, api_key=_ant_key)
        )
        # NEU (15.07.2026, Phase 0.5 Arbeitspaket F Punkt 2): Options-Watchlist
        # analog zur Master-Shortlist mit KI-Setup-Parametern anreichern.
        log.info(f"\n🤖 KI-Enrichment Options-Watchlist ({len(options_watchlist)} Kandidaten)...")
        options_watchlist = asyncio.run(
            enrich_options_watchlist_with_ai(options_watchlist, enrich_context, api_key=_ant_key)
        )
    else:
        log.warning("  ANTHROPIC_API_KEY fehlt — KI-Enrichment uebersprungen")

    # ── FUNDAMENTAL ENRICHMENT (Option A, 01.07.2026) ────────────────────────
    # Bewertungskennzahlen für Top-Kandidaten via yfinance .info.
    # Nur für masterShortlist + optionsWatchlist (max ~50 Titel, ~1s/Ticker).
    # Felder: peTrailing, peForward, peg, pb, roe, revenueGrowth, earningsGrowth,
    #         analystTarget, analystUpside (Fair-Value-Proxy), fcfYield, evEbitda.
    # ETFs und Krypto werden übersprungen (keine sinnvollen KGV-Werte).
    _ETF_CRYPTOSUFFIXES = ("-USD", "SPY", "QQQ", "GLD", "SLV", "USO", "UNG",
                           "XL", "XBI", "IBB", "IAU", "VIX", "TLT", "HYG",
                           "SH", "SQQQ", "EWH", "EWG", "EWJ")
    _fund_candidates = list({c["sym"] for c in master_shortlist + options_watchlist
                             if not any(c["sym"].startswith(pfx) or c["sym"].endswith(pfx)
                                        for pfx in _ETF_CRYPTOSUFFIXES)})[:50]
    if _fund_candidates:
        log.info(f"\n📊 Fundamental-Enrichment: {len(_fund_candidates)} Kandidaten...")
        _fund_cache = {}
        for _fsym in _fund_candidates:
            _fprice = next((r.get("price") for r in results if r.get("sym") == _fsym), None)
            _fdata  = enrich_with_fundamentals(_fsym, _fprice)
            if _fdata:
                _fund_cache[_fsym] = _fdata
                log.info(f"  {_fsym}: Upside={_fdata.get('analystUpside')}% "
                         f"FCF-Yield={_fdata.get('fcfYield')}% "
                         f"D/E={_fdata.get('debtToEquity')}")
        # Felder in masterShortlist einhängen
        for c in master_shortlist:
            if c.get("sym") in _fund_cache:
                c.update(_fund_cache[c["sym"]])
        # Felder in optionsWatchlist einhängen
        for c in options_watchlist:
            if c.get("sym") in _fund_cache:
                c.update(_fund_cache[c["sym"]])
        # Felder auch in results[] für tickers-Output
        _fund_by_sym = {c["sym"]: _fund_cache[c["sym"]] for c in master_shortlist if c.get("sym") in _fund_cache}
        for r in results:
            if r.get("sym") in _fund_by_sym:
                r.update(_fund_by_sym[r["sym"]])
        log.info(f"  ✅ Fundamental-Enrichment: {len(_fund_cache)}/{len(_fund_candidates)} erfolgreich")

        # ── FAIR-VALUE-ENGINE V2 (18.09.2026, Mechanik, s. Modul-Kommentar bei
        # compute_fair_value_v2()) — bewusst NUR hier, NICHT in results[]/
        # scored[]/Leaderboards geschrieben. Eigener Top-Level-Key
        # "fairValueV2" in master (s. Zuweisung unten, master ist zu diesem
        # Zeitpunkt bereits als Dict angelegt) — kein Fehlschlag hier darf
        # den Hauptlauf gefaehrden (§4-Grundsatz wie beim Rest des
        # Enrichment-Blocks), daher eigener try/except.
        try:
            _fair_value_v2 = compute_fair_value_v2_for_universe(_fund_cache, results)
            master["fairValueV2"] = _fair_value_v2
            log.info(f"  ✅ Fair-Value-Engine V2 (PROVISIONAL, unkalibriert): "
                     f"{len(_fair_value_v2)}/{len(_fund_cache)} Ticker berechnet")
        except Exception as _fv2_err:
            log.warning(f"  ⚠ Fair-Value-Engine V2 fehlgeschlagen: {_fv2_err}")
            master["fairValueV2"] = {}
    else:
        log.info("  Fundamental-Enrichment: keine Kandidaten (alle ETF/Krypto)")
        master["fairValueV2"] = {}

    # ── sUaq nach Enrichment neu berechnen (Bugfix 15.09.2026, Live-Daten-Fund) ─
    # ROOT CAUSE: score_underlying_assignment_quality() wird in build_leaderboards()
    # aufgerufen, BEVOR das Fundamental-Enrichment oben läuft — zu diesem Zeitpunkt
    # sind peForward/pb/fcfYield/ownerEarningsYield für JEDEN Ticker noch None, der
    # Gate der Funktion (mindestens ein Bewertungsanker nötig) schlägt deshalb
    # strukturell IMMER zu (sUaq=0 für alle Kandidaten, unabhängig von echten
    # später vorhandenen Fundamentaldaten — verifiziert an echten Live-Daten:
    # 253/253 Leaderboard-Einträge exakt 0; OXY hätte mit seinen echten Werten
    # (peForward=15.3, pb=1.85, fcfYield=6.13, roe=10.6, debtToEquity=34.5,
    # hvp=20) rechnerisch ~37 ergeben). Zusätzlich wurde s_uaq nie auf r/
    # results[] selbst geschrieben, nur in die separate scored[]-Kopie innerhalb
    # build_leaderboards() — dadurch blieb sUaq bei long_dividend/long_value
    # (die per _rebuild_fundamental_lb() unten aus results[] neu gebaut werden)
    # sogar None statt 0.
    #
    # Fix, analog zum bereits bestehenden #13b-Muster ("Scorer nach Enrichment
    # neu aufrufen"): sUaq für ALLE Ergebnisse hier neu berechnen (reine
    # Berechnung, kein zusätzlicher API-Call/Kosten) und auf r selbst
    # schreiben — _rebuild_fundamental_lb() liest ohnehin frisch aus results[],
    # profitiert also ab sofort automatisch, kein Zusatzcode dort nötig. Die
    # bereits VOR dem Enrichment (in build_leaderboards()) gebauten 13
    # top20()-Leaderboards in leaderboards_obj sind dagegen Snapshots und
    # müssen separat nachsynchronisiert werden (zweiter Block direkt danach).
    for _r in results:
        _r["sUaq"] = score_underlying_assignment_quality(_r, market_regime_str)

    _sUaq_by_sym = {_r["sym"]: _r.get("sUaq") for _r in results}
    for _lb_key, _lb_entries in leaderboards_obj.items():
        if not isinstance(_lb_entries, list):
            continue
        for _entry in _lb_entries:
            if "sUaq" in _entry and _entry.get("sym") in _sUaq_by_sym:
                _entry["sUaq"] = _sUaq_by_sym[_entry["sym"]]
    log.info(f"  [sUaq-Fix 15.09.2026] sUaq für {len(results)} Ticker neu berechnet "
             f"und in {len(leaderboards_obj)} Leaderboards nachsynchronisiert.")

    # ── Dividend + Value Leaderboards nach Enrichment neu berechnen (#13b) ───
    # build_leaderboards() lief vor Enrichment — Fundamental-Felder waren noch None.
    # Jetzt sind divYield/peForward/etc. in results[] → Scorer neu aufrufen.
    _DIV_VAL_FIELDS = ["divYield", "payoutRatio", "peForward", "pb", "roe",
                       "fcfYield", "analystUpside", "debtToEquity"]
    _enriched_syms  = set(_fund_cache.keys()) if _fund_candidates else set()

    def _rebuild_fundamental_lb(score_fn, key, min_score, extra_fields):
        """Mini-Leaderboard aus results[] nach Enrichment."""
        # ERWEITERT (06.09.2026, Axel-Fund nach erstem dividend-Live-Test):
        # dieses Leaderboard hatte bislang nur sym/score/price/grade/rsi +
        # die Fundamental-Felder — KEINE der generischen technischen
        # Kern-Felder (ATR/MACD/OBV/HVP/EMA/etc.), die top20() ueber _core
        # an alle anderen 11 Leaderboards liefert. Der Live-Test zeigte
        # entsprechend nur Fundamentaldaten, obwohl dividend/values eigene
        # focus[]-Kriterien in ko-prompts.js explizit technische Checks
        # verlangen ("EMA200-Position, RSI nicht überhitzt (≤70)"). Jetzt
        # dieselbe _core-Feldliste wie top20() verwendet, damit beide
        # Leaderboard-Typen gleich datenreich sind.
        # NACHGETRAGEN (07.09.2026): ivpPercentile/ivpDays/ivpCurIv/ivpHv20/50/100 —
        # echte IV-Perzentil-Daten, wichtig gerade fuer dividend/value als optionale
        # CSP-Unterlegung (STRATEGIES.dividend.focus in ko-prompts.js).
        # ERGAENZT (uiq_field_audit.py-Fund): VCP-Detailfelder und alle zehn
        # Strategie-Scores fehlten hier komplett, obwohl top20()/_rebuild_
        # fundamental_lb() dieselbe _core-Liste teilen (bewusste Kopie, kein
        # gemeinsamer Konstante — Option B/strukturelle Vereinheitlichung ist
        # zurueckgestellt). Betraf insbesondere das vcp_setups-Leaderboard,
        # das VCP-Detailfelder ohne diese Ergaenzung nie erhalten haette.
        # Axel-Entscheidung: nicht beabsichtigt, ergaenzen.
        _core = ["sym", "score", "price", "grade", "rsi", "atr",
                 "macdHist", "obvTrend", "volRatio", "hvp",
                 "ema50", "ema200", "pctFromHigh52", "dist200",
                 "bbPos", "sma150", "rsRating", "avgVol20",
                 "high52", "low52", "overheat",
                 "homeMarket", "tightnessPct",
                 "ivpPercentile", "ivpDays", "ivpCurIv", "ivpHv20", "ivpHv50", "ivpHv100",
                 "vcpDetected", "vcpContractions", "vcpLastPct", "vcpAvgPrevPct",
                 "vcpVolContraction", "vcpBreakoutVol",
                 "sMinervini", "sSwing", "sMrLong", "sBreakout", "sBreakdown",
                 "sFading", "sVcp", "sKoLong", "sDividend", "sValue",
                 # NEU (14.09.2026, UIQ Spec v1.2 §3): dieselbe Ergaenzung wie
                 # bei top20()s _core-Liste oben (bewusste Kopie, s. Kommentar).
                 "sectors", "sectorTagVersion",
                 # NEU (14.09.2026, UIQ Spec v1.2 §2.1): dieselbe Ergaenzung
                 # wie bei top20()s _core-Liste oben.
                 "sUaq"]
        _entries = []
        for _r in results:
            if _r.get("error") or not _r.get("price"):
                continue
            _s = score_fn(_r)
            if _s < min_score:
                continue
            _entry = {f: _r.get(f) for f in _core}
            _entry[key] = _s
            for _f in (extra_fields or []):
                _entry[_f] = _r.get(_f)
            _entries.append(_entry)
        return sorted(_entries, key=lambda x: x[key], reverse=True)[:20]

    leaderboards_obj["long_dividend"] = _rebuild_fundamental_lb(
        score_long_dividend, "sDividend", 35,
        ["divYield", "payoutRatio", "fcfYield", "roe", "debtToEquity", "ownerEarningsYield"]  # ownerEarningsYield ERGAENZT 09.09.2026
    )
    leaderboards_obj["long_value"] = _rebuild_fundamental_lb(
        score_long_value, "sValue", 35,
        ["peForward", "pb", "fcfYield", "roe", "analystUpside", "ownerEarningsYield"]  # ownerEarningsYield ERGAENZT 09.09.2026
    )
    log.info(f"  [#13b] long_dividend: {len(leaderboards_obj['long_dividend'])} | "
             f"long_value: {len(leaderboards_obj['long_value'])} Kandidaten "
             f"(aus {len(_enriched_syms)} angereicherten Titeln)")

    # Leaderboards + Shortlist in master dict einfuegen
    master["leaderboards"]     = leaderboards_obj
    master["leaderboardMeta"]  = leaderboard_meta    # v5.45.0 (Spitzengruppe, additiv)
    master["masterShortlist"]  = master_shortlist
    master["optionsWatchlist"] = options_watchlist   # Top-50 Options-Kandidaten (täglich)
    master["multilegPrefilter"] = {                  # Stufe 1 (Sieb), 24.08.2026
        "season":    _multileg_season,
        "shortlist": _multileg_shortlist,
    }
    master["strategyMeta"]     = {
        "regimeUsed":  strategy_data["regimeUsed"],
        "timestamp":   strategy_data["timestamp"],
        "enriched":    bool(_ant_key),
    }
    # BUGFIX (14.07.2026): regimeUsed lag bisher NUR in strategyMeta, generate_daily_snapshot()
    # sucht aber in meta["regimeUsed"] (existierte dort nie -> immer "-" -> immer "n/v" im Briefing).
    master["meta"]["regimeUsed"] = strategy_data["regimeUsed"]

    # W3-Transparenz (SWOT W3, 07.08.2026): Beide Klassifikatoren explizit dokumentieren.
    # Server-Regime (VIX3M/VIX-Ratio, täglich per GHA) ist der Track-Record-Wert.
    # Client-Regime (VVIX/SKEW/GEX live) kann davon abweichen — das ist by design,
    # nicht ein Bug. Nutzer sieht Client-Regime; Track-Record loggt Server-Regime.
    # regimeMeta macht die Herkunft transparent für Validierung + Debugging.
    master["meta"]["regimeMeta"] = {
        "serverRegime":  market_regime_str,         # VIX3M/VIX-Ratio-basiert (dieser Lauf)
        "serverRatio":   _regime_ratio,              # ratio_3m_spot zum Klassifikationszeitpunkt
        "clientRegime":  "client_mse_live",          # Placeholder: Client klassifiziert live via VVIX/SKEW
        "divergenceNote": (
            "Server: VIX3M/VIX-Ratio-Schwellen (0.98/1.05). "
            "Client: VVIX-Z-Score + SKEW-Percentile + GEX/DIX (live Yahoo). "
            "Divergenz ist by design — beide Klassifikatoren messen verschiedene Dimensionen. "
            "Track-Record verwendet immer serverRegime."
        ),
        "method": "rule_based_v1",  # ab HMM: hmm_v1
    }

    # ── DECISION CONFIDENCE ENGINE (DCE v1.0, August 2026) ───────────────────
    # Meta-Instanz über allen Signalquellen: fusioniert MCM-Makro, Ticker-Konsens,
    # CUSUM und EVT-VaR zu einem kalibrierten Vertrauensmaß (0-100) + Ampel.
    # Fehlerisoliert: kein Absturz des Hauptlaufs möglich.
    log.info(f"\n🎯 Decision Confidence Engine (DCE v1.0)...")
    try:
        from dce_layer import run_dce

        # SPY-Returns für EVT-VaR (letzte 60 Handelstage, Dezimalwerte)
        _spy_returns_60d = []
        _spy_df = hist_data.get("SPY")
        if _spy_df is not None:
            _spy_closes = list(_spy_df["Close"].dropna())
            if len(_spy_closes) > 1:
                _spy_returns_60d = [
                    (_spy_closes[i] / _spy_closes[i-1] - 1)
                    for i in range(1, len(_spy_closes))
                ][-60:]

        # CUSUM-Buffer aus vorherigem Run (Persistenz via master["meta"])
        _cusum_buffer = []
        try:
            _cusum_raw = master.get("meta", {}).get("dce_cusum_buffer", [])
            if isinstance(_cusum_raw, list):
                _cusum_buffer = [float(v) for v in _cusum_raw]
        except Exception:
            pass

        dce_result = run_dce(
            market_data={
                "regime":          market_regime_str,
                "regimeUsed":      market_regime_str,
                "vix_term":        vix_term or {},
                "spy_returns_60d": _spy_returns_60d,
                "snapshot":        market_snapshot or {},
            },
            ticker_results=results,
            cusum_buffer=_cusum_buffer,
        )

        master["dce"] = dce_result
        master["meta"]["dce_cusum_buffer"] = dce_result.get("cusum_buffer", [])

        log.info(f"   ✅ DCE: Confidence={dce_result['confidence']}/100 | "
                 f"Mode={dce_result['mode']} | "
                 f"Richtung={dce_result['direction']}")
        for w in dce_result.get("warnings", []):
            log.warning(f"   {w}")

    except Exception as _dce_err:
        log.warning(f"   DCE übersprungen (nicht kritisch): {_dce_err}")
        master["dce"] = {
            "confidence": 50, "mode": "YELLOW",
            "position_size": 0.5, "direction": "HOLD",
            "regime": market_regime_str,
            "fallback": True,  # v5.46.0: intern gekennzeichnet, nie oeffentlich als Signal
            "warnings": [f"DCE-Fehler: {str(_dce_err)}"],
        }



    # ── TRACK-RECORD-LAYER Phase A (v4.4, Spez: docs/TRACK_RECORD_SPEC.md) ──
    # Snapshot der heutigen Empfehlungen nach tr:snap:<Handelstag> + tr:index.
    # Fehlerisoliert: Ein Fehler hier darf den Hauptlauf NIEMALS brechen (§4).
    # Schreibstatus landet in master["trackRecord"] — Verifikation im Output.
    try:
        import tr_layer
        master["trackRecord"] = tr_layer.run_snapshot(
            shortlist=master_shortlist,
            leaderboards=leaderboards_obj,
            tickers=results,
            regime=market_regime_str,
            tday=master["meta"].get("last_trading_day"),
            agg_version=AGGREGATOR_VERSION,
            regime_context=regime_context,           # v5.30.0: Validierung Ebene 1 (Backlog №29)
            regime_meta=master["meta"].get("regimeMeta"),  # v5.31.0: W3-Transparenz
        )
        # Phase B (v4.5): fällige Horizonte bewerten + tr:stats aggregieren.
        # Nutzt das bereits geladene hist_data — keine zusätzlichen Downloads.
        try:
            master["trackRecord"]["evaluation"] = tr_layer.run_evaluation(hist_data=hist_data)
        except Exception as _tre2:
            log.warning(f"  [TR] Evaluator übersprungen (nicht kritisch): {_tre2}")
            master["trackRecord"]["evaluation"] = {"evaluated": 0, "reason": f"exception: {_tre2}"}
    except Exception as _tre:
        log.warning(f"  [TR] Track-Record-Layer übersprungen (nicht kritisch): {_tre}")
        master["trackRecord"] = {"written": False, "reason": f"exception: {_tre}"}

    # ── FIN-ARCHIV (v4.6, Value-Modul Phase 0 — Konzept: docs/VALUE_MOD_KONZEPT.md) ──
    # Point-in-Time-Fundamentaldaten: Mo–Fr Tages-Shard (Russell3000∪SmartPicks∪UIQ)
    # → KV; Sa Wochen-Merge → data/fundamentals/<YYYY-WW>.json.gz (Workflow-Commit).
    # Fehlerisoliert wie tr_layer — bricht den Hauptlauf niemals.
    try:
        import fin_layer
        master["finArchive"] = fin_layer.run(uiq_universe=tickers)
    except Exception as _fe:
        log.warning(f"  [FIN] FIN-Archiv übersprungen (nicht kritisch): {_fe}")
        master["finArchive"] = {"ok": False, "reason": f"exception: {_fe}"}

    # ── IV-ARCHIV (v5.1, Options-Modul Phase 0 — SUITE.md #15) ─────────────────
    # ATM-IV täglich archivieren → IV-Rank/Percentile sobald ≥30 Tage vorhanden.
    # Fehlerisoliert wie fin_layer — bricht den Hauptlauf niemals.
    try:
        import iv_layer
        iv_status = iv_layer.run(results=results)
        master["ivArchive"] = iv_status
        log.info(f"  [IV] ivArchive: {iv_status.get('fetched')} Ticker fetched, "
                 f"{iv_status.get('ranked')} gerankt, "
                 f"{iv_status.get('archiveDays')} Archiv-Tage")
    except Exception as _ive:
        log.warning(f"  [IV] IV-Archiv übersprungen (nicht kritisch): {_ive}")
        master["ivArchive"] = {"ok": False, "reason": f"exception: {_ive}"}

    # ── VAL-MOD VALUE-SCANNER (v5.2, Carlin/Graham 3-Stufen-Sieve — SUITE.md VAL-MOD) ───
    # Liest FIN-Archiv + Aggregator-results → Value-Shortlist Top-50 + Wheel-Kandidaten.
    # Muss VOR lokalem Backup + KV-Push stehen (sonst fehlt valueScanner im Artifact).
    # ── REG_VP LAYER (Sprint B, 12.07.2026) ─────────────────────────────────────
    try:
        import reg_vp_layer
        rvp_status = reg_vp_layer.run(results=results)
        log.info(f"  [REG_VP] {rvp_status.get('enriched')} Ticker enrichiert")
    except Exception as _rvpe:
        log.warning(f"  [REG_VP] übersprungen: {_rvpe}")
        # Felder auf None setzen damit KV-Schema konsistent bleibt
        for _r in results:
            for _k in ["zScore","pocLevel","distToPocPct","regTrend",
                       "regBaseline","chanHigh3sd","chanLow3sd"]:
                _r.setdefault(_k, None)

    # ── CLUSTER_VP LAYER (Sprint B, 12.07.2026) ──────────────────────────────
    try:
        import cluster_layer
        cl_status = cluster_layer.run(results=results)
        log.info(f"  [CLUSTER_VP] {cl_status.get('enriched')} Ticker enrichiert")
    except Exception as _cle:
        log.warning(f"  [CLUSTER_VP] übersprungen: {_cle}")
        for _r in results:
            for _k in ["nearestClusterPocDist","dominantClusterVol",
                       "clusterDelta","priceAboveDominant","nearestClusterPoc"]:
                _r.setdefault(_k, None)

    try:
        import val_layer
        val_status = val_layer.run(results=results)
        master["valueScanner"] = {
            "ok":         val_status.get("ok"),
            "version":    val_status.get("version"),
            "finWeek":    val_status.get("finWeek"),
            "universe":   val_status.get("universe"),
            "stufe1Pass": val_status.get("stufe1Pass"),
            "scored":     val_status.get("scored"),
            "wheelCount": val_status.get("wheelCount"),
            "shortlist":  val_status.get("shortlist", []),
            "promote":    val_status.get("promote", {}),
        }
        log.info(f"  [VAL] Value-Scanner: {val_status.get('stufe1Pass')} S1-Pass, "
                 f"Top-50 Shortlist, {val_status.get('wheelCount')} Wheel-Kandidaten")
    except Exception as _ve:
        log.warning(f"  [VAL] Value-Scanner übersprungen (nicht kritisch): {_ve}")
        master["valueScanner"] = {"ok": False, "reason": f"exception: {_ve}", "shortlist": []}

    payload_size = len(json.dumps(master)) / 1024
    log.info(f"\n📊 Master-JSON: {payload_size:.0f} KB | {len(results)} Ticker")
    log.info(f"   Top40 Long: {len(top40_long)} | Mean Reversion: {len(mean_reversion)}")

    # 7. Lokales Backup
    # v5.46.0: Datei (Generator-Eingang) und KV erhalten die oeffentliche Kopie ohne
    # internes DCE-Objekt; `master` selbst bleibt voll (privates Archiv-Snapshot).
    from dce_public import split_public_master
    master_public = split_public_master(master)
    master["dce_public"] = master_public["dce_public"]  # auch im privaten Snapshot (Abgleich mit Digest)
    with open("master_market_data.json", "w", encoding="utf-8") as f:
        json.dump(_json_safe(master_public), f, ensure_ascii=False, separators=(",", ":"))
    log.info(f"   💾 Lokal gespeichert: master_market_data.json (oeffentliche Kopie, ohne internes DCE)")

    # 7b. Rolling-Window-Archiv: master_market_data gzip'd ins data/snapshots/ Verzeichnis
    # (v5.16.0, 22.07.2026): 90-Tage-Rolling-Window für Cross-Repo-Nutzung.
    # Namensschema: data/snapshots/YYYY-MM-DD_HH.json.gz (Lauf-Stunde für 2 Runs/Tag)
    # Rotation: Dateien älter als 90 Tage werden automatisch gelöscht.
    # FIN-Archiv: tr_backup.py übernimmt historische Sicherung via KV-Export.
    try:
        import gzip, glob
        from datetime import datetime as _dt_snap, timezone as _tz_snap
        _snap_dir = "data/snapshots"
        os.makedirs(_snap_dir, exist_ok=True)
        _now_utc = _dt_snap.now(_tz_snap.utc)
        _snap_name = f"{_snap_dir}/{_now_utc.strftime('%Y-%m-%d_%H')}.json.gz"
        _snap_bytes = json.dumps(_json_safe(master), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with gzip.open(_snap_name, "wb", compresslevel=6) as gz:
            gz.write(_snap_bytes)
        _snap_kb = len(_snap_bytes) / 1024
        _snap_gz_kb = os.path.getsize(_snap_name) / 1024
        log.info(f"   📦 Snapshot: {_snap_name} ({_snap_kb:.0f} KB → {_snap_gz_kb:.0f} KB gz)")
        # Rotation: Dateien älter als 90 Tage löschen
        _cutoff = _now_utc.timestamp() - 90 * 86400
        _deleted = 0
        for _old in glob.glob(f"{_snap_dir}/*.json.gz"):
            if os.path.getmtime(_old) < _cutoff:
                os.remove(_old)
                _deleted += 1
        if _deleted:
            log.info(f"   🗑️  {_deleted} Snapshots älter als 90 Tage gelöscht")
    except Exception as _e:
        log.warning(f"   ⚠️ Snapshot-Archivierung fehlgeschlagen: {_e}")

    # 8. Cloudflare KV Upload
    log.info(f"\n☁️  Cloudflare KV Upload...")
    push_to_cloudflare_kv(master_public, key="master_market_data")
    # v5.46.0: internes DCE-Objekt in eigenen Key (Worker: nur Owner-Token)
    if master.get("dce") is not None:
        if not push_to_cloudflare_kv(master["dce"], key="dce_internal"):
            log.warning("   dce_internal: KV-Upload fehlgeschlagen (Owner-Ansicht ohne DCE bis zum naechsten Lauf)")

    # Degraded-Status zuruecksetzen (Backlog №35-Vervollstaendigung, 24.08.2026):
    # dieser Lauf war erfolgreich (wir sind hier, weil der 50%-Valid-Check oben
    # NICHT ausgeloest hat) -- also alten Degraded-Zustand explizit loeschen,
    # sonst bliebe ein einmal gesetztes degraded_status=true fuer immer stehen
    # und das Frontend wuerde einen veralteten Warn-Banner nie wieder los.
    push_to_cloudflare_kv({"degraded": False}, key="degraded_status")

    # Separater KV-Key für schnellen Options-Desk Zugriff
    options_kv = {
        "generated":        master["meta"]["generated"],
        "last_trading_day": master["meta"].get("last_trading_day"),
        "tickers":          options_watchlist,
        "count":            len(options_watchlist),
        "criteria": {
            "note":       "Kein Preisfilter — US-ADR Universum sichert Liquidität",
            "min_hvp":    20,   # CSP Gate (Unleashed v2)
            "min_score":  30,
            "macro":      "GEX/PCR Overlay aktiv",
        }
    }
    push_to_cloudflare_kv(options_kv, key="options_watchlist")
    # 10. Market Snapshot — alle Indikatoren für externe Konsumenten
    log.info(f"\n[MARKET] Market-Snapshot schreiben...")
    try:
        _ms_tday = master["meta"].get("last_trading_day") or \
                   datetime.now(timezone.utc).strftime("%Y-%m-%d")
        log.info(f"[MARKET] tday={_ms_tday}, results={len(results)} Ticker")

        _ms_ok = _write_market_snapshot(results, _ms_tday)
        log.info(f"[MARKET] _write_market_snapshot returned: {_ms_ok}")
    except Exception as _me:
        import traceback
        log.warning(f"[MARKET] fehlerisoliert übersprungen: {_me}")
        log.warning(f"[MARKET] Traceback: {traceback.format_exc()}")
    # 9. Daily Market Snapshot - serverseitiges Briefing fuer Beta-Tester
    log.info(f"\n[SNAPSHOT] Daily Market Snapshot generieren...")
    try:
        # MCM-Parität (v5.13.0): hist_data für build_server_market_context() verfügbar machen.
        # Analog zum regimeUsed-Patch: wird in master injiziert, damit generate_daily_snapshot()
        # keine Signatur-Änderung braucht. Schlüssel mit "_" Prefix = interne Nutzung, nicht im KV.
        master["_hist_data"] = hist_data
        _snap_result = generate_daily_snapshot(master)
        # v5.50.0 (#112): kanonischer Tagesstand statt Stunden-Regel (bisher: vor 12 UTC
        # daily_market_snapshot, danach daily_market_snapshot_us UND daily_market_snapshot —
        # jeder Lauf ueberschrieb die Briefing-Grundlage). Regeln: publish_daily_snapshot().
        _pub = publish_daily_snapshot(_snap_result, master)
        _snap_ok = _snap_result.get("ok")
        master["dailySnapshot"] = {"ok": _snap_ok, "reason": _snap_result.get("reason"), **_pub}
    except Exception as _se:
        log.warning(f"  [SNAPSHOT] fehlerisoliert uebersprungen: {_se}")
        master["dailySnapshot"] = {"ok": False, "reason": f"exception: {_se}"}

    log.info(f"   ✅ options_watchlist KV-Key aktualisiert ({len(options_watchlist)} Ticker)")

    log.info(f"\n{'='*60}")
    log.info(f"✅ Fertig in {elapsed}s")
    log.info(f"{'='*60}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[ABORT] KeyboardInterrupt", flush=True)
    except MemoryError:
        print("[ABORT] MemoryError — OOM Kill", flush=True)
        raise
    except Exception as _e:
        print(f"[ABORT] Unbehandelte Exception: {type(_e).__name__}: {_e}", flush=True)
        import traceback; traceback.print_exc()
        raise
