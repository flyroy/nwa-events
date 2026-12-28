from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "refresh.yml"


def test_weekly_schedule_avoids_top_of_hour():
    # GitHub delays and drops scheduled runs queued at :00; the 28 Dec 2026 run never fired.
    wf = yaml.safe_load(WF.read_text())
    on = wf.get("on", wf.get(True))
    crons = [s["cron"] for s in on["schedule"]]
    assert crons
    for cron in crons:
        minute = cron.split()[0]
        assert minute not in ("0", "00", "*"), cron
