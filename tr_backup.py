#!/usr/bin/env python3
"""
UIQ Track-Record-Backup (RUNBOOK §7.3)
=======================================
Version 1.2.1 (01.12.2026)

Exportiert alle tr:*, market:*, fin:*-Keys aus Cloudflare KV nach backups/tr_backup_latest.json.
Die tr:*- und fin:*-Keys sind nicht regenerierbare Daten des Systems
(Track Record + Russell3000-Fundamentals = kommerzielles Kernasset) — dieses Script ist die Versicherung.

Läuft im Nachtlauf-Workflow, aktiv nur samstags (UTC) oder mit
TR_BACKUP_FORCE=1.

CHANGELOG
v1.2.1 (01.12.2026, Review ChatGPT vom 01.12.2026 umgesetzt):
    (a) Schreibt den Status fuer den Workflow nach $GITHUB_OUTPUT:
        due=true|false (sofort nach dem Faelligkeits-Check) und
        ok=true|false (am Ende). Der Archiv-Schritt erkennt daran, ob ein
        fehlendes gz "nicht faellig" oder "Erzeugung gescheitert" bedeutet.
    (b) gz- und Metadaten-Datei werden exklusiv angelegt (Modus "x"):
        existiert der sekundengenaue Dateiname bereits, bricht das Script
        ab statt zu ueberschreiben.
v1.2 (01.12.2026, Claude + Axel, Review ChatGPT ausstehend):
    Anlass (belegt): Lauf #403 und TR-Backup (Samstag) #11 vom 28.11.2026
    scheiterten im Commit-Schritt mit "GH001: Large files detected" —
    backups/tr_backup_latest.json hatte die GitHub-Dateigrenze von 100 MiB
    ueberschritten (21.11.: 104,7 MB, Wachstum ca. 6,6 MB/Woche). Das Backup
    vom 28.11. ging dadurch verloren.
    Aenderungen:
    (1) Das JSON wird UNVERAENDERT wie bisher erzeugt (gleicher json.dump-Aufruf,
        gleiche Struktur, gleicher Pfad backups/tr_backup_latest.json). Diese
        Datei wird nicht mehr ins oeffentliche Repo committet.
    (2) NEU: verlustfreie gzip-Kopie backups/tr_backup_<STAMP>.json.gz
        (deterministisch: Level 9, mtime=0, ohne Dateinamen im Header) plus
        Metadaten backups/tr_backup_<STAMP>.meta.json mit SHA-256 und Groesse
        des UNKOMPRIMIERTEN Originals und der gz-Datei. STAMP = Exportzeitpunkt
        (UTC, YYYY-MM-DDTHHMMSSZ) -> eindeutige Dateinamen.
    (3) NEU: Selbstpruefung vor dem Schreiben der Metadaten: gz wird
        dekomprimiert und byte-weise per SHA-256 gegen das Original geprueft.
    (4) Fehlerphilosophie geaendert: Ist ein Backup faellig (Samstag UTC oder
        TR_BACKUP_FORCE=1) und scheitert es, endet das Script mit Exit 1 statt
        still mit Exit 0. Der Workflow-Schritt wird rot; die nachfolgenden
        Schritte laufen wegen if: always() weiter. Nicht faellig -> Exit 0 wie
        bisher. Teilweise fehlgeschlagene Keys (failedKeys) bleiben eine
        Warnung (unveraendert).
    Die Ablage im privaten Repo ahsub/uiq-archive uebernimmt
    archive_tr_backup.sh (eigener Workflow-Schritt).
v1.1 (05.08.2026): market:*- und fin:*-Prefixe ergaenzt.
"""

import os
import sys
import json
import gzip
import shutil
import hashlib
import requests
from datetime import datetime, timezone

GZ_LEVEL = 9


def _gh_output(name, value):
    """Status fuer nachfolgende Workflow-Schritte (steps.<id>.outputs.<name>)."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_gunzip(path):
    h = hashlib.sha256()
    n = 0
    with gzip.open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def write_compressed_copy(json_path, now, key_count, failed_count, out_dir="backups"):
    """Erzeugt gz-Kopie + Metadaten und prueft die Byte-Identitaet.
    Gibt den Pfad der Metadaten-Datei zurueck; wirft RuntimeError bei Abweichung."""
    stamp = now.strftime("%Y-%m-%dT%H%M%SZ")
    gz_path = os.path.join(out_dir, f"tr_backup_{stamp}.json.gz")
    meta_path = os.path.join(out_dir, f"tr_backup_{stamp}.meta.json")

    json_sha = _sha256_file(json_path)
    json_bytes = os.path.getsize(json_path)

    # exklusiv anlegen: vorhandene Datei gleichen Namens wird nie ueberschrieben
    with open(json_path, "rb") as src, open(gz_path, "xb") as raw:
        with gzip.GzipFile(filename="", mode="wb", compresslevel=GZ_LEVEL,
                           fileobj=raw, mtime=0) as gz:
            shutil.copyfileobj(src, gz, 1 << 20)

    check_sha, check_bytes = _sha256_gunzip(gz_path)
    if check_sha != json_sha or check_bytes != json_bytes:
        os.remove(gz_path)
        raise RuntimeError(
            f"Selbstpruefung fehlgeschlagen: dekomprimiert {check_sha[:16]}/{check_bytes} B "
            f"statt {json_sha[:16]}/{json_bytes} B")

    meta = {
        "schema": 1,
        "exported": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "json_name": f"tr_backup_{stamp}.json",
        "json_sha256": json_sha,
        "json_bytes": json_bytes,
        "gz_name": os.path.basename(gz_path),
        "gz_sha256": _sha256_file(gz_path),
        "gz_bytes": os.path.getsize(gz_path),
        "gz_level": GZ_LEVEL,
        "keyCount": key_count,
        "failedKeyCount": failed_count,
        "github_run_id": os.environ.get("GITHUB_RUN_ID"),
        "github_run_number": os.environ.get("GITHUB_RUN_NUMBER"),
        "github_workflow": os.environ.get("GITHUB_WORKFLOW"),
        "tr_backup_version": "1.2.1",
    }
    with open(meta_path, "x", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return meta_path, meta


def main():
    now = datetime.now(timezone.utc)
    if now.isoweekday() != 6 and os.environ.get("TR_BACKUP_FORCE") != "1":
        _gh_output("due", "false")
        _gh_output("ok", "true")
        print(f"[TR-BACKUP] {now.strftime('%A')} — Backup läuft nur samstags, übersprungen.")
        return 0
    _gh_output("due", "true")
    rc = _run_backup(now)
    _gh_output("ok", "true" if rc == 0 else "false")
    return rc


def _run_backup(now):

    acc = os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CF_API_TOKEN")
    ns  = os.environ.get("CF_KV_NS_ID")
    if not all([acc, tok, ns]):
        print("::error::[TR-BACKUP] CF-Credentials fehlen — faelliges Backup nicht moeglich.")
        return 1

    base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces/{ns}"
    hdr  = {"Authorization": f"Bearer {tok}"}

    try:
        # 1) Alle tr:*- und market:*-Keys auflisten (Cursor-Pagination)
        # Kein URL-Encoding: rohe Doppelpunkte funktionieren, die tr:*-Keys
        # werden so seit Wochen erfolgreich gelistet und gesichert.
        all_keys = []
        for prefix in ("tr:", "market:", "fin:"):
            keys, cursor = [], None
            while True:
                url = f"{base}/keys?prefix={prefix}&limit=1000"
                if cursor:
                    url += f"&cursor={cursor}"
                r = requests.get(url, headers=hdr, timeout=30).json()
                keys += [k["name"] for k in r.get("result", [])]
                cursor = (r.get("result_info") or {}).get("cursor")
                if not cursor:
                    break
            all_keys.extend(keys)

        if not all_keys:
            print("::error::[TR-BACKUP] Keine tr:*-, market:*- oder fin:*-Keys gelistet — faelliges Backup leer.")
            return 1

        # 2) Werte holen
        data, failed = {}, []
        for k in all_keys:
            rr = requests.get(f"{base}/values/{k}", headers=hdr, timeout=30)
            if rr.status_code == 200:
                try:
                    data[k] = rr.json()
                except ValueError:
                    data[k] = rr.text
            else:
                failed.append(k)

        # 3) Schreiben (Inhalt und Format unveraendert gegenueber v1.1)
        os.makedirs("backups", exist_ok=True)
        mkt_keys_found = [k for k in data if k.startswith('market')]
        out = {"exported": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "keyCount": len(data), "failedKeys": failed,
               "_diag_market_keys": mkt_keys_found,
               "_diag_all_prefixes": list({k.split(':')[0]+'-' if ':' in k else k.split('-')[0]+'-' for k in data}),
               "keys": data}
        with open("backups/tr_backup_latest.json", "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        size_kb = os.path.getsize("backups/tr_backup_latest.json") / 1024
        mkt_keys = [k for k in data if k.startswith('market')]
        fin_keys = [k for k in data if k.startswith('fin:')]
        fin_shards = [k for k in fin_keys if 'shard' in k]
        print(f"[TR-BACKUP] ✅ {len(data)} Keys exportiert ({size_kb:.0f} KB)"
              + (f" | ⚠ {len(failed)} fehlgeschlagen: {failed[:5]}" if failed else "")
              + f" | market-* Keys: {len(mkt_keys)}"
              + f" | fin:* Keys: {len(fin_keys)} (Shards: {fin_shards})")

        # 4) NEU v1.2: verlustfreie gz-Kopie + Metadaten, Byte-Identitaet geprueft
        meta_path, meta = write_compressed_copy(
            "backups/tr_backup_latest.json", now, len(data), len(failed))
        print(f"[TR-BACKUP] ✅ gz-Kopie geprueft: {meta['gz_name']} "
              f"({meta['gz_bytes']/1e6:.2f} MB, Original {meta['json_bytes']/1e6:.2f} MB, "
              f"SHA-256 Original {meta['json_sha256']})")
    except Exception as e:
        print(f"::error::[TR-BACKUP] Faelliges Backup fehlgeschlagen: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
