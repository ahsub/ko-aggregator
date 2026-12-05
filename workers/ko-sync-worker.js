// ko-sync-worker.js v2.7
//
// ÄNDERUNG v2.7 (05.12.2026, Claude + Axel, Aufgabe uiq-public-auth, Entscheidung E1-a):
// NEU GET /public/degraded_status. Liest ausschließlich den festen KV-Key
// `degraded_status` (vom Aggregator geschrieben: {"degraded": false} oder das
// Degraded-Objekt bei yfinance-Ausfall) mit derselben Bearer-Prüfung wie /public/digest
// (STATIC_TOKEN oder OWNER_TOKEN). Ausgeliefert werden nur die Felder degraded,
// reason, validPct, validCount, totalCount, detectedAt; kein Schreibzugriff, kein
// Pfadparameter. Ohne gültigen Bearer 401, Key fehlt 404, unlesbarer Inhalt oder
// KV-Fehler 500 mit festem Text (keine Ausnahme-Details).
// Bisher lief fetchDegradedStatus() in index.html mangels Route ins /sync-Token-Gate (401).
// Alle übrigen Routen unverändert.
//
// ÄNDERUNG v2.6 (05.12.2026, Claude + Axel, Aufgabe ko-sync-auth): /sync/* prüft das
// X-UIQ-Token jetzt gegen eine serverseitige Freigabeliste. Bisher diente das Token nur
// als Namensraum: Wer ein Token kannte (oder eines erfand), konnte die Daten darunter
// lesen, überschreiben und mit DELETE /sync/all löschen. Neu: Secret SYNC_TOKEN_SHA256
// (kommagetrennte SHA-256-Hexwerte der freigegebenen Tokens, jeweils über das klein-
// geschriebene Token berechnet, passend zum KV-Prefix). Nicht gesetzt oder leer
// -> 503 SYNC_NOT_CONFIGURED für alle /sync/*-Anfragen mit formal gültigem Token (fail-closed;
// fehlendes Token bleibt 401 NO_TOKEN, ungültiges Format 400 INVALID_TOKEN). Token nicht in der
// Liste -> 401 TOKEN_NOT_ALLOWED. KV-Schlüssel bleiben `{token}:{key}` (keine Migration).
// /public/*, /owner/* und OPTIONS unverändert.
//
// ÄNDERUNG v2.5 (30.09.2026, Claude + Axel, SUITE №72 / Runmap 2 Nacht A, ADR-1):
// DCE-Trennung. (1) sanitizeMasterMarketData() entfernt für Nicht-Owner zusätzlich
// das interne DCE-Objekt `dce` und `meta.dce_cusum_buffer` (zweite Sicherung; der
// Aggregator v5.46.0 schreibt beides ohnehin nicht mehr in master_market_data).
// `dce_public` (Whitelist-Schema) bleibt öffentlich. (2) NEU: GET /owner/dce liefert
// den KV-Key `dce_internal` (volles internes DCE-Objekt) ausschließlich mit OWNER_TOKEN.
// Keine Änderung an Token-Isolation, /sync/* oder anderen /public/*-Routen.
// Cloudflare Worker — KV-Sync für UnderlyingIQ mit Token-Isolation
//
// VERSIONSHINWEIS (13.09.2026, Claude+Axel): dieser Datei-Kopf sprang bisher
// direkt von v2.1 auf diese Aenderung. index.html referenziert an zwei
// Stellen (Kommentare zu v481/v482, 28.08.2026) bereits "ko-sync-worker.js
// v2.2" fuer die dort beschriebene ki_eic-Stripping-Funktionalitaet
// (stripKiEic()/sanitizeOptionsItem() unten) — diese Funktionen SIND in
// dieser Datei bereits vorhanden und aktiv, nur der Datei-Kopf hier wurde
// damals nie auf "v2.2" hochgezaehlt (blieb bei "v2.1", s. Aenderungs-
// eintraege 27.08./11.09. unten, beide faelschlich noch als "v2.1" gefuehrt).
// Um die Kollision mit dem bereits an anderer Stelle referenzierten "v2.2"
// nicht zu wiederholen, wird DIESE Aenderung als v2.3 gefuehrt — TODO: bei
// Gelegenheit rueckwirkend klaeren/dokumentieren, dass die 28.08.-Aenderung
// nachtraeglich als v2.2 im Datei-Kopf ergaenzt gehoert (Single-Source-of-
// Truth-Luecke, analog zum bekannten Muster bei anderen Dateien).
//
// ÄNDERUNG v2.0 (12.07.2026): Token-basierte Nutzer-Isolation
// Jeder Nutzer setzt einmalig ein selbst gewähltes UIQ-Sync-Token (6-32 Zeichen).
// Alle KV-Keys werden als `{token}:{key}` gespeichert — vollständige Datentrennung
// zwischen verschiedenen Nutzern ohne serverseitige Benutzerverwaltung.
//
// ÄNDERUNG v2.1 (27.08.2026, Legal-Briefing-Audit №61): die vier /public/*-
// Endpunkte waren bisher KOMPLETT UNAUTHENTIFIZIERT — für jeden im Internet
// abrufbar, nicht nur für Beta-Tester. Fix: Bearer-Token-Pflicht (STATIC_TOKEN
// oder OWNER_TOKEN, per checkPublicAuth()) auf allen /public/*-Routen. Für
// master_market_data/options_watchlist zusätzlich: Nicht-Owner bekommen eine
// sanitisierte Fassung ohne konkrete KI-Trade-Parameter (trigger/stopLoss/
// target/positionPct/leverageRec bzw. strikeSuggestion/dte/deltaTarget/
// premiumEstimate) — Owner sieht weiterhin die volle Antwort.
//
// ÄNDERUNG v2.1 (11.09.2026): neue Route /public/digest — liest den
// vorproduzierten Tages-Digest (KV-Key "public/digest/latest", geschrieben
// von generate_public_recommendations.js). Voraussetzung für die geplante
// Frontend-Anbindung an openKiBriefing()/runAlphaLbKI() an den Public
// Digest. Gleiches Auth-Muster wie die vier Routen oben, kein neues Secret,
// keine Sanitize-Funktion nötig — der Digest ist laut Schema (Technical
// Implementation v1.0, §3.7) bereits bewusst ohne EIC-/sensible Felder gebaut.
//
// ÄNDERUNG v2.4 (16.09.2026, Thema 3): AI_OUTPUT_STRATEGIES um die fünf
// Options-Strategien (csp_wheel/atmna/weekly_income/cc/collar) erweitert —
// generate_public_recommendations.js (v1.4) und index.html (v513) waren
// bereits erweitert, diese Whitelist wurde dabei übersehen. Live-Fund
// (16.09.2026): GET /public/ai_output/atmna lieferte 404 "Unbekannte oder
// nicht unterstützte Strategie" trotz erfolgreich generiertem nächtlichem
// Digest — der Cache-Check in index.html wich dadurch korrekt (Fail-Open)
// auf einen Live-Call aus, konnte den Cache aber strukturell nie treffen.
// Reine Whitelist-Erweiterung, keine sonstige Änderung an dieser Route
// (Sanitize-Logik bleibt unverändert nicht nötig, s. Kommentar dort).
//
// ÄNDERUNG v2.3 (13.09.2026, Claude+Axel): neue Route
// /public/ai_output/:strategy — liest die VOLLE, bereits nachts fertig
// generierte KI-Narrative je Strategie (KV-Key "public/ai_output/latest/
// {strategy}", NEU von generate_public_recommendations.js geschrieben,
// zusätzlich zum bestehenden Archiv-Key). Grund: der Public Digest oben
// enthält nur eine kurze, statisch-templatete rationale (kein Anthropic-
// Text) — für die eigentliche Sprint-Absicht (volle KI-Narrative dem
// Public-User zur Verfügung stellen, Cache-First statt täglich doppelter
// Anthropic-Call) reicht /public/digest allein nicht aus. Nur für die 10
// Equity-/KO-Strategien (AI_OUTPUT_STRATEGIES unten) — seit v2.4
// (16.09.2026) auch für die 5 Options-Strategien, s. dortiger Eintrag.
// Gleiches Bearer-Auth-Muster, kein neues Secret.
//
// Header: X-UIQ-Token: <token>  (nur für /sync/* — /public/* nutzt Authorization: Bearer)
// Erlaubte Keys: watchlist, backlog_winners, backlog_oversold, backlog_tracking,
//                scan_results, admin_settings, alert_watchlist
// Endpoints:
//   GET  /public/master_market_data     → öffentlich (Bearer-Token), sanitisiert für Nicht-Owner
//   GET  /public/options_watchlist      → öffentlich (Bearer-Token), sanitisiert für Nicht-Owner
//   GET  /owner/dce                     → NUR Owner-Token: internes DCE-Objekt (KV dce_internal), v2.5
//   GET  /public/daily_market_snapshot  → öffentlich (Bearer-Token)
//   GET  /public/daily_market_snapshot_us → öffentlich (Bearer-Token)
//   GET  /public/digest                 → öffentlich (Bearer-Token)
//   GET  /public/degraded_status        → öffentlich (Bearer-Token), nur Felder aus DEGRADED_STATUS_FIELDS (v2.7)
//   GET  /public/ai_output/:strategy    → öffentlich (Bearer-Token), nur die
//                                          10 Equity-/KO-Strategien (NEU, v2.3)
//   GET  /sync/status          → Status aller eigenen Keys
//   GET  /sync/:key            → Eigenen Key lesen
//   POST /sync/:key            → Eigenen Key schreiben
//   DELETE /sync/all           → Alle eigenen Keys löschen (Konto-Reset)

const ALLOWED_KEYS = new Set([
  'watchlist', 'backlog_winners', 'backlog_oversold', 'backlog_tracking',
  'scan_results', 'admin_settings', 'alert_watchlist'
]);

// AKTUALISIERT (v2.4, 16.09.2026, Thema 3): um die fuenf Options-Strategien
// erweitert — das war die dritte, uebersehene Stelle desselben Single-
// Source-of-Truth-Musters, das der Kommentar unten schon am 13.09.2026
// explizit vorausgesagt hatte ("bei kuenftiger Erweiterung ... alle drei
// Stellen mitpflegen"). generate_public_recommendations.js (v1.4) und
// index.html (v513) wurden bereits erweitert; DIESE Whitelist hier wurde
// dabei zunaechst uebersehen — Live-Fund: /public/ai_output/atmna lieferte
// "Unbekannte oder nicht unterstuetzte Strategie" trotz erfolgreich
// generiertem Digest, wodurch der Cache-Check in index.html korrekt (Fail-
// Open) auf einen Live-Call auswich, aber eben nie den Cache treffen konnte.
// NEU (v2.3, 13.09.2026): Whitelist für /public/ai_output/:strategy — nur
// diese 10 Strategien laufen durch AI_delivery_public und haben einen
// "public/ai_output/latest/{strategy}"-Key. MUSS identisch bleiben zu
// EQUITY_STRATEGIES in generate_public_recommendations.js (Object.keys von
// STRAT_SCORE_FIELD dort) UND zu STRAT_SCORE_FIELD/DIGEST_CACHE_STRATEGIES
// in index.html — bei künftiger Erweiterung auf die 5 Options-Strategien
// alle drei Stellen mitpflegen (bekanntes Single-Source-of-Truth-Risiko,
// s. Übergabeprotokolle 07.09./07.09.2026).
const AI_OUTPUT_STRATEGIES = new Set([
  'ko', 'momentum', 'breakout', 'vcp', 'swing',
  'meanrev', 'breakdown', 'fading_short', 'dividend', 'value',
  'csp_wheel', 'atmna', 'weekly_income', 'cc', 'collar'
]);

// NEU (v2.7): Felder, die /public/degraded_status ausliefert (Schema aus
// market_aggregator.py). Weitere Felder im KV-Objekt werden nicht durchgereicht.
const DEGRADED_STATUS_FIELDS = ['degraded', 'reason', 'validPct', 'validCount', 'totalCount', 'detectedAt'];

const TOKEN_MIN = 6;
const TOKEN_MAX = 32;
// Erlaubte Zeichen: alphanumerisch + Bindestrich + Unterstrich
const TOKEN_RE  = /^[a-zA-Z0-9_\-]+$/;

// v2.6: Freigabeliste für /sync/* aus dem Secret SYNC_TOKEN_SHA256 (kommagetrennt,
// SHA-256 als 64-stelliges Hex, Groß-/Kleinschreibung egal, Leerzeichen erlaubt).
function parseAllowedTokenHashes(raw) {
  return new Set(String(raw || '')
    .split(',')
    .map((h) => h.trim().toLowerCase())
    .filter((h) => /^[0-9a-f]{64}$/.test(h)));
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// ── Sanitize-Helfer (v2.1, 27.08.2026) — entfernen konkrete KI-Trade-Parameter
// aus der Antwort für Nicht-Owner. ──────────────────────────────────────────
const KI_SENSITIVE_SHORTLIST = ['trigger', 'stopLoss', 'target', 'crv', 'holdingDays', 'positionPct', 'leverageRec'];
const KI_SENSITIVE_OPTIONS_LEGACY = ['strikeSuggestion', 'dte', 'deltaTarget', 'premiumEstimate'];

function stripKiFields(item, sensitiveKeys) {
  if (!item || !item.ki) return item;
  const ki = { ...item.ki };
  for (const k of sensitiveKeys) delete ki[k];
  return { ...item, ki };
}

function stripKiEic(item) {
  if (!item || !item.ki_eic) return item;
  const { ki_eic, ...rest } = item;
  return rest;
}

function sanitizeOptionsItem(item) {
  return stripKiEic(stripKiFields(item, KI_SENSITIVE_OPTIONS_LEGACY));
}

function sanitizeMasterMarketData(obj) {
  if (obj && Array.isArray(obj.masterShortlist)) {
    obj.masterShortlist = obj.masterShortlist.map((c) => stripKiFields(c, KI_SENSITIVE_SHORTLIST));
  }
  if (obj && Array.isArray(obj.optionsWatchlist)) {
    obj.optionsWatchlist = obj.optionsWatchlist.map(sanitizeOptionsItem);
  }
  // v2.5 (ADR-1): internes DCE-Objekt und sein CUSUM-Puffer nie an Nicht-Owner
  if (obj && typeof obj === 'object') {
    delete obj.dce;
    if (obj.meta && typeof obj.meta === 'object') delete obj.meta.dce_cusum_buffer;
  }
  return obj;
}

function sanitizeOptionsWatchlist(obj) {
  if (Array.isArray(obj)) {
    return obj.map(sanitizeOptionsItem);
  }
  if (obj && Array.isArray(obj.tickers)) {
    obj.tickers = obj.tickers.map(sanitizeOptionsItem);
  }
  return obj;
}

export default {
  async fetch(request, env) {
    const url  = new URL(request.url);
    const path = url.pathname;

    const cors = {
      'Access-Control-Allow-Origin':  '*',
      'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, X-UIQ-Token, Authorization',
      'Content-Type': 'application/json'
    };

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: cors });
    }

    // ── Bearer-Token-Auth für /public/*-Routen (v2.1, 27.08.2026) ─────────────
    function checkPublicAuth() {
      const authHeader = request.headers.get('Authorization') || '';
      const bearer = authHeader.startsWith('Bearer ') ? authHeader.slice(7) : '';
      const isOwner = !!env.OWNER_TOKEN && bearer === env.OWNER_TOKEN;
      const isValid = isOwner || (!!env.STATIC_TOKEN && bearer === env.STATIC_TOKEN);
      return { isValid, isOwner };
    }

    // ── GET /public/master_market_data — Bearer-Token nötig ───────────────────
    // Liest master_market_data direkt aus KV (read-only, kein User-Prefix).
    // Wird von loadKVMasterData() im Frontend genutzt.
    if (path === '/public/master_market_data' && request.method === 'GET') {
      const { isValid, isOwner } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('master_market_data', { type: 'text' });
        if (!raw) {
          return new Response(JSON.stringify({ error: 'master_market_data nicht im KV' }),
            { status: 404, headers: cors });
        }
        if (isOwner) {
          return new Response(raw, {
            headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
          });
        }
        let parsed;
        try {
          parsed = JSON.parse(raw);
        } catch (e) {
          return new Response(raw, { headers: { ...cors, 'Content-Type': 'application/json' } });
        }
        parsed = sanitizeMasterMarketData(parsed);
        return new Response(JSON.stringify(parsed), {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /owner/dce — NUR Owner-Token (v2.5, 30.09.2026, ADR-1) ─────────────
    // Internes DCE-Objekt (confidence, mode, direction, position_size, warnings, ...).
    // Nicht-Owner (auch gültiger STATIC_TOKEN) erhalten 403; kein Cache.
    if (path === '/owner/dce' && request.method === 'GET') {
      const { isValid, isOwner } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      if (!isOwner) {
        return new Response(JSON.stringify({ error: 'Forbidden' }), { status: 403, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('dce_internal', { type: 'text' });
        if (!raw) {
          return new Response(JSON.stringify({ error: 'dce_internal nicht im KV' }),
            { status: 404, headers: cors });
        }
        return new Response(raw, {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/options_watchlist — Bearer-Token nötig ─────────────────────
    if (path === '/public/options_watchlist' && request.method === 'GET') {
      const { isValid, isOwner } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('options_watchlist', { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ error: 'options_watchlist nicht im KV' }),
          { status: 404, headers: cors });
        if (isOwner) {
          return new Response(raw, {
            headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
          });
        }
        let parsed;
        try {
          parsed = JSON.parse(raw);
        } catch (e) {
          return new Response(raw, { headers: { ...cors, 'Content-Type': 'application/json' } });
        }
        parsed = sanitizeOptionsWatchlist(parsed);
        return new Response(JSON.stringify(parsed), {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/daily_market_snapshot — gecachtes Morning Briefing ────────
    if (path === '/public/daily_market_snapshot' && request.method === 'GET') {
      const { isValid } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('daily_market_snapshot', { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ ok: false, reason: 'not_yet_generated' }),
          { status: 404, headers: cors });
        return new Response(raw, {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/daily_market_snapshot_us — NYSE-Lauf Briefing ──────────────
    if (path === '/public/daily_market_snapshot_us' && request.method === 'GET') {
      const { isValid } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('daily_market_snapshot_us', { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ ok: false, reason: 'not_yet_generated' }),
          { status: 404, headers: cors });
        return new Response(raw, {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/digest — vorproduzierter Tages-Digest (NEU, 11.09.2026) ───
    if (path === '/public/digest' && request.method === 'GET') {
      const { isValid } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('public/digest/latest', { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ ok: false, reason: 'not_yet_generated' }),
          { status: 404, headers: cors });
        return new Response(raw, {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/degraded_status — Datenqualitäts-Status des Aggregators (v2.7) ──
    // Fester KV-Key, keine Pfadparameter, nur lesend. Gleiche Auth wie /public/digest.
    if (path === '/public/degraded_status' && request.method === 'GET') {
      const { isValid } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get('degraded_status', { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ ok: false, reason: 'not_yet_generated' }),
          { status: 404, headers: cors });
        let src = null;
        try { src = JSON.parse(raw); } catch (_) { src = null; }
        if (!src || typeof src !== 'object' || Array.isArray(src)) {
          // Fester Text: keinen Rohinhalt in die Fehlermeldung übernehmen.
          return new Response(JSON.stringify({ error: 'degraded_status unlesbar' }), { status: 500, headers: cors });
        }
        const out = {};
        for (const f of DEGRADED_STATUS_FIELDS) if (f in src) out[f] = src[f];
        return new Response(JSON.stringify(out), {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(_) {
        // Fester Text: keine Details der KV-/Laufzeit-Ausnahme nach außen (uiq-public-auth R02-1).
        return new Response(JSON.stringify({ error: 'degraded_status nicht verfügbar' }), { status: 500, headers: cors });
      }
    }

    // ── GET /public/ai_output/:strategy — volle KI-Narrative je Strategie ──────
    // NEU (v2.3, 13.09.2026). Pfad-Segment nach dem Präfix ist die Strategie,
    // gegen AI_OUTPUT_STRATEGIES geprüft (verhindert beliebige KV-Key-Zugriffe
    // über den Pfad). Gleiches Auth wie /public/digest, keine Sanitize-Funktion
    // nötig — dieselbe Public-Mode-Narrative, die generate_public_
    // recommendations.js ohnehin schon regulatorisch gehärtet erzeugt.
    if (path.indexOf('/public/ai_output/') === 0 && request.method === 'GET') {
      const { isValid } = checkPublicAuth();
      if (!isValid) {
        return new Response(JSON.stringify({ error: 'Unauthorized' }), { status: 401, headers: cors });
      }
      const strategy = path.slice('/public/ai_output/'.length);
      if (!AI_OUTPUT_STRATEGIES.has(strategy)) {
        return new Response(JSON.stringify({ error: 'Unbekannte oder nicht unterstützte Strategie' }),
          { status: 404, headers: cors });
      }
      try {
        const raw = await env.KO_SYNC_KV.get(`public/ai_output/latest/${strategy}`, { type: 'text' });
        if (!raw) return new Response(JSON.stringify({ ok: false, reason: 'not_yet_generated' }),
          { status: 404, headers: cors });
        return new Response(raw, {
          headers: { ...cors, 'Content-Type': 'application/json', 'Cache-Control': 'private, max-age=300' }
        });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), { status: 500, headers: cors });
      }
    }

    // ── Token lesen + validieren (nur /sync/*) ─────────────────────────────────
    const token = (request.headers.get('X-UIQ-Token') || '').trim();

    // /sync/status und Schreib-/Lesezugriffe brauchen Token
    // Einzige Ausnahme: OPTIONS (oben bereits behandelt)
    if (!token) {
      return new Response(JSON.stringify({
        error:   'Kein UIQ-Sync-Token gesetzt.',
        hint:    'X-UIQ-Token Header fehlt. Token in UIQ-Einstellungen unter Cloud Sync setzen.',
        code:    'NO_TOKEN'
      }), { status: 401, headers: cors });
    }

    if (token.length < TOKEN_MIN || token.length > TOKEN_MAX || !TOKEN_RE.test(token)) {
      return new Response(JSON.stringify({
        error:  'Ungültiges UIQ-Sync-Token.',
        hint:   `Token: ${TOKEN_MIN}-${TOKEN_MAX} Zeichen, nur a-z A-Z 0-9 _ -`,
        code:   'INVALID_TOKEN'
      }), { status: 400, headers: cors });
    }

    // v2.6: Token muss serverseitig freigegeben sein (fail-closed ohne Freigabeliste)
    const allowedHashes = parseAllowedTokenHashes(env.SYNC_TOKEN_SHA256);
    if (allowedHashes.size === 0) {
      return new Response(JSON.stringify({
        error:  'Cloud-Sync ist serverseitig nicht konfiguriert.',
        code:   'SYNC_NOT_CONFIGURED'
      }), { status: 503, headers: cors });
    }
    // Kanonische Form wie beim KV-Prefix: Kleinschreibung (Groß-/Kleinschreibung war
    // schon bisher für den Namensraum ohne Bedeutung, s. pfx unten).
    if (!allowedHashes.has(await sha256Hex(token.toLowerCase()))) {
      return new Response(JSON.stringify({
        error:  'UIQ-Sync-Token ist nicht freigegeben.',
        code:   'TOKEN_NOT_ALLOWED'
      }), { status: 401, headers: cors });
    }

    // Alle KV-Keys mit Token-Prefix isolieren
    const pfx = token.toLowerCase() + ':';  // z.B. "axel2026:watchlist"

    // ── GET /sync/status — Status aller eigenen Keys ──────────────────────────
    if (path === '/sync/status' && request.method === 'GET') {
      const keys = [...ALLOWED_KEYS];
      const result = await Promise.all(keys.map(async (key) => {
        try {
          const val = await env.KO_SYNC_KV.getWithMetadata(pfx + key);
          return {
            key,
            exists:     val.value !== null,
            updated_at: val.metadata?.updated_at || null,
            size:       val.value ? val.value.length : 0
          };
        } catch(e) {
          return { key, exists: false, updated_at: null, size: 0 };
        }
      }));
      return new Response(JSON.stringify({
        status:  'ok',
        service: 'ko-sync v2.3',
        token:   token.slice(0, 3) + '***',  // nur Anfang zurückgeben (kein Full-Leak)
        time:    new Date().toISOString(),
        keys:    result
      }), { headers: cors });
    }

    // ── DELETE /sync/all — alle eigenen Keys löschen ──────────────────────────
    if (path === '/sync/all' && request.method === 'DELETE') {
      const keys   = [...ALLOWED_KEYS];
      let deleted = 0;
      for (const key of keys) {
        try {
          await env.KO_SYNC_KV.delete(pfx + key);
          deleted++;
        } catch(e) { /* silent */ }
      }
      return new Response(JSON.stringify({
        ok: true, deleted, token: token.slice(0, 3) + '***'
      }), { headers: cors });
    }

    // ── Match /sync/:key ──────────────────────────────────────────────────────
    const match = path.match(/^\/sync\/([a-z0-9_]+)$/);
    if (!match) {
      return new Response(JSON.stringify({ error: 'Not found', path }), {
        status: 404, headers: cors
      });
    }
    const key = match[1];

    // Nur erlaubte Keys
    if (key !== 'status' && !ALLOWED_KEYS.has(key)) {
      return new Response(JSON.stringify({
        error: `Unbekannter Key: ${key}`,
        allowed: [...ALLOWED_KEYS]
      }), { status: 400, headers: cors });
    }

    const kvKey = pfx + key;  // z.B. "axel2026:watchlist"

    // ── GET /sync/:key ────────────────────────────────────────────────────────
    if (request.method === 'GET') {
      try {
        const result = await env.KO_SYNC_KV.getWithMetadata(kvKey, { type: 'json' });
        if (result.value === null) {
          return new Response(JSON.stringify({ key, data: null, updated_at: null }),
            { headers: cors });
        }
        return new Response(JSON.stringify({
          key,
          data:       result.value,
          updated_at: result.metadata?.updated_at || null
        }), { headers: cors });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), {
          status: 500, headers: cors
        });
      }
    }

    // ── POST /sync/:key ───────────────────────────────────────────────────────
    if (request.method === 'POST') {
      try {
        const body       = await request.json();
        const updated_at = Date.now();
        await env.KO_SYNC_KV.put(kvKey, JSON.stringify(body.data), {
          metadata: { updated_at, token_prefix: token.slice(0, 3) }
        });
        return new Response(JSON.stringify({ ok: true, key, updated_at }),
          { headers: cors });
      } catch(e) {
        return new Response(JSON.stringify({ error: e.message }), {
          status: 500, headers: cors
        });
      }
    }

    return new Response(JSON.stringify({ error: 'Method not allowed' }), {
      status: 405, headers: cors
    });
  }
};
