/**
 * ko-watchdog — Cloudflare Worker
 * =====================================
 * Stand: SUITE №85 Phase 1 Teil 2 (11.12.2026) — Frischeprüfung nach
 * Referenz-Handelstag statt nach UTC-Kalendertag.
 *
 * Logik:
 *   1. Liest master_market_data aus KV und daraus meta.generated (ISO-Zeit-
 *      stempel) und meta.last_trading_day (YYYY-MM-DD; fehlt bei alten Ständen).
 *   2. Bestimmt den Referenz-Handelstag R für den Prüfzeitpunkt (UTC):
 *        - Ab 21:30 UTC gilt der aktuelle UTC-Tag als Kandidat, vorher der
 *          Vortag (21:30 UTC = Ende des Schutzfensters der Session-Schranke im
 *          Workflow; erst danach darf ein Lauf die Daten des Tages liefern).
 *        - Vom Kandidaten wird rückwärts bis zum nächsten NYSE-Handelstag
 *          gegangen (Wochenende und US_HOLIDAYS ausgenommen).
 *   3. Frisch, wenn BEIDES gilt:
 *        a) meta.generated >= R T21:30:00Z (Lauf nach Ende der Sitzung von R)
 *        b) meta.last_trading_day >= R (falls vorhanden; sonst nur a)
 *   4. Frisch → nichts tun. Nicht frisch → workflow_dispatch.
 *
 * Gilt für jeden Cron-Ausdruck gleich; der Cron-Ausdruck wird nur protokolliert.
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
// Gleiche Liste wie axel-scanner v519.1 (uiq-tracker #91), Quelle
// nyse.com/markets/hours-calendars, abgerufen 09.12.2026.
// Vor Ablauf von US_HOLIDAYS_VALID_THROUGH um das Folgejahr ergänzen; danach
// gilt jeder Werktag als Handelstag (an Feiertagen ggf. ein überflüssiger,
// durch Dedupe folgenloser Dispatch) und das Protokoll warnt.
const US_HOLIDAYS = [
  "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
  "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
  "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
  "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
  "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"
];
const US_HOLIDAYS_VALID_THROUGH = "2027-12-31";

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
             ` und last_trading_day >= ${f.referenceDay}`);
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

  // master_market_data ist mehrere MB — kein vollständiges Parsen. Der erste
  // Treffer liegt im meta-Block am Dateianfang (geprüft am Archiv-Snapshot
  // uiq-archive data/snapshots/2026-12-11_04.json.gz: "generated" und
  // "last_trading_day" zuerst im meta-Block, "last_trading_day" nur dort).
  const g = raw.match(/"generated"\s*:\s*"([^"]+)"/);
  const l = raw.match(/"last_trading_day"\s*:\s*"(\d{4}-\d{2}-\d{2})/);
  const generated = g ? g[1] : null;
  const lastTradingDay = l ? l[1] : null;

  if (!generated) {
    return { ...base, isFresh: false, generated: null, lastTradingDay,
             reason: "generated nicht gefunden", error: "Parse-Fehler: generated-Feld nicht gefunden" };
  }

  const generatedOk = generated >= requiredGenerated;   // ISO-8601, lexikografisch vergleichbar
  const ltdOk = lastTradingDay === null ? true : lastTradingDay >= referenceDay;
  const isFresh = generatedOk && ltdOk;
  const reason = isFresh
    ? (lastTradingDay === null ? "generated nach Sitzungsende (last_trading_day fehlt)" : "generated und last_trading_day passen")
    : (!generatedOk ? "generated vor Ende der Sitzung des Referenztags" : "last_trading_day älter als Referenztag");

  return { ...base, isFresh, generated, lastTradingDay, reason };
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
