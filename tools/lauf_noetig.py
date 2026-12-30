"""Zweitlauf-Schutz (uiq-tracker #144, #184; ENTWURF, nicht freigegeben).

Erster Schritt jedes Laufs von market-aggregator.yml. Ein Lauf ist NICHT nötig, wenn der Stand in
Cloudflare KV (`master_market_data`.meta) bereits
  1. nach Sitzungsende des Referenz-Handelstags R erzeugt wurde (Regel wie ko-watchdog.js),
  2. R als letzten Handelstag trägt und
  3. vollständig ist: D26-Diagnose vorhanden, SPY vollständig, höchstens 1 % der US-Titel ohne
     Schlusskurs, keine Kennzeichen.
Ein belasteter Stand darf also durch einen späteren Lauf ersetzt werden, ein guter nicht.
Die `concurrency`-Gruppe lässt Läufe nur nacheinander zu; während dieser Lauf arbeitet, schreibt
kein anderer Lauf dieses Workflows. Deshalb genügt eine Prüfung am Anfang.

Ausgabe (GITHUB_OUTPUT `noetig`): true | false. Jeder Zweifel und jeder Fehler ergibt true
(Verhalten wie ohne diese Prüfung). Liest nur; schreibt nichts in KV. Exit-Code immer 0.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kursbereitschaft import SCHLUSSGRENZE_UTC, referenztag  # noqa: E402

GRENZE_US_PROZENT = 1.0
ZEIT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def _zahl(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def beurteilen(master, jetzt):
    """(noetig, grund). Nur wenn alle Bedingungen positiv belegt sind, ist kein Lauf nötig."""
    meta = master.get("meta") if isinstance(master, dict) else None
    if not isinstance(meta, dict):
        return True, "meta fehlt"
    r = referenztag(jetzt)
    gen = meta.get("generated")
    if not isinstance(gen, str) or not ZEIT.fullmatch(gen):
        return True, "generated ungueltig"
    if gen > jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"):
        return True, "generated in der Zukunft"
    if gen < f"{r}T{SCHLUSSGRENZE_UTC}:00Z":
        return True, "Stand aelter als R"
    if meta.get("last_trading_day") != r:
        return True, "letzter Handelstag ungleich R"
    di = meta.get("data_integrity")
    lr = di.get("lastRowIncomplete") if isinstance(di, dict) else None
    us = lr.get("us") if isinstance(lr, dict) else None
    if not isinstance(us, dict) or di.get("flags") != [] or di.get("error"):
        return True, "D26-Diagnose fehlt oder auffaellig"
    if lr.get("spy") is not False:
        return True, "SPY unvollstaendig oder unbekannt"
    if not _zahl(us.get("sharePct")) or not _zahl(us.get("of")) or us["of"] < 100:
        return True, "US-Anteil unbekannt"
    if us["sharePct"] > GRENZE_US_PROZENT:
        return True, "US-Kurse unvollstaendig"
    return False, "vollstaendiger Stand fuer R vorhanden"


def kv_lesen():
    konto, token, ns = (os.environ[k] for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN", "CF_KV_NS_ID"))
    url = (f"https://api.cloudflare.com/client/v4/accounts/{konto}/storage/kv/namespaces/{ns}"
           "/values/master_market_data")
    anfrage = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(anfrage, timeout=30) as a:
        return json.load(a)


def main(lesen=kv_lesen, jetzt=None):
    noetig, grund = True, "unbekannt"
    try:
        if os.environ.get("KURSBEREITSCHAFT", "").strip().lower() != "true":
            grund = "Schalter aus"
        elif os.environ.get("ERZWINGEN", "").strip().lower() == "true":
            grund = "erzwungen"
        else:
            noetig, grund = beurteilen(lesen(), jetzt or datetime.now(timezone.utc))
    except Exception as e:   # nur die Fehlerart: Meldungen koennten Kennungen enthalten
        noetig, grund = True, f"Fehler {type(e).__name__}"
    print(f"[LAUFPRUEFUNG] noetig={str(noetig).lower()} grund={grund}")
    pfad = os.environ.get("GITHUB_OUTPUT")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"noetig={str(noetig).lower()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
