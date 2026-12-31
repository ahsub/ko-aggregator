#!/usr/bin/env bash
# archive_tr_backup.sh — TR-Backup ins private Repo ahsub/uiq-archive
# =====================================================================
# Version 1.0.2 (31.12.2026, Claude + Axel)
#
# v1.0.2: Neben dem Ed25519- auch den RSA-Hostschluessel von GitHub verankert
#   (Anlass: NSA/NIST 30.12.2026). Sonst unveraendert.
# v1.0.1 (01.12.2026; Review ChatGPT 01.12.2026 umgesetzt)
# v1.0.1: Eindeutiger Status fuer den Workflow ueber $GITHUB_OUTPUT:
#   archived=true   vollstaendiges Paar (gz + meta) archiviert oder bereits
#                   unveraendert in uiq-archive vorhanden -> erst DANN darf
#                   backups/tr_backup_latest.json oeffentlich entfernt werden
#   archived=false  heute nicht faellig (BACKUP_DUE=false, keine gz-Datei)
#   (unbelegt)      bei jedem Fehler (Exit 1) — im Workflow nie 'true'
# Eingabe BACKUP_DUE (= steps.<tr_backup>.outputs.due):
#   true   + keine gz-Datei  -> Exit 1 (Erzeugung gescheitert, kein
#                               vorgetaeuschter Erfolg)
#   false  + keine gz-Datei  -> Exit 0, archived=false (heute nicht faellig)
#   leer   + keine gz-Datei  -> Exit 1 (Status von tr_backup.py unbekannt)
#   gz-Datei vorhanden       -> wird archiviert, unabhaengig von BACKUP_DUE
#
# Aufgerufen von market-aggregator.yml (v1.8) und tr-backup-saturday.yml
# (v1.1) direkt nach tr_backup.py. Ersetzt den bisherigen Commit von
# backups/tr_backup_latest.json ins OEFFENTLICHE Repo (gescheitert am
# 28.11.2026 an der 100-MiB-Grenze, GH001).
#
# Ablauf:
#   1. Sucht backups/tr_backup_*.json.gz mit zugehoeriger *.meta.json
#      (beides von tr_backup.py v1.2). Keine Dateien -> nichts faellig, Exit 0.
#   2. Prueft jede gz-Datei vor dem Upload erneut: SHA-256 der gz-Datei und
#      SHA-256/Groesse des dekomprimierten Inhalts muessen den Metadaten
#      entsprechen. Abweichung -> Exit 1, kein Upload.
#   3. Groessenschutz: gz-Datei > 95 MB -> Exit 1 (GitHub-Grenze 100 MiB).
#   4. Legt gz + meta unter backups/tr/ in uiq-archive ab (blob-loser Klon,
#      Plumbing-Commit wie der Snapshot-Schritt v1.6). Vorhandene Dateien
#      werden nie ueberschrieben; gleicher Name mit anderem Inhalt -> Exit 1.
#   5. Ein zweiter Versuch mit frischem Klon, falls der Push abgewiesen wird.
#   6. Nach dem Push: refs/heads/main im Archiv muss auf den eigenen Commit
#      zeigen und die Blob-IDs muessen den lokal berechneten entsprechen,
#      sonst Exit 1.
#
# Lokale Tests: ARCHIVE_URL=<lokales bare Repo> SKIP_SSH=1 bash archive_tr_backup.sh
# Das unkomprimierte backups/tr_backup_latest.json bleibt auf dem Runner und
# wird von diesem Skript nicht angefasst.

set -euo pipefail
shopt -s nullglob

ARCHIVE_URL="${ARCHIVE_URL:-git@github.com:ahsub/uiq-archive.git}"
DEST_DIR="backups/tr"
MAX_GZ_BYTES="${MAX_GZ_BYTES:-95000000}"  # per Env nur fuer Tests ueberschreibbar

set_archived() {
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    echo "archived=$1" >> "$GITHUB_OUTPUT"
  fi
  echo "Status: archived=$1"
}
# archived wird je Lauf genau einmal gesetzt. Bei Abbruch (Exit != 0) bleibt
# der Output unbelegt; im Workflow ist ein fehlender Wert nicht 'true'.

gzs=(backups/tr_backup_*.json.gz)
if [ ${#gzs[@]} -eq 0 ]; then
  case "${BACKUP_DUE:-}" in
    false)
      echo "Kein TR-Backup faellig — nichts zu archivieren."
      set_archived false
      exit 0 ;;
    true)
      echo "::error::TR-Backup war faellig, aber unter backups/ liegt keine gz-Datei — Erzeugung (tr_backup.py) gescheitert"
      exit 1 ;;
    *)
      echo "::error::Keine gz-Datei und kein Faelligkeitsstatus von tr_backup.py (BACKUP_DUE leer) — Zustand unklar, keine Archivierung bestaetigt"
      exit 1 ;;
  esac
fi

# --- 1./2./3. Vorpruefung aller Dateien, bevor irgendetwas hochgeladen wird ---
pairs=()
for gz in "${gzs[@]}"; do
  meta="${gz%.json.gz}.meta.json"
  if [ ! -f "$meta" ]; then
    echo "::error::Metadaten fehlen fuer $gz (erwartet $meta)"
    exit 1
  fi
  read -r exp_gz_sha exp_json_sha exp_json_bytes exp_gz_name < <(python3 -I - "$meta" <<'PY'
import json, sys
m = json.load(open(sys.argv[1], encoding="utf-8"))
print(m["gz_sha256"], m["json_sha256"], m["json_bytes"], m["gz_name"])
PY
)
  if [ "$exp_gz_name" != "$(basename "$gz")" ]; then
    echo "::error::$meta beschreibt $exp_gz_name, nicht $(basename "$gz")"
    exit 1
  fi
  gz_bytes=$(stat -c %s "$gz")
  if [ "$gz_bytes" -gt "$MAX_GZ_BYTES" ]; then
    echo "::error::$gz ist $gz_bytes Bytes gross (> $MAX_GZ_BYTES) — GitHub-Grenze 100 MiB, Ablage muss neu geregelt werden"
    exit 1
  fi
  act_gz_sha=$(sha256sum "$gz" | cut -d' ' -f1)
  if [ "$act_gz_sha" != "$exp_gz_sha" ]; then
    echo "::error::SHA-256 von $gz weicht von den Metadaten ab ($act_gz_sha statt $exp_gz_sha)"
    exit 1
  fi
  act_json_sha=$(gzip -dc "$gz" | sha256sum | cut -d' ' -f1)
  act_json_bytes=$(gzip -dc "$gz" | wc -c)
  if [ "$act_json_sha" != "$exp_json_sha" ] || [ "$act_json_bytes" != "$exp_json_bytes" ]; then
    echo "::error::Dekomprimierter Inhalt von $gz weicht vom Original ab ($act_json_sha/$act_json_bytes statt $exp_json_sha/$exp_json_bytes)"
    exit 1
  fi
  echo "Vorpruefung OK: $(basename "$gz") — gz $gz_bytes B, Original $act_json_bytes B, SHA-256 Original $act_json_sha"
  pairs+=("$gz" "$meta")
done

# --- SSH (wie Snapshot-Schritt v1.6) ---
if [ "${SKIP_SSH:-0}" != "1" ]; then
  if [ -z "${ARCHIVE_DEPLOY_KEY:-}" ]; then
    echo "::error::Secret ARCHIVE_DEPLOY_KEY fehlt oder ist leer"
    exit 1
  fi
  keyfile="$RUNNER_TEMP/archive_key_tr"
  trap 'rm -f "$keyfile"' EXIT
  printf '%s\n' "$ARCHIVE_DEPLOY_KEY" > "$keyfile"
  chmod 600 "$keyfile"
  # GitHub-Hostschluessel fest verankert (docs.github.com, "GitHub's SSH key
  # fingerprints", Ed25519 SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU)
  # Zusaetzlich der RSA-Hostschluessel (3072 Bit, SHA256:uNiVztksCsDhcc0u9e8BujQXVUpKZIDTMczCvj3tD2s):
  # Rueckfall, falls GitHub Ed25519 abstellt. Der ECDSA-Schluessel (P-256) fehlt bewusst.
  {
    echo "github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"
    echo "github.com ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQCj7ndNxQowgcQnjshcLrqPEiiphnt+VTTvDP6mHBL9j1aNUkY4Ue1gvwnGLVlOhGeYrnZaMgRK6+PKCUXaDbC7qtbW8gIkhL7aGCsOr/C56SJMy/BCZfxd1nWzAOxSDPgVsmerOBYfNqltV9/hWCqBywINIR+5dIg6JTJ72pcEpEjcYgXkE2YEFXV1JHnsKgbLWNlhScqb2UmyRkQyytRLtL+38TGxkxCflmO+5Z8CSSNY7GidjMIZ7Q4zMjA2n1nGrlTDkzwDCsw+wqFPGQA179cnfGWOWRVruj16z6XyvxvjJwbz0wQZ75XK5tKSb7FNyeIEs4TT4jk+S4dhPeAUC5y+bDYirYgM4GC7uEnztnZyaVWQ7B381AK4Qdrwt51ZqExKbQpTUNn+EjqoTwvqNj4kqx5QUCI0ThS/YkOxJCXmPUWZbhjpCg56i+2aB6CmK2JGhn57K5mj0MNdBXA4/WnwH6XoPWJzK5Nyu2zB3nAZp+S5hpQs+p1vN1/wsjk="
  } > "$RUNNER_TEMP/archive_known_hosts_tr"
  export GIT_SSH_COMMAND="ssh -i $keyfile -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$RUNNER_TEMP/archive_known_hosts_tr"
fi

if ! git ls-remote "$ARCHIVE_URL" HEAD >/dev/null; then
  echo "::error::Kein Zugriff auf uiq-archive - Deploy Key passt nicht zum Secret ARCHIVE_DEPLOY_KEY, fehlt in uiq-archive oder GitHub nicht erreichbar"
  exit 1
fi

TMP_BASE="${RUNNER_TEMP:-$(mktemp -d)}"

archive_once() {
  # Hinweis: set -e wirkt in einer per "||" aufgerufenen Funktion NICHT —
  # deshalb jeder kritische Befehl mit explizitem "|| return 1".
  local arch="$TMP_BASE/uiq-archive-tr"
  local src_root
  src_root="$(pwd)"
  rm -rf "$arch"
  git clone -q --depth 1 --filter=blob:none --no-checkout "$ARCHIVE_URL" "$arch" || return 1
  git -C "$arch" read-tree HEAD || return 1
  added=()
  expected=()
  local i
  for ((i = 0; i < ${#pairs[@]}; i++)); do
    local f="${pairs[$i]}"
    local name
    name="$DEST_DIR/$(basename "$f")"
    local blob
    blob=$(git -C "$arch" hash-object -w -- "$src_root/$f") || return 1
    local existing
    existing=$(git -C "$arch" ls-files -s -- "$name" | awk '{print $2}')
    if [ -n "$existing" ]; then
      if [ "$existing" = "$blob" ]; then
        continue
      fi
      echo "::error::$name existiert in uiq-archive bereits mit anderem Inhalt ($existing statt $blob) — nicht ueberschrieben"
      return 2
    fi
    git -C "$arch" update-index --add --cacheinfo "100644,$blob,$name" || return 1
    added+=("$(basename "$f")")
    expected+=("$name=$blob")
  done
  if [ ${#added[@]} -eq 0 ]; then
    echo "Archiv bereits aktuell — TR-Backup liegt schon unveraendert in uiq-archive"
    return 0
  fi
  local tree commit
  tree=$(git -C "$arch" write-tree --missing-ok) || return 1
  commit=$(git -C "$arch" -c user.name="uiq-nightly" -c user.email="actions@users.noreply.github.com" \
    commit-tree "$tree" -p HEAD -m "tr-backup: ${added[*]} (ko-aggregator ${GITHUB_WORKFLOW:-lokal} run ${GITHUB_RUN_NUMBER:-lokal})") || return 1
  git -C "$arch" push -q origin "$commit:refs/heads/main" || return 1

  # --- 6. Nachkontrolle gegen das Remote ---
  local remote_head
  remote_head=$(git ls-remote "$ARCHIVE_URL" refs/heads/main | cut -f1) || return 1
  if [ "$remote_head" != "$commit" ]; then
    echo "::error::uiq-archive main zeigt nach dem Push auf $remote_head statt auf $commit"
    return 2
  fi
  local e path want got
  for e in "${expected[@]}"; do
    path="${e%%=*}"; want="${e#*=}"
    got=$(git -C "$arch" ls-tree "$commit" -- "$path" | awk '{print $3}')
    if [ "$got" != "$want" ]; then
      echo "::error::$path im Archiv-Commit hat Blob $got statt $want"
      return 2
    fi
  done
  echo "OK archiviert in uiq-archive: ${added[*]} (Commit ${commit:0:7}, Pfad $DEST_DIR/)"
  return 0
}

rc=0
archive_once || rc=$?
if [ "$rc" -eq 1 ]; then
  echo "::warning::Erster Archiv-Versuch fehlgeschlagen — zweiter Versuch mit frischem Klon"
  sleep 5
  rc=0
  archive_once || rc=$?
fi
if [ "$rc" -ne 0 ]; then
  echo "::error::TR-Backup NICHT in uiq-archive abgelegt (rc=$rc). Die Dateien liegen nur auf diesem Runner."
  exit 1
fi
set_archived true
