"""Tests v5.52.0 — Abruf-Diagnose in fetch_batch (uiq-tracker #144), ohne Netz.

yf.download wird durch eine Attrappe ersetzt, die je (Ticker, Versuch) eine vorgegebene
Zeilenzahl, None oder eine Ausnahme liefert. Jede gelieferte Tabelle traegt den Namen des
Versuchs, der sie erzeugt hat (df.attrs["art"]), damit die Tests die Audit-Zeile gegen die
tatsaechlich zurueckgegebene Tabelle pruefen koennen.

  D1  [ABRUF-FENSTER] genau einmal je Aufruf, Werte = start/end der tatsaechlichen Aufrufe.
  D2  SPY, erster Versuch ausreichend: Audit mit genau einem Versuch, ausgewaehlt 2y_explicit.
  D3  SPY, erster Versuch unter 20 Zeilen, zweiter ausreichend: beide Versuche, Zeilenzahl 5.
  D4  SPY, dritter Versuch ausreichend: alle drei Versuche nachvollziehbar.
  D5  SPY, alle Versuche unzureichend (None und unter Schwelle): Status fehlgeschlagen.
  D6a Ausnahme unmittelbar in yf.download: zeilen null, Fehlerart dokumentiert; ebenso
      Ausnahmen in allen Versuchen; ebenso nach einem frueheren Versuch mit Tabelle (keine
      Zeilenzahl eines frueheren Versuchs).
  D6b Tabelle mit 520 Zeilen geliefert, Spaltenbereinigung wirft: zeilen 520, ergebnis ausnahme;
      naechster Versuch wie bisher; ausgewaehlt und Rueckgabe aus diesem naechsten Versuch.
  D6c wie D6b im letzten Versuch: zeilen 520 erhalten, Status fehlgeschlagen, Rueckgabe None.
  D7  Uebereinstimmung: ausgewaehlt und zeilen_ausgewaehlt entsprechen der tatsaechlich
      zurueckgegebenen Tabelle; Zahl der Audit-Versuche = Zahl der yf.download-Aufrufe fuer SPY.
  D8  Genau eine Audit-Zeile fuer SPY, auch mit mehreren Threads; keine fuer andere Ticker.
  D9  Rein beobachtend: Rueckgabe und Aufrufe an yf.download gleich einer Nachbildung von
      v5.51.0, auch mit Ausnahmen.
  D10 Fehler in der Diagnose selbst (json.dumps wirft) aendern weder Rueckgabe noch Versuchsfolge.
  D11 Nur erlaubte Schluessel und Werte; keine Kurswerte, kein Fehlertext.
  D12 Schwelle: genau 20 Zeilen werden angenommen, 19 nicht (Grenzfall; auch in PLAN_MIX fuer D9/D10).
"""
import json
import logging
import os
import re
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import market_aggregator as ma  # noqa: E402

ARTEN = ("2y_explicit", "1y_fallback", "6mo_fallback")


class _Fehler(Exception):
    """Ausnahme mit einem Text, der nicht im Protokoll auftauchen darf."""


class _KaputteSpalten(pd.DataFrame):
    """Tabelle mit MultiIndex-Spalten, deren Bereinigung (df.columns = ...) eine Ausnahme wirft."""

    def __setattr__(self, name, value):
        if name == "columns":
            raise _Fehler("Spaltenbereinigung GEHEIMER-FEHLERTEXT")
        super().__setattr__(name, value)


def _df_kaputt(n, art):
    idx = pd.date_range("2026-01-01", periods=n, freq="D")
    spalten = pd.MultiIndex.from_tuples([(c, "SPY") for c in ("Open", "High", "Low", "Close", "Volume")])
    df = _KaputteSpalten([[1.5, 1.5, 1.5, 1.5, 7]] * n, index=idx, columns=spalten)
    df.attrs["art"] = art
    return df


def _df(n, art):
    idx = pd.date_range("2026-01-01", periods=n, freq="D")
    df = pd.DataFrame({"Open": 1.5, "High": 1.5, "Low": 1.5, "Close": 1.5, "Volume": 7}, index=idx)
    df.attrs["art"] = art
    return df


def _art(kw):
    return "2y_explicit" if "start" in kw else ("1y_fallback" if kw.get("period") == "1y" else "6mo_fallback")


class _FakeYf:
    def __init__(self, plan):
        self.plan = plan          # {(ticker, art): zeilen | None | "ausnahme"}
        self.calls = []

    def download(self, ticker, **kw):
        art = _art(kw)
        self.calls.append((ticker, art, tuple(sorted(kw.items()))))
        n = self.plan.get((ticker, art), 300)
        if n == "ausnahme":
            raise _Fehler("GEHEIMER-FEHLERTEXT https://beispiel")
        if n == "spalten_fehler":
            return _df_kaputt(520, art)
        return None if n is None else _df(n, art)


def _run(monkeypatch, caplog, tickers, plan, workers=1):
    fake = _FakeYf(plan)
    monkeypatch.setattr(ma, "yf", fake)
    caplog.clear()
    with caplog.at_level(logging.INFO):
        res = ma.fetch_batch(tickers, max_workers=workers)
    msgs = [r.getMessage() for r in caplog.records]
    return res, fake, msgs


def _audits(msgs):
    out = []
    for m in msgs:
        if m.startswith("[ABRUF-SPY] "):
            out.append(json.loads(m[len("[ABRUF-SPY] "):]))
    return out


def _einziges_audit(msgs):
    a = _audits(msgs)
    assert len(a) == 1, a
    return a[0]


def test_d1_fenster(monkeypatch, caplog):
    _, fake, msgs = _run(monkeypatch, caplog, ["SPY", "AAA"], {})
    fen = [m for m in msgs if m.startswith("[ABRUF-FENSTER]")]
    assert len(fen) == 1
    m = re.fullmatch(r"\[ABRUF-FENSTER\] start=(\d{4}-\d\d-\d\d) end=(\d{4}-\d\d-\d\d) n=2 threads=1", fen[0])
    assert m
    erste = [dict(c[2]) for c in fake.calls if c[1] == "2y_explicit"]
    assert erste and all(k["start"] == m.group(1) and k["end"] == m.group(2) for k in erste)
    a = _einziges_audit(msgs)
    assert (a["start"], a["end"]) == (m.group(1), m.group(2))


def test_d2_erster_versuch(monkeypatch, caplog):
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {})
    a = _einziges_audit(msgs)
    assert a["versuche"] == [{"versuch": "2y_explicit", "zeilen": 300, "ergebnis": "angenommen"}]
    assert (a["ausgewaehlt"], a["zeilen_ausgewaehlt"], a["status"]) == ("2y_explicit", 300, "erfolg")


def test_d3_stiller_ersatzversuch(monkeypatch, caplog):
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): 5})
    a = _einziges_audit(msgs)
    assert a["versuche"] == [{"versuch": "2y_explicit", "zeilen": 5, "ergebnis": "unter_schwelle"},
                             {"versuch": "1y_fallback", "zeilen": 300, "ergebnis": "angenommen"}]
    assert (a["ausgewaehlt"], a["status"]) == ("1y_fallback", "erfolg")


def test_d4_dritter_versuch(monkeypatch, caplog):
    plan = {("SPY", "2y_explicit"): 5, ("SPY", "1y_fallback"): None}
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], plan)
    a = _einziges_audit(msgs)
    assert [v["versuch"] for v in a["versuche"]] == list(ARTEN)
    assert [v["ergebnis"] for v in a["versuche"]] == ["unter_schwelle", "keine_daten", "angenommen"]
    assert a["ausgewaehlt"] == "6mo_fallback"


def test_d5_alle_unzureichend(monkeypatch, caplog):
    plan = {("SPY", "2y_explicit"): None, ("SPY", "1y_fallback"): 19, ("SPY", "6mo_fallback"): 0}
    res, _, msgs = _run(monkeypatch, caplog, ["SPY"], plan)
    a = _einziges_audit(msgs)
    assert [(v["zeilen"], v["ergebnis"]) for v in a["versuche"]] == [
        (None, "keine_daten"), (19, "unter_schwelle"), (0, "unter_schwelle")]
    assert (a["ausgewaehlt"], a["zeilen_ausgewaehlt"], a["status"]) == (None, None, "fehlgeschlagen")
    assert res["SPY"] is None


def test_d6a_ausnahme_beim_abruf(monkeypatch, caplog):
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): "ausnahme"})
    a = _einziges_audit(msgs)
    assert a["versuche"][0] == {"versuch": "2y_explicit", "zeilen": None, "ergebnis": "ausnahme",
                                "fehlerart": "_Fehler"}
    assert a["ausgewaehlt"] == "1y_fallback"
    plan = {("SPY", art): "ausnahme" for art in ARTEN}
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], plan)
    a = _einziges_audit(msgs)
    assert [(v["zeilen"], v["ergebnis"]) for v in a["versuche"]] == [(None, "ausnahme")] * 3
    assert a["status"] == "fehlgeschlagen"
    # frueherer Versuch mit Tabelle (5 Zeilen), danach Ausnahme in yf.download: keine Uebernahme der 5
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): 5, ("SPY", "1y_fallback"): "ausnahme"})
    a = _einziges_audit(msgs)
    assert [(v["zeilen"], v["ergebnis"]) for v in a["versuche"]] == [
        (5, "unter_schwelle"), (None, "ausnahme"), (300, "angenommen")]


def test_d6b_ausnahme_nach_lieferung(monkeypatch, caplog):
    res, fake, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): "spalten_fehler"})
    a = _einziges_audit(msgs)
    assert a["versuche"][0] == {"versuch": "2y_explicit", "zeilen": 520, "ergebnis": "ausnahme",
                                "fehlerart": "_Fehler"}
    assert [c[1] for c in fake.calls] == ["2y_explicit", "1y_fallback"]      # naechster Versuch wie bisher
    assert (a["ausgewaehlt"], a["zeilen_ausgewaehlt"], a["status"]) == ("1y_fallback", 300, "erfolg")
    assert res["SPY"].attrs["art"] == "1y_fallback" and len(res["SPY"]) == 300
    assert any(m.startswith("  SPY (2y_explicit): ") for m in msgs)       # bestehende Warnzeile unveraendert


def test_d6c_ausnahme_nach_lieferung_im_letzten_versuch(monkeypatch, caplog):
    plan = {("SPY", "2y_explicit"): None, ("SPY", "1y_fallback"): 5, ("SPY", "6mo_fallback"): "spalten_fehler"}
    res, _, msgs = _run(monkeypatch, caplog, ["SPY"], plan)
    a = _einziges_audit(msgs)
    assert [(v["zeilen"], v["ergebnis"]) for v in a["versuche"]] == [
        (None, "keine_daten"), (5, "unter_schwelle"), (520, "ausnahme")]
    assert (a["ausgewaehlt"], a["zeilen_ausgewaehlt"], a["status"]) == (None, None, "fehlgeschlagen")
    assert res["SPY"] is None


@pytest.mark.parametrize("plan", [
    {},
    {("SPY", "2y_explicit"): 5},
    {("SPY", "2y_explicit"): "ausnahme", ("SPY", "1y_fallback"): 3},
    {("SPY", art): None for art in ARTEN},
    {("SPY", "2y_explicit"): "spalten_fehler"},
])
def test_d7_uebereinstimmung(monkeypatch, caplog, plan):
    res, fake, msgs = _run(monkeypatch, caplog, ["SPY", "AAA"], plan, workers=2)
    a = _einziges_audit(msgs)
    spy_calls = [c[1] for c in fake.calls if c[0] == "SPY"]
    assert [v["versuch"] for v in a["versuche"]] == spy_calls
    df = res["SPY"]
    if df is None:
        assert a["ausgewaehlt"] is None and a["zeilen_ausgewaehlt"] is None
    else:
        assert a["ausgewaehlt"] == df.attrs["art"] and a["zeilen_ausgewaehlt"] == len(df)


def test_d8_genau_eine_zeile(monkeypatch, caplog):
    tickers = ["SPY"] + [f"T{i:02d}" for i in range(30)]
    _, _, msgs = _run(monkeypatch, caplog, tickers, {("SPY", "2y_explicit"): 5}, workers=8)
    assert len(_audits(msgs)) == 1
    _, _, msgs = _run(monkeypatch, caplog, ["AAA", "BBB"], {("AAA", "2y_explicit"): 3}, workers=2)
    assert _audits(msgs) == []


def _referenz_v5510(tickers, yf):
    """Nachbildung von fetch_one aus v5.51.0 (ohne Diagnose), gleiche Versuchsfolge und
    Spaltenbereinigung wie market_aggregator.py @ adedc8b."""
    out = {}
    for t in tickers:
        out[t] = None
        for kw in ({"start": "S", "end": "E"}, {"period": "1y"}, {"period": "6mo"}):
            try:
                df = yf.download(t, interval="1d", auto_adjust=True, progress=False, threads=False, **kw)
                if df is not None and len(df) >= 20:
                    if hasattr(df.columns, 'levels'):
                        df.columns = df.columns.get_level_values(0)
                    out[t] = (df.attrs["art"], len(df))
                    break
            except Exception:
                pass
    return out


PLAN_MIX = {("SPY", "2y_explicit"): 5, ("SPY", "1y_fallback"): "ausnahme",
            ("AAA", "2y_explicit"): None, ("AAA", "1y_fallback"): 7, ("BBB", "2y_explicit"): "ausnahme",
            ("CCC", "2y_explicit"): "spalten_fehler", ("DDD", "2y_explicit"): 20}


def _vergleich(res, fake, tickers):
    ref_yf = _FakeYf(PLAN_MIX)
    ref = _referenz_v5510(tickers, ref_yf)
    assert {t: (None if v is None else (v.attrs["art"], len(v))) for t, v in res.items()} == ref
    folge = lambda calls: sorted((c[0], c[1], tuple(k for k, _ in c[2])) for c in calls)
    assert folge(fake.calls) == folge(ref_yf.calls)


def test_d9_rein_beobachtend(monkeypatch, caplog):
    tickers = ["SPY", "AAA", "BBB", "CCC", "DDD"]
    res, fake, _ = _run(monkeypatch, caplog, tickers, PLAN_MIX)
    _vergleich(res, fake, tickers)


def test_d10_diagnosefehler_ohne_wirkung(monkeypatch, caplog):
    def kaputt(*a, **k):
        raise RuntimeError("Diagnose defekt")
    monkeypatch.setattr(ma.json, "dumps", kaputt)
    tickers = ["SPY", "AAA", "BBB", "CCC", "DDD"]
    res, fake, msgs = _run(monkeypatch, caplog, tickers, PLAN_MIX)
    _vergleich(res, fake, tickers)
    assert not [m for m in msgs if m.startswith("[ABRUF-SPY]")]


def test_d11_nur_erlaubte_inhalte(monkeypatch, caplog):
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): "ausnahme",
                                                     ("SPY", "1y_fallback"): 5})
    zeilen = [m for m in msgs if m.startswith("[ABRUF-")]
    assert "GEHEIMER-FEHLERTEXT" not in "\n".join(zeilen) and "https://" not in "\n".join(zeilen)
    a = _einziges_audit(msgs)
    assert set(a) == {"event", "symbol", "start", "end", "schwelle", "versuche", "ausgewaehlt",
                      "zeilen_ausgewaehlt", "grund", "status"}
    for v in a["versuche"]:
        assert set(v) <= {"versuch", "zeilen", "ergebnis", "fehlerart"}
        assert v["versuch"] in ARTEN
        assert v["zeilen"] is None or isinstance(v["zeilen"], int)
        assert v["ergebnis"] in {"angenommen", "unter_schwelle", "keine_daten", "ausnahme"}
    # Kurswert der Attrappe (1.5) und Volumen (7) kommen nicht vor
    assert "1.5" not in json.dumps(a) and ":7" not in json.dumps(a)


def test_d12_schwelle(monkeypatch, caplog):
    res, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): 20})
    a = _einziges_audit(msgs)
    assert a["versuche"] == [{"versuch": "2y_explicit", "zeilen": 20, "ergebnis": "angenommen"}]
    assert len(res["SPY"]) == 20
    _, _, msgs = _run(monkeypatch, caplog, ["SPY"], {("SPY", "2y_explicit"): 19})
    a = _einziges_audit(msgs)
    assert a["versuche"][0] == {"versuch": "2y_explicit", "zeilen": 19, "ergebnis": "unter_schwelle"}
    assert a["ausgewaehlt"] == "1y_fallback"

