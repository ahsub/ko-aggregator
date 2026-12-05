// test_worker_sync_auth.mjs — ko-sync-worker v2.6: Freigabeliste für /sync/* (Aufgabe ko-sync-auth)
// Regel: /sync/* nur mit einem Token, dessen SHA-256 im Secret SYNC_TOKEN_SHA256 steht.
//        Ohne Freigabeliste: 503 (fail-closed). Fremdes Token: 401, kein KV-Zugriff.
// Lauf: node tests/test_worker_sync_auth.mjs   (kopiert den Worker temporär als .mjs, keine Abhängigkeiten)
// Optional: WORKER_PATH=<Pfad> um eine andere Worker-Datei zu prüfen (Negativkontrolle gegen v2.5).
import fs from 'fs'; import os from 'os'; import path from 'path'; import { pathToFileURL } from 'url';
import assert from 'assert';
import { createHash } from 'crypto';

const here = path.dirname(new URL(import.meta.url).pathname);
const src = process.env.WORKER_PATH || path.join(here, '..', 'workers', 'ko-sync-worker.js');
const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'w-')), 'worker.mjs');
fs.copyFileSync(src, tmp);
const worker = (await import(pathToFileURL(tmp).href)).default;

const sha = (t) => createHash('sha256').update(t).digest('hex');
const GOOD = 'Test_Token_Allowed_0123456789abc';   // 32 Zeichen, nur Testwert
const OTHER = 'Test_Token_Fremd_0123456789abcde';  // 32 Zeichen, nicht freigegeben

function makeKV() {
  const store = new Map();
  const ops = [];
  return {
    store, ops,
    async getWithMetadata(k, opts) { ops.push(['get', k]); const v = store.get(k); if (!v) return { value: null, metadata: null }; return { value: opts?.type === 'json' ? JSON.parse(v.value) : v.value, metadata: v.metadata }; },
    async put(k, value, opts) { ops.push(['put', k]); store.set(k, { value, metadata: opts?.metadata }); },
    async delete(k) { ops.push(['delete', k]); store.delete(k); },
    async get(k) { ops.push(['get', k]); return store.get(k)?.value ?? null; },
  };
}

const BASE = 'https://ko-sync.example.test';
const req = (method, p, token, body) => new Request(BASE + p, {
  method,
  headers: { ...(token ? { 'X-UIQ-Token': token } : {}), 'Content-Type': 'application/json' },
  body: body ? JSON.stringify(body) : undefined,
});

let failures = 0;
async function check(name, fn) {
  try { await fn(); console.log('OK  ', name); }
  catch (e) { failures++; console.log('FAIL', name, '-', e.message); }
}

await check('ohne Freigabeliste: /sync/status -> 503, kein KV-Zugriff', async () => {
  const kv = makeKV();
  const r = await worker.fetch(req('GET', '/sync/status', GOOD), { KO_SYNC_KV: kv });
  assert.strictEqual(r.status, 503);
  assert.strictEqual((await r.json()).code, 'SYNC_NOT_CONFIGURED');
  assert.strictEqual(kv.ops.length, 0);
});

await check('leere bzw. ungültige Freigabeliste wird wie fehlende behandelt -> 503', async () => {
  const kv = makeKV();
  const r = await worker.fetch(req('GET', '/sync/status', GOOD), { KO_SYNC_KV: kv, SYNC_TOKEN_SHA256: ' , kein-hash ' });
  assert.strictEqual(r.status, 503);
  assert.strictEqual(kv.ops.length, 0);
});

// Hash über das kleingeschriebene Token (kanonische Form, passend zum KV-Prefix)
const env = () => ({ KO_SYNC_KV: makeKV(), SYNC_TOKEN_SHA256: ` ${sha(GOOD.toLowerCase()).toUpperCase()} , ${'0'.repeat(64)} ` });

for (const [method, p, body] of [['GET', '/sync/status'], ['GET', '/sync/watchlist'], ['POST', '/sync/watchlist', { data: [1] }], ['DELETE', '/sync/all']]) {
  await check(`fremdes Token: ${method} ${p} -> 401, kein KV-Zugriff`, async () => {
    const e = env();
    const r = await worker.fetch(req(method, p, OTHER, body), e);
    assert.strictEqual(r.status, 401);
    assert.strictEqual((await r.json()).code, 'TOKEN_NOT_ALLOWED');
    assert.strictEqual(e.KO_SYNC_KV.ops.length, 0);
  });
}

await check('freigegebenes Token (Hash in Großbuchstaben hinterlegt): POST und GET funktionieren', async () => {
  const e = env();
  const w = await worker.fetch(req('POST', '/sync/watchlist', GOOD, { data: ['AAA'] }), e);
  assert.strictEqual(w.status, 200);
  assert.ok(e.KO_SYNC_KV.store.has(GOOD.toLowerCase() + ':watchlist'), 'KV-Schlüssel {token}:{key} unverändert');
  const g = await worker.fetch(req('GET', '/sync/watchlist', GOOD), e);
  assert.strictEqual(g.status, 200);
  assert.deepStrictEqual((await g.json()).data, ['AAA']);
});

await check('freigegebenes Token: DELETE /sync/all löscht nur eigene Schlüssel', async () => {
  const e = env();
  e.KO_SYNC_KV.store.set(OTHER.toLowerCase() + ':watchlist', { value: '["X"]' });
  await worker.fetch(req('POST', '/sync/watchlist', GOOD, { data: ['AAA'] }), e);
  const d = await worker.fetch(req('DELETE', '/sync/all', GOOD), e);
  assert.strictEqual(d.status, 200);
  assert.ok(!e.KO_SYNC_KV.store.has(GOOD.toLowerCase() + ':watchlist'));
  assert.ok(e.KO_SYNC_KV.store.has(OTHER.toLowerCase() + ':watchlist'), 'fremde Daten unberührt');
});

await check('andere Schreibweise desselben Tokens: zugelassen, gleicher Namensraum wie bisher', async () => {
  const e = env();
  await worker.fetch(req('POST', '/sync/watchlist', GOOD, { data: ['AAA'] }), e);
  const g = await worker.fetch(req('GET', '/sync/watchlist', GOOD.toUpperCase()), e);
  assert.strictEqual(g.status, 200);
  assert.deepStrictEqual((await g.json()).data, ['AAA']);
});

await check('Hash über die exakte (gemischte) Schreibweise wird nicht akzeptiert -> 503 bzw. 401', async () => {
  const e = { KO_SYNC_KV: makeKV(), SYNC_TOKEN_SHA256: sha(GOOD) };
  const r = await worker.fetch(req('GET', '/sync/status', GOOD), e);
  assert.strictEqual(r.status, 401);
  assert.strictEqual(e.KO_SYNC_KV.ops.length, 0);
});

await check('ohne Token weiterhin 401 NO_TOKEN', async () => {
  const r = await worker.fetch(req('GET', '/sync/status'), env());
  assert.strictEqual(r.status, 401);
  assert.strictEqual((await r.json()).code, 'NO_TOKEN');
});

await check('ungültiges Format weiterhin 400 INVALID_TOKEN (vor Hash-Prüfung)', async () => {
  const r = await worker.fetch(req('GET', '/sync/status', 'ab'), env());
  assert.strictEqual(r.status, 400);
  assert.strictEqual((await r.json()).code, 'INVALID_TOKEN');
});

await check('OPTIONS (CORS-Preflight) unverändert 204', async () => {
  const r = await worker.fetch(new Request(BASE + '/sync/status', { method: 'OPTIONS' }), env());
  assert.strictEqual(r.status, 204);
});

if (failures) { console.log(`\n${failures} Prüfung(en) fehlgeschlagen`); process.exit(1); }
console.log('\nAlle Prüfungen bestanden');
