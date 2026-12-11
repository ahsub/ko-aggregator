// Offline-Test SUITE №85 Phase 1 Teil 2: Frischeprüfung des ko-watchdog nach
// Referenz-Handelstag.
// Aufruf:  node workers/ko-watchdog/test-watchdog-teil2.mjs [pfad/zu/ko-watchdog.js]
//   (ohne Argument: ko-watchdog.js im selben Verzeichnis)
// Kein Netz: globales fetch wird ersetzt und zählt nur Dispatch-Versuche.
// Kein echtes Token (Dummy), keine Bereitstellung. Exit 1 bei Abweichung.
// Gegenprobe: mit der Fassung vor Teil 2 aufrufen — muss scheitern.
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';

const src = process.argv[2] || join(dirname(fileURLToPath(import.meta.url)), 'ko-watchdog.js');
const buf = readFileSync(src);
const sha = createHash('sha256').update(buf).digest('hex');
const dir = mkdtempSync(join(tmpdir(), 'wd2-'));
const modPath = join(dir, 'ko-watchdog.mjs');
writeFileSync(modPath, buf);

const calls = [];
globalThis.fetch = async (url) => { calls.push(String(url)); return { status: 204, text: async () => '' }; };
const RealDate = Date;
function setNow(iso) {
  const t = new RealDate(iso).getTime();
  globalThis.Date = class extends RealDate {
    constructor(...a) { a.length ? super(...a) : super(t); }
    static now() { return t; }
  };
}
const mod = (await import(pathToFileURL(modPath).href)).default;
const out = console.log;
const logs = [];
console.log = (s) => { logs.push(String(s)); };

function kvRaw(meta, opts = {}) {
  if (meta === null) return null;
  if (opts.raw) return opts.raw;
  // Aufbau wie master_market_data (Archiv-Snapshot 11.12.2026): "schema" mit
  // schema.documentation.meta als String-Wert vor dem echten meta-Block.
  return JSON.stringify({ schema: { version: '3.0', documentation: { meta: 'Run-Metadaten: Zeitstempel' } },
                          meta, market: { x: 1 }, tickers: {} });
}
function envFor(raw, kvThrows = false) {
  return {
    KV: { get: async () => { if (kvThrows) throw new Error('KV down'); return raw; } },
    GH_WATCHDOG_PAT: 'DUMMY-NICHT-ECHT'
  };
}

const results = [];
async function cronCase(name, nowISO, cron, meta, expectDispatch, opts = {}) {
  setNow(nowISO); calls.length = 0; logs.length = 0;
  let waited;
  await mod.scheduled({ cron }, envFor(kvRaw(meta, opts), opts.kvThrows), { waitUntil: (p) => { waited = p; } });
  await waited;
  const did = calls.length > 0;
  const refLine = logs.join('\n').match(/Referenz-Handelstag: (\S+)/);
  const ref = refLine ? refLine[1] : '—';
  let ok = did === expectDispatch;
  if (opts.expectRef) ok = ok && ref === opts.expectRef;
  results.push(ok);
  out(`${ok ? 'ok  ' : 'FAIL'} ${name} | ${nowISO} | Referenztag ${ref}${opts.expectRef ? ` (erwartet ${opts.expectRef})` : ''} | Dispatch ${did ? 'ja' : 'nein'} (erwartet ${expectDispatch ? 'ja' : 'nein'})`);
}
async function statusCase(name, nowISO, meta, check) {
  setNow(nowISO); calls.length = 0;
  const resp = await mod.fetch(new Request('https://watchdog.test/status'), envFor(kvRaw(meta)), {});
  let body = null; try { body = await resp.json(); } catch { body = null; }
  const ok = calls.length === 0 && body !== null && check(body);
  results.push(ok);
  out(`${ok ? 'ok  ' : 'FAIL'} ${name} | ${nowISO} | /status ${JSON.stringify(body)}`);
}

const C04 = '15 04 * * 1-6', C13 = '45 13 * * 1-5', C22 = '45 22 * * 1-5';

// Grenzfall N4a G1 (bisher Dispatch): Lauf vor 00:00 UTC, Watchdog Folgetag 04:15
await cronCase('R1 Do-Lauf 23:30 UTC, Fr 04:15 (N4a G1)', '2026-12-04T04:15:00Z', C04,
  { generated: '2026-12-03T23:30:00Z', last_trading_day: '2026-12-03' }, false, { expectRef: '2026-12-03' });
await cronCase('R2 letzter Lauf Do 06:21 (Mi-Daten), Fr 04:15', '2026-12-04T04:15:00Z', C04,
  { generated: '2026-12-03T06:21:22Z', last_trading_day: '2026-12-02' }, true, { expectRef: '2026-12-03' });
await cronCase('R3 Sa 04:15, Fr-Daten 03:28', '2026-12-05T04:15:00Z', C04,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-04' }, false, { expectRef: '2026-12-04' });
await cronCase('R4 So 04:15 (Cloudflare 1-6 = So–Fr), Fr-Daten', '2026-12-06T04:15:00Z', C04,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-04' }, false, { expectRef: '2026-12-04' });
await cronCase('R5 Mo 04:15, Fr-Daten vom Sa', '2026-12-07T04:15:00Z', C04,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-04' }, false, { expectRef: '2026-12-04' });
await cronCase('R6 Mo 13:45, Fr-Daten', '2026-12-07T13:45:00Z', C13,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-04' }, false, { expectRef: '2026-12-04' });
await cronCase('R8 So 13:45 (Cloudflare 1-5 = So–Do), Fr-Daten', '2026-12-06T13:45:00Z', C13,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-04' }, false, { expectRef: '2026-12-04' });
await cronCase('R7 Di 13:45, nur Fr-Daten (Mo fehlt)', '2026-12-08T13:45:00Z', C13,
  { generated: '2026-12-07T04:18:00Z', last_trading_day: '2026-12-04' }, true, { expectRef: '2026-12-07' });
// Feiertage
await cronCase('F1 Fr 27.11.2026 04:15 nach Thanksgiving, Mi-Daten', '2026-11-27T04:15:00Z', C04,
  { generated: '2026-11-26T04:18:00Z', last_trading_day: '2026-11-25' }, false, { expectRef: '2026-11-25' });
await cronCase('F2 Sa 02.01.2027 04:15 nach Neujahr, Daten 31.12.', '2027-01-02T04:15:00Z', C04,
  { generated: '2027-01-01T04:20:00Z', last_trading_day: '2026-12-31' }, false, { expectRef: '2026-12-31' });
await cronCase('F3 Di 19.01.2027 04:15 nach MLK, nur Do-Daten', '2027-01-19T04:15:00Z', C04,
  { generated: '2027-01-15T04:20:00Z', last_trading_day: '2027-01-14' }, true, { expectRef: '2027-01-15' });
await cronCase('F4 Di 18.01.2028 04:15 nach MLK 2028, Fr-Daten', '2028-01-18T04:15:00Z', C04,
  { generated: '2028-01-15T04:20:00Z', last_trading_day: '2028-01-14' }, false, { expectRef: '2028-01-14' });
await cronCase('F5 Mo 03.01.2028 04:15 (Neujahr Sa, nicht nachgeholt), Fr-Daten', '2028-01-03T04:15:00Z', C04,
  { generated: '2028-01-01T04:20:00Z', last_trading_day: '2027-12-31' }, false, { expectRef: '2027-12-31' });
// last_trading_day
// last_trading_day wird seit REVIEW-02 nicht ausgewertet (uiq-tracker #107):
await cronCase('L1 generated spät, last_trading_day hinkt → nur informativ', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08T22:10:00Z', last_trading_day: '2026-12-07' }, false, { expectRef: '2026-12-08' });
await cronCase('L2 last_trading_day fehlt (alter Stand), generated passt', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08T22:10:00Z' }, false, { expectRef: '2026-12-08' });
await cronCase('L3 last_trading_day passt, generated vor Sitzungsende', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08T20:00:00Z', last_trading_day: '2026-12-08' }, true, { expectRef: '2026-12-08' });
await cronCase('L4 Ersatzwert date.today() (Sa) → kein Dispatch-Kreislauf', '2026-12-06T04:15:00Z', C04,
  { generated: '2026-12-05T03:28:56Z', last_trading_day: '2026-12-05' }, false, { expectRef: '2026-12-04' });
await cronCase('L5 last_trading_day ungültig/null → ohne Einfluss', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08T22:10:00Z', last_trading_day: null }, false, { expectRef: '2026-12-08' });
// Auslesen nur aus dem meta-Block
await cronCase('M1 Köder-Feld "generated"/"last_trading_day" vor meta', '2026-12-09T04:15:00Z', C04,
  {}, true, { expectRef: '2026-12-08', raw: JSON.stringify({ schema: { documentation: { meta: 'x' } },
    other: { generated: '2099-01-01T00:00:00Z', last_trading_day: '2026-12-08' },
    meta: { generated: '2026-12-08T04:18:00Z', last_trading_day: '2026-12-07' } }) });
await cronCase('M2 String mit Klammern und "meta" im meta-Block', '2026-12-09T04:15:00Z', C04,
  {}, false, { expectRef: '2026-12-08', raw: JSON.stringify({ meta: { note: 'a } b { "meta": {', generated: '2026-12-08T22:10:00Z', last_trading_day: '2026-12-08' } }) });
await cronCase('M4 verschachteltes meta-Objekt mit generated vor Top-Level-meta', '2026-12-09T04:15:00Z', C04,
  {}, true, { expectRef: '2026-12-08', raw: JSON.stringify({ schema: { meta: { generated: '2099-01-01T00:00:00Z' } },
    meta: { generated: '2026-12-08T04:18:00Z' }, tickers: { A: { meta: { generated: '2099-01-01T00:00:00Z' } } } }) });
await cronCase('M5 nur verschachteltes meta, kein Top-Level-meta', '2026-12-09T04:15:00Z', C04,
  {}, true, { expectRef: '2026-12-08', raw: JSON.stringify({ schema: { meta: { generated: '2099-01-01T00:00:00Z' } }, market: {} }) });
await cronCase('M6 Top-Level-meta nach Array mit verschachteltem meta', '2026-12-09T04:15:00Z', C04,
  {}, false, { expectRef: '2026-12-08', raw: JSON.stringify({ list: [{ meta: { generated: '2000-01-01T00:00:00Z' } }, 'x\\"y'],
    meta: { generated: '2026-12-08T22:10:00Z' } }) });
await cronCase('M3 generated Format ungültig', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08 22:10', last_trading_day: '2026-12-08' }, true, { expectRef: '2026-12-08' });
// Grenze 21:30 UTC und Cron 22:45
await cronCase('G1 Di 21:29 UTC → Referenztag Mo', '2026-12-08T21:29:00Z', C22,
  { generated: '2026-12-08T04:18:00Z', last_trading_day: '2026-12-07' }, false, { expectRef: '2026-12-07' });
await cronCase('G2 Di 21:30 UTC → Referenztag Di', '2026-12-08T21:30:00Z', C22,
  { generated: '2026-12-08T04:18:00Z', last_trading_day: '2026-12-07' }, true, { expectRef: '2026-12-08' });
await cronCase('G3 Di 22:45, Lauf 22:10', '2026-12-08T22:45:00Z', C22,
  { generated: '2026-12-08T22:10:00Z', last_trading_day: '2026-12-08' }, false, { expectRef: '2026-12-08' });
// Fehlerfälle
await cronCase('E1 master_market_data fehlt', '2026-12-09T04:15:00Z', C04, null, true);
await cronCase('E2 generated fehlt', '2026-12-09T04:15:00Z', C04, { last_trading_day: '2026-12-08' }, true);
await cronCase('E3 KV-Lesefehler', '2026-12-09T04:15:00Z', C04,
  { generated: '2026-12-08T22:10:00Z', last_trading_day: '2026-12-08' }, true, { kvThrows: true });
// /status ohne Dispatch, Feiertagsgrenze
await statusCase('S1 /status frisch, kein Dispatch', '2026-12-09T04:15:00Z',
  { generated: '2026-12-08T22:10:00Z', last_trading_day: '2026-12-08' },
  (b) => b.isFresh === true && b.referenceDay === '2026-12-08' && b.holidayWarning === null && b.lastTradingDay === '2026-12-08');
await statusCase('S2 /status 2028 ohne Warnung', '2028-01-05T04:15:00Z',
  { generated: '2028-01-04T22:10:00Z', last_trading_day: '2028-01-04' },
  (b) => b.referenceDay === '2028-01-04' && b.holidayWarning === null);
await statusCase('S3 /status nach Gültigkeit der Feiertagsliste', '2029-01-09T04:15:00Z',
  { generated: '2029-01-08T22:10:00Z', last_trading_day: '2029-01-08' },
  (b) => b.referenceDay === '2029-01-08' && typeof b.holidayWarning === 'string');
// Optional: echter Archiv-Snapshot (gz) über SNAPSHOT=<pfad>, Prüfzeit SNAPSHOT_NOW
if (process.env.SNAPSHOT) {
  const { gunzipSync } = await import('node:zlib');
  const raw = gunzipSync(readFileSync(process.env.SNAPSHOT)).toString();
  setNow(process.env.SNAPSHOT_NOW || '2026-12-11T07:00:00Z'); calls.length = 0;
  const t0 = performance.now();
  const resp = await mod.fetch(new Request('https://watchdog.test/status'), envFor(raw), {});
  const ms = performance.now() - t0;
  const b = await resp.json();
  const ok = calls.length === 0 && b.isFresh === true;
  results.push(ok);
  out(`${ok ? 'ok  ' : 'FAIL'} SNAP echter Snapshot ${process.env.SNAPSHOT} (${raw.length} Zeichen, ${ms.toFixed(1)} ms) | /status ${JSON.stringify(b)}`);
}

const okN = results.filter(Boolean).length;
out(`\n${okN}/${results.length} wie erwartet; geprüfte Datei SHA-256 ${sha}; echte Netzaufrufe: 0 (fetch ersetzt)`);
process.exit(okN === results.length ? 0 : 1);
