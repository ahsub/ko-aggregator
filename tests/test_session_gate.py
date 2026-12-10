"""Session-Schranke im Workflow market-aggregator.yml (SUITE №85 Phase 1 Teil 1).

Liest das Skript des Schritts `gate` im Job `session-gate` wörtlich aus der
Workflow-Datei und führt es mit einem nachgebildeten `date` aus (feste Uhrzeit
über FAKE_NOW). Kein Netz, keine GitHub-Umgebung.

Geprüft:
  - workflow_dispatch innerhalb des Fensters Mo–Fr 13:00–21:30 UTC -> ok=false
    (Winter- und Sommerzeit, u. a. Watchdog-Termin 13:45 UTC), mit Warnung im Log.
  - workflow_dispatch außerhalb (Watchdog 04:15 UTC, nach 21:30 UTC, Wochenende) -> ok=true.
  - schedule verhält sich wie vor der Änderung (Regression).
  - Fenstergrenzen 12:59 / 13:00 / 21:30 / 21:31 UTC.
  - Soll "nach Sitzungsende" = nach Fensterende 21:30 UTC (Praezisierung nach
    REVIEW-01): Dispatches zwischen NYSE-Schluss (20:00 Sommer / 21:00 Winter)
    und 21:30 UTC bleiben gesperrt.
  - Protokollzeile nennt das Ereignis aus EVENT_NAME.
  - andere Ereignisse sind nicht betroffen.

Aufruf: pytest tests/test_session_gate.py -v
"""
import os
import subprocess
import tempfile
import textwrap

import pytest
import yaml

WF = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "market-aggregator.yml")


def _gate_script():
    with open(WF, encoding="utf-8") as f:
        wf = yaml.safe_load(f)
    steps = wf["jobs"]["session-gate"]["steps"]
    step = next(s for s in steps if s.get("id") == "gate")
    return step["run"], step.get("env", {})


def _run(event, now_iso):
    script, env_tpl = _gate_script()
    # GitHub-Ausdrücke wie im Runner ersetzen
    script = script.replace("${{ github.event_name }}", event)
    with tempfile.TemporaryDirectory() as tmp:
        stub = os.path.join(tmp, "date")
        with open(stub, "w") as f:
            f.write(textwrap.dedent("""\
                #!/bin/bash
                exec /bin/date -d "$FAKE_NOW" "$@"
                """))
        os.chmod(stub, 0o755)
        out_file = os.path.join(tmp, "out")
        open(out_file, "w").close()
        env = {
            "PATH": tmp + ":/usr/bin:/bin",
            "FAKE_NOW": now_iso,
            "GITHUB_OUTPUT": out_file,
        }
        for k, v in env_tpl.items():
            env[k] = str(v).replace("${{ github.event_name }}", event)
        r = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        with open(out_file) as f:
            out = f.read()
    ok = [l.split("=", 1)[1] for l in out.splitlines() if l.startswith("ok=")]
    assert len(ok) == 1, out
    return ok[0] == "true", r.stdout


CASES = [
    # (Ereignis, Zeitpunkt UTC, erwartet ok)
    ("workflow_dispatch", "2026-12-14T15:00:00Z", False),  # Mo, Winter, mitten in der Sitzung
    ("workflow_dispatch", "2026-12-14T13:45:00Z", False),  # Mo, Watchdog-Termin Winter (vor Sitzung, im Fenster)
    ("workflow_dispatch", "2026-07-07T13:45:00Z", False),  # Di, Watchdog-Termin Sommer (Sitzung läuft)
    ("workflow_dispatch", "2026-07-07T19:59:00Z", False),  # Sommer, kurz vor Schluss
    ("workflow_dispatch", "2026-12-15T04:15:00Z", True),   # Di, Watchdog 04:15 UTC
    ("workflow_dispatch", "2026-12-14T22:00:00Z", True),   # Mo, nach Sitzungsende
    ("workflow_dispatch", "2026-12-12T15:00:00Z", True),   # Sa
    ("workflow_dispatch", "2026-12-13T15:00:00Z", True),   # So
    ("workflow_dispatch", "2026-12-14T12:59:00Z", True),   # Grenze
    ("workflow_dispatch", "2026-12-14T13:00:00Z", False),  # Grenze
    ("workflow_dispatch", "2026-12-14T21:30:00Z", False),  # Grenze
    ("workflow_dispatch", "2026-12-14T21:31:00Z", True),   # Grenze
    # Zwischen NYSE-Schluss und Fensterende bewusst gesperrt (Praezisierung nach REVIEW-01):
    ("workflow_dispatch", "2026-07-07T20:01:00Z", False),  # Sommer, 1 min nach Schluss 20:00 UTC
    ("workflow_dispatch", "2026-07-07T21:00:00Z", False),  # Sommer, 1 h nach Schluss
    ("workflow_dispatch", "2026-12-14T21:01:00Z", False),  # Winter, 1 min nach Schluss 21:00 UTC
    ("workflow_dispatch", "2026-12-14T21:29:00Z", False),  # Winter, kurz vor Fensterende
    ("workflow_dispatch", "2026-07-07T21:31:00Z", True),   # Sommer, erster freigegebener Zeitpunkt
    ("schedule", "2026-12-14T15:00:00Z", False),           # Regression
    ("schedule", "2026-12-14T22:00:00Z", True),            # Regression, planmäßig
    ("schedule", "2026-12-03T21:23:43Z", False),           # Regression, Lauf 47206150805
    ("push", "2026-12-14T15:00:00Z", True),                # nicht betroffen
]


@pytest.mark.parametrize("event,now,want", CASES)
def test_session_gate(event, now, want):
    ok, log = _run(event, now)
    assert ok is want, f"{event} {now}: ok={ok}, erwartet {want}\n{log}"
    assert f"Session-Schranke: event={event} " in log
    if not want:
        assert "::warning::" in log and f"event={event}" in log
