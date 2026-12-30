"""A temporary ledger with a number of calls. No test writes to the committed one."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

FIRST_CALL = datetime(2026, 12, 22, 18, 30, tzinfo=UTC)


def write_ledger(path: Path, settled: int, unsettled: int = 0) -> None:
    """Write calls of 100 micro-USD each, one second apart, with the settled ones first."""
    calls = [
        {
            "at": (FIRST_CALL + timedelta(seconds=number)).isoformat().replace("+00:00", "Z"),
            "model_id": "profile-a",
            "budget_alert": "",
            "input_tokens": 100,
            "output_tokens": 0,
            "cost_micro_usd": 100,
            "settled": number < settled,
        }
        for number in range(settled + unsettled)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"calls": calls}, indent=2) + "\n", encoding="utf-8", newline="\n")
