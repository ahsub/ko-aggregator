// test_worker_degraded_status.mjs — ko-sync-worker v2.7: GET /public/degraded_status
// (Aufgabe uiq-public-auth, Entscheidung E1-a)
// Lauf: node tests/test_worker_degraded_status.mjs
//   Optional WORKER_PATH=<pfad> fuer die Gegenprobe gegen einen aelteren Worker-Stand.
// Kopiert den Worker temporaer als .mjs, keine Abhaengigkeiten.
import fs from 'fs'; import os from 'os'; import path from 'path'; import { pathToFileURL } from 'url';
import assert from 'assert';
const here = path.dirname(new URL(import.meta.url).pathname);
const src = process.env.WORKER_PATH || path.join(here, '..', 'workers', 'ko-sync-worker.js');
const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'w-')), 'worker.mjs');
fs.copyFileSync(src, tmp);
const worker = (await import(pathToFileURL(tmp).href)).default;

// Schema wie market_aggregator.py (Degraded-Fall), plus ein Fremdfeld, das NICHT
// durchgereicht werden darf.
const DEGRADED = { degraded: true, reason: 'yfinance_low_valid_pct', validPct: 0.412,
  validCount: 412, totalCount: 1000, detectedAt: '2026-12-05T03:41:00Z', internal_note: 'nicht ausliefern' };
const EXPECTED = { degraded: true, reason: 'yfinance_low_valid_pct', validPct: 0.412,
  validCount: 412, totalCount: 1000, detectedAt: '2026-12-05T03:41:00Z' };

let store = {};
const reads = []; const writes = [];
const kv = {
  get: async (k) => { reads.push(k); return store[k] ?? null; },
  put: async (k) => { writes.push(k); }, delete: async (k) => { writes.push(k); },
  list: async () => { reads.push('<list>'); return { keys: [] }; },
};
const env = { OWNER_TOKEN: 'own-token-xyz', STATIC_TOKEN: 'static-token-abc', KO_SYNC_KV: kv };
const call = (p, { tok, method = 'GET', headers = {} } = {}) => worker.fetch(new Request('https://w.test' + p,
  { method, headers: { ...headers, ...(tok ? { Authorization: 'Bearer ' + tok } : {}) } }), env);
const reset = (s) => { store = s; reads.length = 0; writes.length = 0; };

let fails = 0;
const t = async (n, f) => { try { await f(); console.log('OK  ', n); } catch (e) { fails++; console.log('FAIL', n, '-', e.message); } };

await t('ohne Bearer 401, kein KV-Zugriff', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status'); assert.equal(r.status, 401);
  assert.deepEqual(reads, []); });
await t('falscher Bearer 401, kein KV-Zugriff', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { tok: 'falsch' }); assert.equal(r.status, 401);
  assert.deepEqual(reads, []); });
await t('X-UIQ-Token statt Bearer 401', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { headers: { 'X-UIQ-Token': 'static-token-abc' } });
  assert.equal(r.status, 401); });
await t('STATIC_TOKEN 200, nur Schemafelder, nur fester Key gelesen, nichts geschrieben', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { tok: 'static-token-abc' }); assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), EXPECTED);
  assert.deepEqual(reads, ['degraded_status']); assert.deepEqual(writes, []);
  assert.equal(r.headers.get('Content-Type'), 'application/json'); });
await t('OWNER_TOKEN 200, gleicher Inhalt', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { tok: 'own-token-xyz' }); assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), EXPECTED); });
await t('Normalfall {"degraded": false} unveraendert', async () => {
  reset({ degraded_status: JSON.stringify({ degraded: false }) });
  const r = await call('/public/degraded_status', { tok: 'static-token-abc' }); assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { degraded: false }); });
await t('Key fehlt 404', async () => {
  reset({});
  const r = await call('/public/degraded_status', { tok: 'static-token-abc' }); assert.equal(r.status, 404);
  assert.deepEqual(reads, ['degraded_status']); });
await t('unlesbarer Inhalt 500, kein Rohinhalt im Body', async () => {
  reset({ degraded_status: 'kein json {' });
  const r = await call('/public/degraded_status', { tok: 'static-token-abc' }); assert.equal(r.status, 500);
  assert.ok(!(await r.text()).includes('kein json')); });
await t('KV-Ausnahme 500 mit festem Text, keine Ausnahme-Details', async () => {
  reset({});
  const savedGet = kv.get;
  kv.get = async () => { throw new Error('KV backend 10.0.0.7 namespace ns-abc timeout'); };
  try {
    const r = await call('/public/degraded_status', { tok: 'static-token-abc' });
    assert.equal(r.status, 500);
    const body = await r.text();
    assert.ok(!/10\.0\.0\.7|ns-abc|timeout|backend/.test(body), body);
    assert.deepEqual(JSON.parse(body), { error: 'degraded_status nicht verfügbar' });
  } finally { kv.get = savedGet; } });
await t('Array statt Objekt 500', async () => {
  reset({ degraded_status: '[1,2]' });
  assert.equal((await call('/public/degraded_status', { tok: 'static-token-abc' })).status, 500); });
await t('Pfadvariante /public/degraded_status/x ist keine Route (kein Lesen anderer Keys)', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED), 'degraded_status/x': '"geheim"' });
  const r = await call('/public/degraded_status/x', { tok: 'static-token-abc' });
  assert.notEqual(r.status, 200); assert.ok(!reads.includes('degraded_status/x')); });
await t('POST wird nicht als Schreibzugriff verarbeitet', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { tok: 'static-token-abc', method: 'POST' });
  assert.notEqual(r.status, 200); assert.deepEqual(writes, []); });
await t('OPTIONS nur Preflight 204, kein KV-Zugriff', async () => {
  reset({ degraded_status: JSON.stringify(DEGRADED) });
  const r = await call('/public/degraded_status', { method: 'OPTIONS' }); assert.equal(r.status, 204);
  assert.equal(await r.text(), ''); assert.deepEqual(reads, []); });

console.log(fails ? `${fails} Pruefung(en) fehlgeschlagen` : 'alle Pruefungen bestanden');
process.exit(fails ? 1 : 0);
