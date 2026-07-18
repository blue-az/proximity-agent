from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from domains.SensorAgents.ProximityAgent.service import ProximityAgentSystem


def test_missing_database_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(
        ProximityAgentSystem,
        "PROXIMITY_DB_PATH",
        tmp_path / "missing-proximity.db",
    )

    with pytest.raises(FileNotFoundError, match="Proximity database not found"):
        ProximityAgentSystem([])


def test_missing_session_fails_closed():
    system = ProximityAgentSystem([])

    with pytest.raises(KeyError, match="Session ID 999999 not found"):
        system.get_readings(999999)
