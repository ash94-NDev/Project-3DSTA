from __future__ import annotations

import pandas as pd

from sentinel import anomalies, pipeline


def test_pipeline_builds_track_b_tables_and_keeps_legacy_alarm_lines(
    monkeypatch, tmp_path
):
    raw_path = tmp_path / "raw" / "sg_sensor_logs.txt"
    timestamp = pd.Timestamp("2026-11-12 05:40:00")
    line_table = pd.DataFrame(
        [
            {
                "seq": 1,
                "line_number": 1,
                "timestamp": timestamp,
                "level": "WARNING",
                "source": "temp_file",
                "message": "observed high temperature",
                "location": "Tuas",
                "raw_line": "original warning line",
            }
        ]
    )
    grid = pd.DataFrame(
        [
            {
                "timestamp": timestamp,
                "station": "Tuas",
                "temp_c": 30.0,
                "was_filled": False,
            }
        ]
    )
    rejected = pd.DataFrame(columns=["line_number", "raw_line", "reason"])
    calls = []

    def fake_build_tables(path):
        calls.append(path)
        return line_table, grid, rejected

    monkeypatch.setattr(pipeline, "build_tables", fake_build_tables)

    lines, clean = pipeline._load_pipeline_inputs(raw_path)

    assert calls == [raw_path]
    assert lines is line_table
    assert lines.loc[0, "raw_line"] == "original warning line"
    assert "was_filled" not in clean
    assert clean.loc[0, "temp_c"] == 30.0

    legacy = anomalies.legacy_alarms(lines)
    assert legacy.to_dict("records") == [
        {
            "timestamp": timestamp,
            "station": "Tuas",
            "level": "WARNING",
            "source": "temp_file",
            "message": "observed high temperature",
        }
    ]
