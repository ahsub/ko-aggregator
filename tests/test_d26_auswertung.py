"""Auswertung der D26-Schattenmessung nach Auswertungsplan C1c, Fassung 4 (Abschnitt 3: Zustandstabellen).

Die Protokolle entstehen durch den echten Messcode (tools/d26_schatten.py), nicht durch ein Modell
(PB15-1). Kein Netz. Titel sind erfunden.
"""
import copy
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import d26_auswertung as da  # noqa: E402
import d26_schatten as ds  # noqa: E402

R = "2026-12-22"
P, X, U = da.POSITIV, da.NEGATIV, da.UNEINDEUTIG
TITEL = [f"T{i:02d}" for i in range(da.N)]


def _ts(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=ZoneInfo("America/New_York")).timestamp())


NACH = _ts(f"{R}T16:00:01")


def _antwort(preis, schluss, zeit=NACH, doppel=False, tag=R):
    idx = pd.to_datetime(["2026-12-21", tag])
    spalten = {k: [100.0, 100.0] for k in ("Open", "High", "Low")}
    df = pd.DataFrame({**spalten, "Close": [100.0, schluss], "Adj Close": [100.0, schluss], "Volume": [1, 1]},
                      index=idx).astype({"Close": object, "Adj Close": object})
    meta = {"regularMarketPrice": preis, "regularMarketTime": zeit}
    return df, {**meta, "lastTrade": {"Price": 1.0, "Time": None}} if doppel else meta


def lauf(paare=(), beginn="2026-12-23T02:30:00Z", ohne_schluss=False, **sonder):
    """Protokoll eines Laufs: Paare (Preis, Schluss) für die ersten Titel, sonst 100,00 / 100,00.
    sonder gilt nur für den letzten Titel (zeit, doppel, tag)."""
    alle = list(paare) + [(100.0, 100.0)] * (da.N - len(paare))
    def laden(t):
        i = TITEL.index(t)
        p, c = alle[i]
        return _antwort(p, np.nan if ohne_schluss else c, **(sonder if i == da.N - 1 else {}))
    erg = ds.lauf(TITEL, laden, fh_laden=lambda t: {"c": alle[TITEL.index(t)][0], "t": NACH})
    erg.update(status="ok", abruf_utc={"beginn": beginn, "ende": beginn})
    return json.loads(json.dumps(erg))                 # wie im Protokoll: nur JSON-Typen


SPAET = "2026-12-23T07:00:00Z"


def werte(nacht, spaet, v0=True, quelle="yahoo_meta"):
    e = da.auswerten(nacht, spaet, R, quelle, v0=v0)
    return e["Z1_auf_cent_gleich"], e["D_spaeterer_direktvergleich"], e["Z2_hoechstens_0_01_pct"]


# ── Preise: Preise und Zeiten beider Läufe gleich (V4 erfüllt) ────────────────

PREISE = [
    ("T1", [], P, P, P),
    ("T2", [(232.515, 232.52)], P, P, P),
    ("T3", [(232.515, 232.51)], P, P, P),
    ("T4", [(232.515, 232.52), (150.125, 150.12)], X, P, P),
    ("T5", [(0.6945, 0.69)], P, U, U),
    ("T6", [(0.73, 0.73)], P, P, P),
    ("T7", [(12.715, 12.72)], P, U, U),
    ("T8", [(0.6945, 0.70)], X, X, X),
    ("T9", [(100.0, 100.02)], X, X, X),
    ("T10", [(232.51, 232.52)], X, P, P),
    ("T11", [(None, 100.0)], U, U, U),
    ("T12", [(100.0, np.nan)], U, U, U),
    ("T13", [(0.0, 100.0)], U, U, U),
    ("T14", [(0.6945, 0.6945)], P, P, P),
    ("T15", [(None, 100.0), (100.0, 100.02)], U, X, U),
    ("T16", [(0.6945, 0.6899999976158142), (232.515, 232.52000427246094)], P, U, U),
    ("T17", [(0.694, 0.6945)], P, X, X),
    ("T18", [(0.6945, 0.69), (100.0, 100.02)], X, X, X),
    ("T19", [(100.0, 0.0)], U, U, U),
]


@pytest.mark.parametrize("nr,paare,z1,d,z2", PREISE, ids=[z[0] for z in PREISE])
def test_tabelle_preise(nr, paare, z1, d, z2):
    for quelle in da.QUELLEN:
        assert werte(lauf(paare), lauf(paare, SPAET), quelle=quelle) == (z1, d, z2)


# ── Läufe ─────────────────────────────────────────────────────────────────────

def _ohne(p, *pfad):
    p = copy.deepcopy(p)
    b = p
    for k in pfad[:-1]:
        b = b[k]
    del b[pfad[-1]]
    return p


def _setze(p, wert, *pfad):
    p = copy.deepcopy(p)
    b = p
    for k in pfad[:-1]:
        b = b[k]
    b[pfad[-1]] = wert
    return p


ABW = [(100.0, 100.02)]
GUT, GUT_S, ABW_N, ABW_S = lauf(), lauf(beginn=SPAET), lauf(ABW), lauf(ABW, SPAET)
MORGEN = _ts("2026-12-23T10:00:00")


def _naechster_tag(paare):
    """Späterer Lauf nach dem nächsten Handelsbeginn: Zeile R gefüllt, Preise schon vom Folgetag."""
    alle = list(paare) + [(100.0, 100.0)] * (da.N - len(paare))
    erg = ds.lauf(TITEL, lambda t: _antwort(55.0, alle[TITEL.index(t)][1], zeit=MORGEN),
                  fh_laden=lambda t: {"c": 55.0, "t": MORGEN})
    erg.update(status="ok", abruf_utc={"beginn": "2026-12-23T15:10:00Z", "ende": "2026-12-23T15:10:09Z"})
    return json.loads(json.dumps(erg))


LAEUFE = [
    ("L1 V0 nicht nachgewiesen", GUT, GUT_S, False, U, P, U),
    ("L2a V1: anderes Datum der Kurszeile", lauf(tag="2026-12-23"), GUT_S, True, U, P, U),
    ("L2b V1: Preiszeit vor Schluss", lauf(zeit=_ts(f"{R}T15:59:59")), GUT_S, True, U, P, U),
    ("L2c V1: nur 20 gültige Preise", lauf([(None, 100.0)]), GUT_S, True, U, P, U),
    ("L3a V2: späterer Schlusskurs fehlt", GUT, lauf([(100.0, np.nan)], SPAET), True, U, U, U),
    ("L3b V2: Doppelzeile, alle Zahlen gleich", GUT, lauf(beginn=SPAET, doppel=True), True, U, U, U),
    ("L3c V2: Doppelzeile und Abweichung", lauf(ABW), lauf(ABW, SPAET, doppel=True), True, U, U, U),
    ("L3d V2: Tag R nicht mehr enthalten", GUT, _ohne(GUT_S, "pruefsummen_schlusskurse", R), True, U, U, U),
    ("L3e V2: ein Schlusskurs fehlt, ein anderer weicht ab", lauf(ABW), lauf([*ABW, (100.0, np.nan)], SPAET),
     True, U, U, U),
    ("L3f V2: nur die Zahl der Doppelzeilen meldet den Fehler", GUT, _setze(GUT_S, 1, *("pruefsummen_schlusskurse", R),
     "n_doppelzeile"), True, U, U, U),
    ("L4 V4: Zeit verschieden, Preise gleich", GUT, lauf(beginn=SPAET, zeit=NACH + 5), True, P, P, P),
    ("L5 V4: späterer Preis neu, D negativ", GUT, lauf([(101.0, 100.0)], SPAET), True, P, X, P),
    ("L6 V4: Nachtpreis 0,6945, später 0,69", lauf([(0.6945, 0.69)]), lauf([(0.69, 0.69)], SPAET), True, P, P, U),
    ("L7 Nacht Schema 2", _setze(GUT, "d26_schatten/2", "schema"), GUT_S, True, U, P, U),
    ("L8 später Schema 2", GUT, _setze(GUT_S, "d26_schatten/2", "schema"), True, U, U, U),
    ("L9 beide Schema 2", _setze(GUT, "d26_schatten/2", "schema"), _setze(GUT_S, "d26_schatten/2", "schema"),
     True, U, U, U),
    ("L10 Schemaangabe fehlt", _ohne(GUT, "schema"), GUT_S, True, U, P, U),
    ("L11 Nachtlauf abgebrochen", {"schema": ds.SCHEMA, "status": "abbruch", "fehlerart": "X"}, GUT_S, True, U, P, U),
    ("L12 Nachtlauf fehlt", None, GUT_S, True, U, P, U),
    ("L13 späterer Lauf fehlt", GUT, None, True, U, U, U),
    ("L14 Nacht Schema 2, später Abweichung", _setze(lauf(ABW), "d26_schatten/2", "schema"), lauf(ABW, SPAET),
     True, U, X, U),
    ("L15 Läufe vertauscht", GUT_S, GUT, True, U, P, U),
    ("L16 derselbe Lauf zweimal", GUT, GUT, True, U, P, U),
    ("L17 Regelfall D26: nachts kein Schlusskurs, später Folgetag", lauf(ohne_schluss=True), _naechster_tag([]),
     True, P, U, P),
    ("L18 wie L17 mit Abweichung", lauf(ohne_schluss=True), _naechster_tag(ABW), True, X, U, U),
    ("L19 wie L17 mit 0,6945 / 0,69", lauf([(0.6945, 0.69)], ohne_schluss=True), _naechster_tag([(1.0, 0.69)]),
     True, P, U, U),
    ("L20 wie L17, Schlusskurs feiner als Cent", lauf([(0.69, 0.6945)], ohne_schluss=True),
     _naechster_tag([(1.0, 0.6945)]), True, P, U, U),
]


@pytest.mark.parametrize("nr,nacht,spaet,v0,z1,d,z2", LAEUFE, ids=[z[0] for z in LAEUFE])
def test_tabelle_laeufe(nr, nacht, spaet, v0, z1, d, z2):
    assert werte(nacht, spaet, v0) == (z1, d, z2)


# ── V5: jedes Pflichtfeld einzeln, fehlend, falscher Typ, ungültiger Wert ─────

Q = ("pruefsummen", "yahoo_meta")
S = ("pruefsummen_schlusskurse", R)
ANZAHL = ["21", 21.0, True, None, -1, 22]
ALLE = ANZAHL + [20]
HEX = [None, 5, "", "g" * 64, "a" * 63, "A" * 64]
KOPF_FELDER = [(("schema",), ["d26_schatten/2", "d26_schatten/4", 3, None]), (("status",), ["abbruch", None, True]),
               (("gesamt_n",), ALLE), (("abruf_utc",), [None, "x", {}]),
               (("abruf_utc", "beginn"), [None, 5, "2026-12-23", "2026-13-01T00:00:00Z", "2026-12-23T2:30:00Z"])]
PREIS_FELDER = ([((*Q, "n_gesamt"), ALLE)]
                + [((*Q, k), ANZAHL) for k in ("n_gueltig", "n_nach_schluss", "n_rundung_klein", "n_halbcent")]
                + [((*Q, k), HEX) for k in ("preise", "preise_cent", "preise_cent_ab", "preise_und_zeiten")]
                + [(Q, [None, [], "x"]), (("pruefsummen",), [None, []])])
NACHT_FELDER = KOPF_FELDER + PREIS_FELDER + [
    (("letztes_datum_verteilung",), [None, [], {R: "21"}, {R: 22}, {"kaputt": 21}, {R: 21, "2026-12-21": 1}])]
SPAET_FELDER = KOPF_FELDER + PREIS_FELDER + (
    [((*S, "n_gesamt"), ALLE)] + [((*S, k), ANZAHL) for k in ("n_gueltig", "n_doppelzeile", "n_rundung_klein")]
    + [((*S, "cent"), HEX), (S, [None, [], "x"]), (("pruefsummen_schlusskurse",), [None, []]),
       (("vergleich_mit_schlusskurs",), [None, []]), (("vergleich_mit_schlusskurs", "yahoo_meta"), [None, []]),
       (("vergleich_mit_schlusskurs", "yahoo_meta", R),
        [None, [], {"bis_0_01_pct": "21"}, {"bis_0_01_pct": 22}, {"neu": 21}, {"bis_0_01_pct": 21, "doppelzeile": 1}])])
# Fehlt der Tag R, ist das kein Formfehler, sondern V2 bzw. D nicht erfüllt (L3d, L17).
DARF_FEHLEN = {S, ("vergleich_mit_schlusskurs", "yahoo_meta", R)}


def _faelle(felder):
    for pfad, schlecht in felder:
        if pfad not in DARF_FEHLEN:
            yield pytest.param(pfad, "fehlt", id=".".join(pfad) + "-fehlt")
        for w in schlecht:
            yield pytest.param(pfad, (w,), id=f"{'.'.join(pfad)}-{w!r}"[:90])


def _kaputt(p, pfad, was):
    return _ohne(p, *pfad) if was == "fehlt" else _setze(p, was[0], *pfad)


@pytest.mark.parametrize("pfad,was", list(_faelle(NACHT_FELDER)))
def test_v5_nachtseite_feldweise(pfad, was):
    # einmal mit sonst positivem, einmal mit sonst negativem Paar: Beides darf nicht durchschlagen
    assert werte(_kaputt(GUT, pfad, was), GUT_S) == (U, P, U)
    assert werte(_kaputt(ABW_N, pfad, was), ABW_S) == (U, X, U)


@pytest.mark.parametrize("pfad,was", list(_faelle(SPAET_FELDER)))
def test_v5_spaetere_seite_feldweise(pfad, was):
    assert werte(GUT, _kaputt(GUT_S, pfad, was)) == (U, U, U)
    assert werte(ABW_N, _kaputt(ABW_S, pfad, was)) == (U, U, U)


@pytest.mark.parametrize("seite", ["nacht", "spaet"])
def test_v5_widerspruch_zwischen_halbcent_und_summen(seite):
    for felder in ({"n_halbcent": 1}, {"preise_cent_ab": "a" * 64}):
        n, s = copy.deepcopy(GUT), copy.deepcopy(GUT_S)
        (n if seite == "nacht" else s)["pruefsummen"]["yahoo_meta"].update(felder)
        assert werte(n, s) == (U, P if seite == "nacht" else U, U)


WIDERSPRUCH_SPAET = [                       # einzeln gültige Werte, die nicht zueinander passen
    ("W2 nach Schluss ohne gültigen Preis", {(*Q, "n_gueltig"): 20}),
    ("W3 Doppelzeile neben 21 gültigen", {(*S, "n_doppelzeile"): 1}),
    ("W3 auf Cent ohne gültigen Schlusskurs", {(*S, "n_gueltig"): 20}),
    ("W4 Vergleiche ohne Preis nach Schluss", {(*Q, "n_nach_schluss"): 0}),
    ("W4 ein Vergleich zu viel", {(*Q, "n_nach_schluss"): 20}),
    ("W4 mehr Vergleiche als Schlusskurse", {(*S, "n_gueltig"): 20, (*S, "n_rundung_klein"): 20}),
    ("PB16-1, Lauf 1", {(*Q, "n_nach_schluss"): 0}),
    ("PB16-1, Lauf 2", {(*Q, "n_nach_schluss"): 0, (*Q, "n_rundung_klein"): 0}),
    ("PB16-1, alle Zähler null", {(*Q, "n_gueltig"): 0, (*Q, "n_nach_schluss"): 0}),
    ("W5 gleiche Werte, andere Rundungszahl", {(*Q, "n_rundung_klein"): 20}),
    ("W5 gleiche Werte, andere Halbcent-Zahl", {(*Q, "n_halbcent"): 1, (*Q, "preise_cent_ab"): "a" * 64}),
    ("W5 gleiche Werte, andere Cent-Summe", {(*Q, "preise_cent"): "a" * 64, (*Q, "preise_cent_ab"): "a" * 64}),
    ("W5 gleiche Preise und Zeiten, andere Preise", {(*Q, "preise"): "a" * 64}),
]


@pytest.mark.parametrize("nr,felder", WIDERSPRUCH_SPAET, ids=[z[0] for z in WIDERSPRUCH_SPAET])
def test_v5_widerspruch_spaetere_seite(nr, felder):
    for n, s in ((GUT, GUT_S), (ABW_N, ABW_S)):           # sonst positiv, sonst negativ
        for pfad, wert in felder.items():
            s = _setze(s, wert, *pfad)
        e = da.auswerten(n, s, R, "yahoo_meta", v0=True)
        assert werte(n, s) == (U, U, U) and not e["voraussetzungen"]["V5"] and not e["stoppsignal"]


def test_w3_auch_ohne_direktvergleich():
    """Im Regelfall (L17) gibt es keinen Vergleich zu R; W3 muss dann allein greifen."""
    s = _naechster_tag([])
    assert da.spaet_gueltig(s, "yahoo_meta", R)
    assert not da.spaet_gueltig(_setze(s, 20, *S, "n_gueltig"), "yahoo_meta", R)
    assert not da.spaet_gueltig(_setze(s, 1, *S, "n_doppelzeile"), "yahoo_meta", R)


def test_v5_widerspruch_nachtseite():
    for n, s, d in ((GUT, GUT_S, P), (ABW_N, ABW_S, X)):
        # W2 betrifft nur die Nachtseite; D des späteren Laufs bleibt gültig
        assert werte(_setze(n, 20, *Q, "n_gueltig"), s) == (U, d, U)
        # W5 betrifft das Paar; welche Seite falsch ist, bleibt offen
        assert werte(_setze(n, 20, *Q, "n_rundung_klein"), s) == (U, U, U)
    anders = _setze(_setze(GUT, "b" * 64, *Q, "preise_und_zeiten"), 20, *Q, "n_gueltig")
    anders = _setze(anders, 20, *Q, "n_nach_schluss")       # W5 darf n_gueltig nur bei gleichen Zeiten vergleichen
    assert da.paar_widerspruchsfrei(anders["pruefsummen"]["yahoo_meta"], GUT_S["pruefsummen"]["yahoo_meta"])


def test_widerspruchsproben_weisen_kein_echtes_protokoll_ab():
    """Gegenrichtung: Zufällige, auch stark gestörte Läufe des echten Messcodes erfüllen W1 bis W5 immer."""
    import random
    r = random.Random(16)
    preise = (None, 0.0, -1.0, "5", 0.6945, 0.69, 12.715, 12.72, 232.515, 232.51, 100.0, 1e-9, np.nan)
    zeiten = (NACH, NACH, NACH + 5, _ts(f"{R}T15:59:59"), MORGEN, None, "x")
    schluss = (np.nan, 0.0, 0.69, 0.6945, 12.72, 232.52, 100.0, "5")
    vorher, abgewiesen, gleiche = None, 0, 0
    for i in range(150):
        stoer = r.choice((0.0, 0.05, 0.5, 1.0))
        def wert(auswahl, normal):
            return r.choice(auswahl) if r.random() < stoer else normal
        a = {t: (wert(preise, 100.0), wert(schluss, 100.0), wert(zeiten, NACH), r.random() < stoer / 3,
                 wert(("2026-12-23", "2026-12-18"), R)) for t in TITEL}
        if vorher and i % 3 == 0:                           # gleiche Preise und Zeiten, andere Kurszeilen
            a = {t: (vorher[t][0], a[t][1], vorher[t][2], *a[t][3:]) for t in TITEL}
        ausfall = {t for t in TITEL if r.random() < stoer / 5}
        def laden(t):
            if t in ausfall and not (vorher and i % 3 == 0):
                raise RuntimeError("x")
            p, c, z, doppel, tag = a[t]
            return _antwort(p, c, z, doppel, tag)
        erg = ds.lauf(TITEL, laden, fh_laden=lambda t: {"c": a[t][0], "t": a[t][2]})
        erg.update(status="ok", abruf_utc={"beginn": SPAET, "ende": SPAET})
        erg = json.loads(json.dumps(erg))
        for q in da.QUELLEN:
            abgewiesen += not da.nacht_gueltig(erg, q) or not da.spaet_gueltig(erg, q, R)
            if i:
                x, y = letzter["pruefsummen"][q], erg["pruefsummen"][q]
                gleiche += x["preise_und_zeiten"] == y["preise_und_zeiten"]
                abgewiesen += not da.paar_widerspruchsfrei(x, y)
        vorher, letzter = a, erg
    assert abgewiesen == 0 and gleiche > 30


def test_feldvertrag_deckt_alle_gelesenen_felder():
    """Jedes Feld des Vertrags wird oben geprüft und vom echten Messcode geliefert."""
    assert {p[-1] for p, _ in PREIS_FELDER if len(p) == 3} == set(da.PREISE) == set(GUT["pruefsummen"]["yahoo_meta"])
    assert {p[-1] for p, _ in SPAET_FELDER if p[:2] == S and len(p) == 3} == set(da.SCHLUSS) \
        == set(GUT["pruefsummen_schlusskurse"][R])
    assert set(da.KOPF) <= {p[0] for p, _ in KOPF_FELDER} and set(da.KOPF) <= set(GUT)
    assert set(da.VERGLEICHSZUSTAENDE) == set(ds.VERGLICHEN + ds.NICHT_VERGLICHEN) | {"unvergleichbar"}
    assert da.SCHEMA == ds.SCHEMA and da.N == ds.STICHPROBE_N + 1


def test_eine_quelle_kaputt_laesst_die_andere_gelten():
    n = _ohne(GUT, "pruefsummen", "finnhub")
    assert werte(n, GUT_S) == (P, P, P) and werte(n, GUT_S, quelle="finnhub") == (U, P, U)


# ── Aussagen ──────────────────────────────────────────────────────────────────

def test_z2_positiv_nur_bei_hoechstens_0_01_prozent():
    """Tragende Annahme: Raster über Preise, mit und ohne V4, am echten Messcode."""
    positiv = 0
    for c in (0.01, 0.69, 1.0, 12.72, 50.0, 232.52):
        for k in (-101, -51, -50, -5, -1, 0, 1, 5, 25, 50, 51, 101):
            p = round(c + k / 10000, 4)
            if p <= 0:
                continue
            for spaet in (lauf([(p, c)], SPAET), _naechster_tag([(p, c)])):
                if werte(lauf([(p, c)]), spaet)[2] == P:
                    positiv += 1
                    assert abs(p - c) <= 0.0001 * c * (1 + 1e-9), (p, c)
    assert positiv > 40


def test_berichtsform_stoppsignal_und_beleg():
    def e(paare, quelle="yahoo_meta"):
        return da.auswerten(lauf(paare), lauf(paare, SPAET), R, quelle, v0=True)
    gut, grob, stopp = e([]), e([(0.6945, 0.69)]), e([(232.51, 232.52)])
    assert (gut["nachgewiesen_0_01_pct_n"], gut["stoppsignal"], gut["beleg_fuer_cent_gleichheit"]) == (21, False, True)
    assert (grob["nachgewiesen_0_01_pct_n"], grob["nicht_entscheidbar_n"]) == (20, 1)
    # Z2 positiv neben Z1 negativ: Das Stoppsignal steht eigens da, der Tag zählt nicht als Beleg (PB15-H1)
    assert stopp["Z2_hoechstens_0_01_pct"] == P and stopp["stoppsignal"] and not stopp["beleg_fuer_cent_gleichheit"]
    assert not e([], "finnhub")["beleg_fuer_cent_gleichheit"]                                 # Plan Ä3
    unklar = da.auswerten(GUT, GUT_S, R, "yahoo_meta", v0=False)
    assert not unklar["stoppsignal"] and not unklar["beleg_fuer_cent_gleichheit"] and unklar["nachgewiesen_0_01_pct_n"] is None


def test_protokoll_lesen_und_aufruf(tmp_path, capsys):
    zeile = "2026-12-23T02:30:09.1Z [D26-SCHATTEN] "
    a, b = tmp_path / "n.log", tmp_path / "s.log"
    a.write_text("x\n" + zeile + json.dumps(GUT) + "\n", encoding="utf-8")
    b.write_text(zeile + json.dumps(GUT_S) + "\n", encoding="utf-8")
    assert da.main([R, str(a), str(b), "--v0-gleich"]) == 0
    text = capsys.readouterr().out
    e = json.loads(text)["quellen"]["yahoo_meta"]
    assert (e["Z1_auf_cent_gleich"], e["Z2_hoechstens_0_01_pct"]) == (P, P)
    assert "T00" not in text and "100.0" not in text
    for kaputt in ("", "[D26-SCHATTEN] {kaputt}", zeile + "{}\n" + zeile + "{}", "[D26-SCHATTEN] Schalter aus"):
        assert da.protokoll_lesen(kaputt) is None
    assert da.main([R, str(a)]) == 2 and da.main(["gestern", str(a), str(b)]) == 2
    with pytest.raises(ValueError):
        da.auswerten(GUT, GUT_S, "2026-02-30", "yahoo_meta")
