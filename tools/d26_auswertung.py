"""Auswertung eines Laufpaars der D26-Schattenmessung nach Auswertungsplan C1c, Fassung 4.

Liest zwei Jobprotokolle von tools/d26_schatten.py (Nachtlauf und späterer Lauf zum Handelstag R) und
gibt Z1, Z2 und D je Quelle aus. Kein Netzzugriff, keine Titel, keine Kurse. Kein Ergebnis gibt C2 frei.

Aufruf: python tools/d26_auswertung.py <R JJJJ-MM-TT> <Nachtprotokoll> <späteres Protokoll> [--v0-gleich]
  --v0-gleich nur setzen, wenn die Gleichheit der Stichprobe beider Läufe gesondert nachgewiesen ist.

Voraussetzungen:
  V0  Stichprobe beider Läufe gleich (Nachweis außerhalb dieses Skripts)
  V1  Nachtseite: alle Kurszeilen mit Datum R, alle Preise gültig und nach Handelsschluss von R
  V2  spätere Seite: für R alle Schlusskurse gültig, keine Doppelzeile
  V3  alle Werte beider Seiten höchstens 0,004 % neben ihrem Cent-Wert
  V4  Preise und Zeiten beider Läufe gleich
  V5  beide Läufe: Schema 3, Status ok, alle Pflichtfelder vorhanden, gültig und widerspruchsfrei;
      der spätere Lauf beginnt nach dem Nachtlauf. Widerspruchsfrei heißt: W1 bis W5 (siehe unten);
      das deckt Fehler in den Protokollen auf, ist aber kein Schutz gegen absichtliche Fälschung
"""
import json
import re
import sys
from datetime import date as _date, datetime as _dt

SCHEMA = "d26_schatten/3"
N = 21
QUELLEN = ("yahoo_meta", "finnhub")
KEIN_BELEG = ("finnhub",)           # Plan Ä3: wird berichtet, zählt bis zur Klärung nicht als Beleg
POSITIV, NEGATIV, UNEINDEUTIG = "positiv", "negativ", "uneindeutig"
VERLETZT = ("bis_0_1_pct", "ueber_0_1_pct")
VERGLICHEN = ("bis_0_01_pct", "nicht_entscheidbar", *VERLETZT)
VERGLEICHSZUSTAENDE = (*VERGLICHEN, "nicht_gestartet", "keine_antwort",
                       "keine_zeile", "zeile_ohne_schluss", "schluss_ungueltig", "doppelzeile", "kein_preis",
                       "zeit_unbekannt", "anderer_tag", "vor_schluss", "unvergleichbar")


# ── Feldvertrag Schema 3 ──────────────────────────────────────────────────────

def _anzahl(x):
    return type(x) is int and 0 <= x <= N


def _alle(x):
    return type(x) is int and x == N


def _summe(x):
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None


def _zeitpunkt(x):
    try:
        return isinstance(x, str) and _dt.strptime(x, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ") == x
    except ValueError:
        return False


def _tag(x):
    try:
        return isinstance(x, str) and _date.fromisoformat(x).isoformat() == x
    except ValueError:
        return False


def _zaehler_je_tag(x):
    return isinstance(x, dict) and all(_tag(k) and _anzahl(v) for k, v in x.items()) and sum(x.values()) <= N


KOPF = {"schema": lambda x: x == SCHEMA, "status": lambda x: x == "ok", "gesamt_n": _alle}
PREISE = {"n_gesamt": _alle, "n_gueltig": _anzahl, "n_nach_schluss": _anzahl, "n_rundung_klein": _anzahl,
          "n_halbcent": _anzahl, "preise": _summe, "preise_cent": _summe, "preise_cent_ab": _summe,
          "preise_und_zeiten": _summe}
SCHLUSS = {"n_gesamt": _alle, "n_gueltig": _anzahl, "n_doppelzeile": _anzahl, "n_rundung_klein": _anzahl,
           "cent": _summe}


def _block(x, vertrag):
    return isinstance(x, dict) and all(k in x and ok(x[k]) for k, ok in vertrag.items())


def _hol(x, *pfad):
    for k in pfad:
        x = x.get(k) if isinstance(x, dict) else None
    return x


def kopf_gueltig(p):
    return _block(p, KOPF) and _zeitpunkt(_hol(p, "abruf_utc", "beginn"))


def preise_gueltig(p, quelle):
    b = _hol(p, "pruefsummen", quelle)
    # W1: Die beiden Cent-Summen unterscheiden sich genau dann, wenn es Halbcent-Preise gibt.
    # W2: Ein Preis nach Handelsschluss ist ein gültiger Preis mit gültiger Zeit.
    return (_block(b, PREISE) and (b["preise_cent"] != b["preise_cent_ab"]) == (b["n_halbcent"] > 0)
            and b["n_nach_schluss"] <= b["n_gueltig"])


def schluss_gueltig(s):
    """W3: Eine Doppelzeile ist kein gültiger Schlusskurs, und nur gültige können auf Cent lauten."""
    return (_block(s, SCHLUSS) and s["n_gueltig"] + s["n_doppelzeile"] <= N
            and s["n_rundung_klein"] <= s["n_gueltig"])


def nacht_gueltig(p, quelle):
    """V5 für die Nachtseite."""
    return kopf_gueltig(p) and preise_gueltig(p, quelle) and _zaehler_je_tag(p.get("letztes_datum_verteilung"))


def vergleich_gueltig(v):
    return (isinstance(v, dict) and all(k in VERGLEICHSZUSTAENDE and _anzahl(n) for k, n in v.items())
            and sum(v.values()) <= N)


def spaet_gueltig(p, quelle, r):
    """V5 für die spätere Seite. Fehlt der Tag R in den Schlusskursen oder im Vergleich, ist das kein
    Formfehler, sondern eine nicht erfüllte Voraussetzung (V2 oder D)."""
    if not (kopf_gueltig(p) and preise_gueltig(p, quelle)):
        return False
    s, v = p.get("pruefsummen_schlusskurse"), _hol(p, "vergleich_mit_schlusskurs", quelle)
    if not (isinstance(s, dict) and isinstance(v, dict) and (r not in s or schluss_gueltig(s[r]))
            and (r not in v or vergleich_gueltig(v[r]))):
        return False
    # W4: Verglichen wird nur ein Preis nach Handelsschluss mit einem gültigen Schlusskurs ohne Doppelzeile.
    n = sum(v.get(r, {}).get(k, 0) for k in VERGLICHEN)
    return n <= p["pruefsummen"][quelle]["n_nach_schluss"] and (r not in s or n <= s[r]["n_gueltig"])


def paar_widerspruchsfrei(a, b):
    """W5: Gleiche Prüfsummen stehen für gleiche Werte; dann müssen auch die daraus gebildeten Angaben
    gleich sein. n_nach_schluss gehört nicht dazu: Es hängt zusätzlich vom Datum der Kurszeile ab."""
    gleich = lambda *felder: all(a[k] == b[k] for k in felder)
    return ((a["preise_und_zeiten"] != b["preise_und_zeiten"] or gleich("preise", "n_gueltig"))
            and (a["preise"] != b["preise"]
                 or gleich("n_rundung_klein", "n_halbcent", "preise_cent", "preise_cent_ab")))


# ── Regeln ────────────────────────────────────────────────────────────────────

def auswerten(nacht, spaet, r, quelle, v0=False):
    if not _tag(r):
        raise ValueError("R ist kein Datum der Form JJJJ-MM-TT")
    v5_n, v5_s = nacht_gueltig(nacht, quelle), spaet_gueltig(spaet, quelle, r)
    if v5_n and v5_s and not paar_widerspruchsfrei(nacht["pruefsummen"][quelle], spaet["pruefsummen"][quelle]):
        v5_n = v5_s = False         # welche Seite falsch ist, bleibt offen: auch D ohne Ergebnis
    reihenfolge = v5_n and v5_s and nacht["abruf_utc"]["beginn"] < spaet["abruf_utc"]["beginn"]
    pn = nacht["pruefsummen"][quelle] if v5_n else None
    ps = spaet["pruefsummen"][quelle] if v5_s else None
    sk = spaet["pruefsummen_schlusskurse"].get(r) if v5_s else None
    vgl = spaet["vergleich_mit_schlusskurs"][quelle].get(r, {}) if v5_s else {}

    v1 = v5_n and nacht["letztes_datum_verteilung"] == {r: N} and pn["n_gueltig"] == pn["n_nach_schluss"] == N
    v2 = sk is not None and sk["n_gueltig"] == N and sk["n_doppelzeile"] == 0
    v5 = v5_n and v5_s and reihenfolge
    v3_s = v2 and sk["n_rundung_klein"] == N
    v3 = v1 and v3_s and pn["n_rundung_klein"] == N
    v4 = bool(v0) and v5 and v1 and pn["preise_und_zeiten"] == ps["preise_und_zeiten"]

    d = UNEINDEUTIG
    if v2:
        if any(vgl.get(k, 0) for k in VERLETZT):
            d = NEGATIV
        elif vgl.get("bis_0_01_pct", 0) == N:
            d = POSITIV
    z1 = UNEINDEUTIG
    if v0 and v5 and v1 and v2:
        z1 = POSITIV if sk["cent"] in (pn["preise_cent"], pn["preise_cent_ab"]) else NEGATIV
    z2 = UNEINDEUTIG
    if v4 and d == NEGATIV:
        z2 = NEGATIV
    elif (z1 == POSITIV and v3) or (v4 and d == POSITIV):
        z2 = POSITIV
    # Berichtsform: für wie viele Nachtpreise sind 0,01 % nachgewiesen (None = keine Aussage möglich)
    n = [pn["n_rundung_klein"]] if z1 == POSITIV and v3_s else []
    n += [vgl.get("bis_0_01_pct", 0)] if v4 and v2 else []
    return {"Z1_auf_cent_gleich": z1, "Z2_hoechstens_0_01_pct": z2, "D_spaeterer_direktvergleich": d,
            "nachgewiesen_0_01_pct_n": max(n) if n else None, "nicht_entscheidbar_n": vgl.get("nicht_entscheidbar", 0),
            "stoppsignal": z1 == NEGATIV, "beleg_fuer_cent_gleichheit": quelle not in KEIN_BELEG and z1 == POSITIV,
            "voraussetzungen": {"V0": bool(v0), "V1": v1, "V2": v2, "V3": v3, "V4": v4, "V5": v5}}


def protokoll_lesen(text):
    """Die eine Ergebniszeile eines Jobprotokolls; None, wenn sie fehlt, mehrfach vorkommt oder unlesbar ist."""
    treffer = re.findall(r"\[D26-SCHATTEN\] (\{.*\})", text)
    if len(treffer) != 1:
        return None
    try:
        x = json.loads(treffer[0])
    except ValueError:
        return None
    return x if isinstance(x, dict) else None


def main(argv):
    args = [a for a in argv if a != "--v0-gleich"]
    if len(args) != 3 or not _tag(args[0]):
        print(__doc__)
        return 2
    p = []
    for pfad in args[1:]:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            p.append(protokoll_lesen(f.read()))
    erg = {q: auswerten(p[0], p[1], args[0], q, v0="--v0-gleich" in argv) for q in QUELLEN}
    print(json.dumps({"handelstag": args[0], "plan": "C1c Fassung 4", "quellen": erg}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
