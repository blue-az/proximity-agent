"""
ProximityAgent Domain Service

Loads hip-recovery distance data from proximity.db.
Provides data access for distance-based biomechanical analysis.
"""

import copy
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from domains.base import BaseDomain
from domains.dto import Tool


class ProximityAgentSystem(BaseDomain):
    """
    ProximityAgent Domain - Hip Recovery Distance Analysis

    This domain provides tools for analyzing ultrasonic distance sensor data
    capturing shoulder-to-knee flexion depth.

    Data Source:
    - proximity.db: SQLite database with sessions and raw distance readings.
    """

    # Database path
    PROXIMITY_DB_PATH = Path(__file__).parent / "data" / "proximity.db"

    def __init__(self, tools: List[Tool]):
        super().__init__(tools)
        self.master_database = self._load_data()
        self.database = copy.deepcopy(self.master_database)

    def reset_database(self):
        """Reset database to original state."""
        self.database = copy.deepcopy(self.master_database)
        return True

    def _load_data(self) -> Dict[str, Any]:
        """
        Load Proximity data from proximity.db.

        Returns:
            Dict containing:
            - sessions_df: DataFrame with session info
            - readings_df: DataFrame with raw distance samples
            - metadata: Domain information
        """
        db = {}
        db_path = self.PROXIMITY_DB_PATH

        if not db_path.exists():
            raise FileNotFoundError(f"Proximity database not found: {db_path}")

        conn = sqlite3.connect(str(db_path))

        try:
            # Load sessions
            sessions_df = pd.read_sql("SELECT * FROM sessions ORDER BY id DESC", conn)
            db["sessions_df"] = sessions_df

            # Load latest readings by default
            readings_df = pd.read_sql("SELECT * FROM readings ORDER BY id", conn)
            db["readings_df"] = readings_df

            # Metadata
            db["metadata"] = {
                "domain": "ProximityAgent",
                "description": "Hip recovery flexion analysis",
                "data_source": str(db_path),
                "num_sessions": len(sessions_df),
                "num_readings": len(readings_df),
            }

        finally:
            conn.close()

        return db

    def get_readings(self, session_id: int = None) -> pd.DataFrame:
        """Get readings for a specific session."""
        if session_id is None:
            return self.database["readings_df"].copy()
        if session_id not in set(self.database["sessions_df"]["id"].tolist()):
            raise KeyError(f"Session ID {session_id} not found in proximity database")
        df = self.database["readings_df"]
        return df[df['session_id'] == session_id].copy()

    def get_metadata(self) -> Dict[str, Any]:
        """Helper method to get domain metadata."""
        return self.database["metadata"].copy()
