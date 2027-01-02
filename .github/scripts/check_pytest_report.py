#!/usr/bin/env python3
"""CI-Pruefung des pytest-JUnit-Berichts (Arbeitsmanifest §6, REVIEW-01 arbeitsmanifest).

Ein gruener Lauf soll bedeuten, dass die vorgesehenen Pruefungen tatsaechlich liefen:
  - mindestens MIN_EXECUTED ausgefuehrte (nicht uebersprungene) Tests,
  - jede Datei der festen Soll-Liste REQUIRED_FILES ist vorhanden (REVIEW-04),
  - jede Testdatei tests/test_*.py hat mindestens einen bestandenen Testfall im Bericht
    (Suite-Integritaet: keine Datei faellt still heraus oder wird nur uebersprungen;
    REVIEW-02, REVIEW-03),
  - uebersprungen nur Tests aus ALLOWED_SKIPS, gebunden an Modul UND Funktion (brauchen
    private Archiv-Snapshots, die CI nicht hat; lokal mit SNAPSHOT_DIR ausfuehren,
    Protokoll in den Pruefauftrag),
  - keine Fehler/Fehlschlaege (die pytest ohnehin meldet).
Ausgabe: Zaehlung je Kategorie (bestanden / uebersprungen / fehlgeschlagen).
Aufruf: python .github/scripts/check_pytest_report.py report.xml
"""
import glob
import os
import sys
import xml.etree.ElementTree as ET

MIN_EXECUTED = 100
REQUIRED_FILES = (  # feste Soll-Liste (REVIEW-04); neue Pflicht-Testdateien hier eintragen
    "test_briefing_schritt1.py",
    "test_briefing_schritt2.py",
    "test_briefing_schritt3s.py",
    "test_cot_data_quality.py",
    "test_d26_auswertung.py",
    "test_d26_schatten.py",
    "test_data_integrity.py",
    "test_dce_layer.py",
    "test_dce_public.py",
    "test_earnings_estimates_archive.py",
    "test_earnings_status.py",
    "test_kursverlauf_schatten.py",
    "test_leaderboard_meta.py",
    "test_options_leaderboard_scores.py",
    "test_regime.py",
    "test_session_gate.py",
)
ALLOWED_SKIPS = {  # (Modul laut JUnit-classname, Testfunktion)
    ("tests.test_briefing_schritt1", "test_t9_invariance_context_and_gates"),
    ("tests.test_briefing_schritt1", "test_t10_prompt_end_to_end"),
    ("tests.test_briefing_schritt2", "test_s8_archive_runs_would_be_canonical"),
}


def main(path, tests_dir="tests"):
    root = ET.parse(path).getroot()
    passed, skipped, failed = [], [], []
    modules_passed = set()
    for tc in root.iter("testcase"):
        cls = tc.get("classname", "")
        name = tc.get("name", "").split("[")[0]
        ident = f"{cls}::{tc.get('name', '')}"
        if tc.find("skipped") is not None:
            skipped.append(((cls, name), ident))
        elif tc.find("failure") is not None or tc.find("error") is not None:
            failed.append(ident)
        else:
            passed.append(ident)
            modules_passed.add(cls)
    print(f"bestanden: {len(passed)}  uebersprungen: {len(skipped)}  fehlgeschlagen: {len(failed)}")
    for _, ident in skipped:
        print(f"  uebersprungen: {ident}")
    bad = []
    if failed:
        bad.append(f"{len(failed)} fehlgeschlagen")
    if len(passed) < MIN_EXECUTED:
        bad.append(f"nur {len(passed)} ausgefuehrte Tests (Minimum {MIN_EXECUTED})")
    unexpected = sorted(ident for key, ident in skipped if key not in ALLOWED_SKIPS)
    if unexpected:
        bad.append("nicht zugelassene Skips: " + ", ".join(unexpected))
    files = sorted(glob.glob(os.path.join(tests_dir, "test_*.py")))
    absent = sorted(f for f in REQUIRED_FILES if not os.path.isfile(os.path.join(tests_dir, f)))
    if absent:
        bad.append("Pflicht-Testdateien fehlen: " + ", ".join(absent))
    expected = {os.path.splitext(f)[0].replace(os.sep, ".") for f in files}
    missing = sorted(m for m in expected if not any(s == m or s.startswith(m + ".") for s in modules_passed))
    print(f"Testdateien: {len(expected)}, mit bestandenem Test: {len(expected) - len(missing)}")
    if missing:
        bad.append("Testdateien ohne bestandenen Test im Bericht: " + ", ".join(missing))
    if bad:
        print("FEHLER: " + "; ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "report.xml",
                  sys.argv[2] if len(sys.argv) > 2 else "tests"))
