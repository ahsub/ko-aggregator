/**
 * ko-watchdog — Cloudflare Worker
 * =====================================
 * Stand: SUITE №85 Phase 1 Teil 2 (11.12.2026, nach REVIEW-01) — Frischeprüfung
 * nach Referenz-Handelstag statt nach UTC-Kalendertag.
 *
 * Logik:
 *   1. Liest master_market_data aus KV und daraus den Block "meta" (erstes
 *      Objekt unter dem Schlüssel "meta", das "generated" enthält; nur dieser
 *      Block wird geparst): meta.generated (ISO-Zeitstempel, Format geprüft) und
 *      meta.last_trading_day (YYYY-MM-DD; fehlt bei alten Ständen).
 *   2. Bestimmt den Referenz-Handelstag R für den Prüfzeitpunkt (UTC):
 *        - Ab 21:30 UTC gilt der aktuelle UTC-Tag als Kandidat, vorher der
 *          Vortag (21:30 UTC = Ende des Schutzfensters der Session-Schranke im
 *          Workflow; erst danach darf ein Lauf die Daten des Tages liefern).
 *        - Vom Kandidaten wird rückwärts bis zum nächsten NYSE-Handelstag
 *          gegangen (Wochenende und US_HOLIDAYS ausgenommen).
 *   3. Frisch, wenn BEIDES gilt:
 *        a) meta.generated >= R T21:30:00Z (Lauf nach Ende der Sitzung von R)
 *        b) meta.last_trading_day == R (falls vorhanden; sonst nur a)
 *      b) ist ein zusätzlicher Filter, kein Nachweis: Der Aggregator setzt
 *      last_trading_day aus dem letzten SPY-Tagesbalken, fällt bei einem
 *      Abruffehler aber auf das Kalenderdatum zurück (market_aggregator.py
 *      get_last_trading_day()). In diesem Fall wirkt nur a) — das ist nicht
 *      schwächer als die Prüfung vor Teil 2 (nur generated). Abhilfe über eine
 *      Herkunftskennung im Aggregator ist ein eigener Arbeitspunkt.
 *   4. Frisch → nichts tun. Nicht frisch → workflow_dispatch.
 *
 * Gilt für jeden Cron-Ausdruck gleich; der Cron-Ausdruck wird nur protokolliert.
 * Hinweis Cloudflare-Cron: Wochentag 1 = Sonntag, 7 = Samstag (anders als
 * GitHub Actions); "1-5" ist So–Do, "1-6" So–Fr.
 * Die Zeitpläne selbst werden in einem eigenen Teil von Phase 1 korrigiert.
 * Ein Dispatch während Mo–Fr 13:00–21:30 UTC wird vom Workflow (Session-
 * Schranke, Phase 1 Teil 1) übersprungen.
 *
 * Vorher (bis Teil 2): Fallback "frisch, wenn generated am aktuellen UTC-Tag"
 * für alle tatsächlich bereitgestellten Crons; ein Lauf vor 00:00 UTC löste am
 * Folgetag um 04:15 UTC einen zweiten Lauf aus (UIQ-AUSLOESER-85 N4a, G1).
 *
 * Secrets (CF Worker Environment):
 *   KV_BINDING        — KV Namespace Binding (Name: "KV")
 *   GH_WATCHDOG_PAT   — GitHub PAT (scope: repo, Actions: write)
 *   GH_REPO           — "ahsub/ko-aggregator"
 *   GH_WORKFLOW       — "market-aggregator.yml"
 */

// NYSE-Börsenfeiertage (ganztägig geschlossen), yyyy-mm-dd.
// 2025–2027 wie axel-scanner v519.1 (uiq-tracker #91); 2028 ergänzt.
// Quelle nyse.com/markets/hours-calendars, abgerufen 09.12. und 11.12.2026
// (2028: Neujahr fällt auf Samstag und wird nicht nachgeholt).
// Vor Ablauf von US_HOLIDAYS_VALID_THROUGH um das Folgejahr ergänzen. Danach
// gilt jeder Werktag als Handelstag: An einem Feiertag kann ein zusätzlicher
// Lauf ausgelöst werden (Track-Record-Snapshot wird dedupliziert, Laufkosten
// fallen an); das Protokoll und /status warnen.
const US_HOLIDAYS = [
  "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
  "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
  "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
  "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
  "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
  "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19",
  "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25"
];
const US_HOLIDAYS_VALID_THROUGH = "2028-12-31";

// Ende des Schutzfensters der Session-Schranke (market-aggregator.yml), UTC.
const SESSION_CUTOFF_HHMM = "21:30";

export default {
  // Cron-Handler
  async scheduled(event, env, ctx) {
    ctx.waitUntil(runWatchdog(env, event.cron));
  },

  // HTTP-Handler: GET /status (nur lesend) oder GET /trigger
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === "/status") {
      // Gleiche Prüfung wie der Cron, ohne Dispatch.
      const result = await checkFreshness(env, new Date());
      return Response.json(result);
    }

    if (url.pathname === "/trigger") {
      // Nur für manuelle Tests — erzwingt Dispatch unabhängig vom Freshness-Check
      // (unverändert; nicht Gegenstand von Phase 1 Teil 2).
      const result = await dispatchGHA(env, "manual-test via /trigger");
      return Response.json(result);
    }

    return new Response("ko-watchdog — GET /status | /trigger", { status: 200 });
  }
};

// ─── Hauptlogik ───────────────────────────────────────────────────────────────

async function runWatchdog(env, cron) {
  const log = [];
  const now = new Date();
  log.push(`[${now.toISOString()}] Watchdog gestartet — Cron "${cron}", Prüfung nach Referenz-Handelstag`);

  try {
    const f = await checkFreshness(env, now);
    log.push(`Referenz-Handelstag: ${f.referenceDay} | erwartet generated >= ${f.requiredGenerated}` +
             ` und last_trading_day = ${f.referenceDay}`);
    log.push(`KV generated: ${f.generated ?? "nicht lesbar"} | last_trading_day: ${f.lastTradingDay ?? "nicht vorhanden"}`);
    if (f.holidayWarning) log.push(`WARNUNG: ${f.holidayWarning}`);
    if (f.error) log.push(`Hinweis: ${f.error}`);
    log.push(`Frisch: ${f.isFresh} (${f.reason})`);

    if (f.isFresh) {
      log.push("Daten des Referenz-Handelstags vorhanden — kein Eingriff noetig.");
      console.log(log.join("\n"));
      return;
    }

    log.push("Daten des Referenz-Handelstags fehlen — triggere workflow_dispatch.");
    const dispatch = await dispatchGHA(env, `watchdog-trigger referenztag ${f.referenceDay}`);
    log.push(`Dispatch-Status: ${dispatch.status} — ${dispatch.message}`);
  } catch (err) {
    log.push(`FEHLER: ${err.message}`);
  }

  console.log(log.join("\n"));
}

// ─── Referenz-Handelstag ──────────────────────────────────────────────────────

function isTradingDayUTC(date) {
  const day = date.getUTCDay(); // 0=So, 6=Sa
  if (day === 0 || day === 6) return false;
  return US_HOLIDAYS.indexOf(toDateString(date)) === -1;
}

// Letzter NYSE-Handelstag, dessen Daten zum Zeitpunkt `now` vorliegen müssen.
function referenceTradingDay(now) {
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const hhmm = now.toISOString().slice(11, 16);
  if (hhmm < SESSION_CUTOFF_HHMM) d.setUTCDate(d.getUTCDate() - 1);
  for (let i = 0; i < 14 && !isTradingDayUTC(d); i++) d.setUTCDate(d.getUTCDate() - 1);
  return toDateString(d);
}

// ─── Freshness-Check ──────────────────────────────────────────────────────────

async function checkFreshness(env, now) {
  const referenceDay = referenceTradingDay(now);
  const requiredGenerated = `${referenceDay}T${SESSION_CUTOFF_HHMM}:00Z`;
  const holidayWarning = referenceDay > US_HOLIDAYS_VALID_THROUGH
    ? `US_HOLIDAYS nur bis ${US_HOLIDAYS_VALID_THROUGH} gepflegt — Feiertage danach gelten als Handelstage`
    : null;
  const base = { referenceDay, requiredGenerated, holidayWarning, checkedAt: now.toISOString() };

  let raw;
  try {
    raw = await env.KV.get("master_market_data", { type: "text" });
  } catch (err) {
    return { ...base, isFresh: false, generated: null, lastTradingDay: null,
             reason: "KV nicht lesbar", error: `KV-Lesefehler: ${err.message}` };
  }
  if (!raw) {
    return { ...base, isFresh: false, generated: null, lastTradingDay: null,
             reason: "master_market_data fehlt", error: "master_market_data nicht im KV" };
  }

  // master_market_data ist mehrere MB — kein vollständiges Parsen. Gesucht
  // wird das erste Objekt unter dem Schlüssel "meta", das "generated" enthält;
  // nur dieses Objekt wird geparst. Ein String-Wert "meta" (z. B. in
  // schema.documentation) oder ein gleichnamiges Feld in einem anderen Block
  // wird so nicht verwendet.
  const meta = extractMeta(raw);
  if (!meta) {
    return { ...base, isFresh: false, generated: null, lastTradingDay: null,
             reason: "meta-Block nicht gefunden", error: "Parse-Fehler: kein meta-Objekt mit generated" };
  }
  const generated = typeof meta.generated === "string" ? meta.generated : null;
  const lastTradingDay = typeof meta.last_trading_day === "string" ? meta.last_trading_day : null;

  if (!generated || !isIsoUtc(generated)) {
    return { ...base, isFresh: false, generated, lastTradingDay,
             reason: "generated fehlt oder Format ungültig", error: "generated nicht im Format YYYY-MM-DDTHH:MM:SSZ" };
  }
  if (lastTradingDay !== null && !isIsoDate(lastTradingDay)) {
    return { ...base, isFresh: false, generated, lastTradingDay,
             reason: "last_trading_day Format ungültig", error: "last_trading_day nicht im Format YYYY-MM-DD" };
  }

  const generatedOk = generated >= requiredGenerated;   // ISO-8601, lexikografisch vergleichbar
  const ltdOk = lastTradingDay === null ? true : lastTradingDay === referenceDay;
  const isFresh = generatedOk && ltdOk;
  const reason = isFresh
    ? (lastTradingDay === null ? "generated nach Sitzungsende (last_trading_day fehlt)" : "generated und last_trading_day passen")
    : (!generatedOk ? "generated vor Ende der Sitzung des Referenztags"
       : (lastTradingDay < referenceDay ? "last_trading_day älter als Referenztag"
                                        : "last_trading_day jünger als Referenztag (Lauf während der Sitzung oder Ersatzwert)"));

  return { ...base, isFresh, generated, lastTradingDay, reason };
}

// Erstes Objekt unter einem Schlüssel "meta", das ein Feld "generated" hat.
// Sucht die öffnende Klammer, ermittelt das schließende Gegenstück unter
// Beachtung von Strings und Escapes und parst nur diesen Ausschnitt.
function extractMeta(raw) {
  const re = /"meta"\s*:\s*\{/g;
  let m;
  while ((m = re.exec(raw)) !== null) {
    const start = m.index + m[0].length - 1;
    let depth = 0, inStr = false, end = -1;
    for (let i = start; i < raw.length; i++) {
      const c = raw[i];
      if (inStr) {
        if (c === "\\") { i++; continue; }
        if (c === '"') inStr = false;
        continue;
      }
      if (c === '"') { inStr = true; continue; }
      if (c === "{") depth++;
      else if (c === "}") { depth--; if (depth === 0) { end = i; break; } }
    }
    if (end < 0) return null;
    try {
      const obj = JSON.parse(raw.slice(start, end + 1));
      if (obj && typeof obj === "object" && "generated" in obj) return obj;
    } catch (_) { /* nächsten Treffer prüfen */ }
  }
  return null;
}

function isIsoUtc(s) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(s)) return false;
  const d = new Date(s);
  return !isNaN(d.getTime()) && d.toISOString().slice(0, 19) + "Z" === s;
}

function isIsoDate(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + "T00:00:00Z");
  return !isNaN(d.getTime()) && toDateString(d) === s;
}

// ─── GitHub workflow_dispatch ─────────────────────────────────────────────────

async function dispatchGHA(env, reason) {
  const repo     = env.GH_REPO     ?? "ahsub/ko-aggregator";
  const workflow = env.GH_WORKFLOW  ?? "market-aggregator.yml";
  const pat      = env.GH_WATCHDOG_PAT;

  if (!pat) {
    return { status: "error", message: "GH_WATCHDOG_PAT Secret fehlt" };
  }

  const url = `https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`;

  const resp = await fetch(url, {
    method: "POST",
    headers: {
      "Authorization": `token ${pat}`,
      "Accept":        "application/vnd.github.v3+json",
      "Content-Type":  "application/json",
      "User-Agent":    "ko-watchdog"
    },
    body: JSON.stringify({ ref: "main" })
  });

  if (resp.status === 204) {
    return { status: "ok", message: `workflow_dispatch erfolgreich (${reason})` };
  }

  const body = await resp.text().catch(() => "");
  return { status: "error", message: `GH API ${resp.status}: ${body}` };
}

// ─── Hilfsfunktionen ─────────────────────────────────────────────────────────

function toDateString(date) {
  // "2026-07-13" in UTC
  return date.toISOString().slice(0, 10);
}
