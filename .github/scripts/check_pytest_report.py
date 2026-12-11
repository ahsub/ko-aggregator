#!/usr/bin/env python3
"""CI-Pruefung des pytest-JUnit-Berichts (Arbeitsmanifest §6, REVIEW-01 arbeitsmanifest).

Ein gruener Lauf soll bedeuten, dass die vorgesehenen Pruefungen tatsaechlich liefen:
  - mindestens MIN_EXECUTED ausgefuehrte (nicht uebersprungene) Tests,
  - uebersprungen nur Tests aus ALLOWED_SKIPS (brauchen private Archiv-Snapshots, die CI
    nicht hat; lokal mit SNAPSHOT_DIR ausfuehren, Protokoll in den Pruefauftrag),
  - keine Fehler/Fehlschlaege (die pytest ohnehin meldet).
Ausgabe: Zaehlung je Kategorie (bestanden / uebersprungen / fehlgeschlagen).
Aufruf: python .github/scripts/check_pytest_report.py report.xml
"""
import sys
import xml.etree.ElementTree as ET

MIN_EXECUTED = 100
ALLOWED_SKIPS = {
    "test_t9_invariance_context_and_gates",    # tests/test_briefing_schritt1.py
    "test_t10_prompt_end_to_end",              # tests/test_briefing_schritt1.py
    "test_s8_archive_runs_would_be_canonical", # tests/test_briefing_schritt2.py
}


def main(path):
    root = ET.parse(path).getroot()
    passed, skipped, failed = [], [], []
    for tc in root.iter("testcase"):
        name = tc.get("name", "").split("[")[0]
        ident = f"{tc.get('classname', '')}::{tc.get('name', '')}"
        if tc.find("skipped") is not None:
            skipped.append((name, ident))
        elif tc.find("failure") is not None or tc.find("error") is not None:
            failed.append(ident)
        else:
            passed.append(ident)
    print(f"bestanden: {len(passed)}  uebersprungen: {len(skipped)}  fehlgeschlagen: {len(failed)}")
    for _, ident in skipped:
        print(f"  uebersprungen: {ident}")
    bad = []
    if failed:
        bad.append(f"{len(failed)} fehlgeschlagen")
    if len(passed) < MIN_EXECUTED:
        bad.append(f"nur {len(passed)} ausgefuehrte Tests (Minimum {MIN_EXECUTED})")
    unexpected = sorted(ident for name, ident in skipped if name not in ALLOWED_SKIPS)
    if unexpected:
        bad.append("nicht zugelassene Skips: " + ", ".join(unexpected))
    if bad:
        print("FEHLER: " + "; ".join(bad))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "report.xml"))
