"""Zweitlauf-Schutz (#144, #184): Zustandstabelle, ohne Netz. Soll: Konzept Kursbereitschaft, Entwurf 3, Abschnitt 4."""
import copy
import os
import sys
from datetime import datetime, timezone

import pytest
import yaml

W = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(W, "tools"))
import lauf_noetig as ln  # noqa: E402

JETZT = datetime(2026, 12, 29, 4, 26, tzinfo=timezone.utc)      # Start von Lauf #440
GUT = {"meta": {"generated": "2026-12-29T04:10:00Z", "last_trading_day": "2026-12-28",
                "data_integrity": {"schema": "data_integrity/1", "flags": [],
                                   "lastRowIncomplete": {"us": {"n": 2, "of": 737, "sharePct": 0.3}, "spy": False}}}}


def mit(pfad, wert):
    m = copy.deepcopy(GUT)
    k = m["meta"]
    for p in pfad[:-1]:
        k = k[p]
    if wert is KeyError:
        del k[pfad[-1]]
    else:
        k[pfad[-1]] = wert
    return m


def test_zweitlauf_wie_440_nicht_noetig():
    assert ln.beurteilen(GUT, JETZT)[0] is False


US = ("data_integrity", "lastRowIncomplete", "us")


@pytest.mark.parametrize("pfad,wert", [
    (("generated",), "2026-12-28T21:29:59Z"), (("generated",), "2026-12-25T02:20:00Z"),
    (("generated",), None), (("generated",), "2026-12-29 04:10"), (("generated",), "2026-12-29T05:00:00Z"),
    (("generated",), KeyError),
    (("last_trading_day",), "2026-12-24"), (("last_trading_day",), "2026-12-29"), (("last_trading_day",), KeyError),
    (("data_integrity",), KeyError), (("data_integrity",), {}), (("data_integrity", "flags"), ["LAST_ROW_INCOMPLETE"]),
    (("data_integrity", "error"), "x"), (("data_integrity", "lastRowIncomplete"), None),
    (("data_integrity", "lastRowIncomplete", "spy"), True), (("data_integrity", "lastRowIncomplete", "spy"), None),
    (US + ("sharePct",), 1.1), (US + ("sharePct",), 26.9), (US + ("sharePct",), None),
    (US + ("sharePct",), float("nan")), (US + ("sharePct",), "0.3"), (US + ("sharePct",), True), (US + ("of",), 0)])
def test_jeder_zweifel_ergibt_noetig(pfad, wert):
    assert ln.beurteilen(mit(pfad, wert), JETZT)[0] is True


@pytest.mark.parametrize("master", [None, [], "x", {}, {"meta": None}])
def test_unlesbarer_master(master):
    assert ln.beurteilen(master, JETZT)[0] is True


def test_grenze_1_prozent_und_neuer_handelstag():
    assert ln.beurteilen(mit(US + ("sharePct",), 1.0), JETZT)[0] is False
    assert ln.beurteilen(GUT, datetime(2026, 12, 29, 21, 30, tzinfo=timezone.utc))[0] is True


@pytest.mark.parametrize("schalter,erzwingen,lesen,erwartet", [
    ("true", "", lambda: GUT, "false"), ("true", "false", lambda: GUT, "false"), ("true", "true", lambda: GUT, "true"),
    ("", "", lambda: GUT, "true"), ("true", "", lambda: 1 / 0, "true")])
def test_main(monkeypatch, tmp_path, capsys, schalter, erzwingen, lesen, erwartet):
    o = tmp_path / "o"
    monkeypatch.setenv("GITHUB_OUTPUT", str(o))
    monkeypatch.setenv("KURSBEREITSCHAFT", schalter)
    monkeypatch.setenv("ERZWINGEN", erzwingen)
    assert ln.main(lesen, JETZT) == 0
    assert o.read_text() == f"noetig={erwartet}\n"


def test_fehler_verraet_keine_kennungen(monkeypatch, capsys):
    monkeypatch.setenv("KURSBEREITSCHAFT", "true")
    monkeypatch.delenv("ERZWINGEN", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    def wirft():
        raise RuntimeError("https://api.cloudflare.com/accounts/GEHEIM")
    ln.main(wirft, JETZT)
    assert "GEHEIM" not in capsys.readouterr().out


def test_verdrahtung_im_workflow():
    wf = yaml.safe_load(open(os.path.join(W, ".github", "workflows", "market-aggregator.yml"), encoding="utf-8"))
    j = wf["jobs"]
    assert j["laufpruefung"]["needs"] == "session-gate" and j["laufpruefung"]["continue-on-error"] is True
    assert j["kursbereitschaft"]["needs"] == ["session-gate", "laufpruefung"]
    assert j["aggregate"]["needs"] == ["session-gate", "laufpruefung", "kursbereitschaft"]
    for n in ("kursbereitschaft", "aggregate"):
        b = j[n]["if"]
        assert "!cancelled()" in b and "needs.session-gate.outputs.ok == 'true'" in b
        assert "needs.laufpruefung.outputs.noetig != 'false'" in b
    assert "CF_API_TOKEN" not in str(j["kursbereitschaft"])
