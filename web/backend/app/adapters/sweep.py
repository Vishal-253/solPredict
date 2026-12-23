"""Bounded read-only adapter for the 2.1M-row Open-Meteo angle sweep with disposable SQLite index."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

import pandas as pd

from ..errors import ApiError
from ..settings import Settings
from .fs_utils import file_fingerprint

SWEEP_COLUMNS = [
    "timestamp_utc",
    "timestamp_geometry_utc",
    "rated_power_w",
    "tracker_angle_deg",
    "surface_tilt_deg",
    "surface_azimuth_deg",
    "poa_wm2",
    "cell_temp_c",
    "power_w",
    "power_pu",
    "closure_flag",
]


class SweepAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._db_ready_fp: str | None = None
        self._lru: dict[str, tuple[str, dict[str, Any] | None]] = {}

    def _sweep_path(self) -> Path:
        try:
            path = self.settings.resolve_safe(self.settings.sweeps_dir, "open_meteo.csv.gz")
        except ValueError as exc:
            raise ApiError(404, "invalid_resource", "Sweep resource is not permitted") from exc
        if not path.is_file():
            raise ApiError(503, "missing_artifact", "Open-Meteo angle sweep artifact is unavailable")
        return path

    def has_sweep(self) -> bool:
        try:
            path = self.settings.resolve_safe(self.settings.sweeps_dir, "open_meteo.csv.gz")
            return path.is_file()
        except ValueError:
            return False

    def _index_path(self) -> Path:
        return self.settings.cache_dir / "open_meteo_sweep.sqlite"

    def _ensure_index(self, path: Path, fp: str) -> Path | None:
        """Build a disposable SQLite index under web/.cache/ for O(log N) timestamp lookup."""
        db_path = self._index_path()
        with self._lock:
            if self._db_ready_fp == fp and db_path.is_file():
                return db_path
            try:
                self.settings.cache_dir.mkdir(parents=True, exist_ok=True)
                if db_path.is_file():
                    conn = sqlite3.connect(str(db_path))
                    try:
                        row = conn.execute("SELECT value FROM meta WHERE key = 'fingerprint'").fetchone()
                        if row and row[0] == fp:
                            self._db_ready_fp = fp
                            return db_path
                    except sqlite3.Error:
                        pass
                    finally:
                        conn.close()
                tmp_path = db_path.with_suffix(".sqlite.tmp")
                if tmp_path.exists():
                    tmp_path.unlink()
                conn = sqlite3.connect(str(tmp_path))
                try:
                    conn.execute("PRAGMA journal_mode=OFF")
                    conn.execute("PRAGMA synchronous=OFF")
                    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
                    conn.execute(
                        """
                        CREATE TABLE sweep (
                            timestamp_utc TEXT NOT NULL,
                            timestamp_geometry_utc TEXT,
                            rated_power_w REAL,
                            tracker_angle_deg REAL,
                            surface_tilt_deg REAL,
                            surface_azimuth_deg REAL,
                            poa_wm2 REAL,
                            cell_temp_c REAL,
                            power_w REAL,
                            power_pu REAL,
                            closure_flag INTEGER
                        )
                        """
                    )
                    for chunk in pd.read_csv(path, usecols=SWEEP_COLUMNS, chunksize=150_000):
                        chunk["timestamp_utc"] = pd.to_datetime(chunk["timestamp_utc"], utc=True).dt.strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        )
                        chunk["timestamp_geometry_utc"] = pd.to_datetime(
                            chunk["timestamp_geometry_utc"], utc=True
                        ).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                        chunk["closure_flag"] = chunk["closure_flag"].astype(int)
                        rows = chunk[SWEEP_COLUMNS].itertuples(index=False, name=None)
                        conn.executemany(
                            "INSERT INTO sweep VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            rows,
                        )
                    conn.execute("CREATE INDEX idx_sweep_ts ON sweep (timestamp_utc)")
                    conn.execute("INSERT INTO meta VALUES ('fingerprint', ?)", (fp,))
                    conn.commit()
                finally:
                    conn.close()
                tmp_path.replace(db_path)
                self._db_ready_fp = fp
                return db_path
            except Exception:
                # Cache is optional and disposable; fall back to bounded chunk scan.
                return None

    def get_timestamp(self, timestamp_utc: pd.Timestamp) -> dict[str, Any] | None:
        path = self._sweep_path()
        fp = file_fingerprint(path)
        key = timestamp_utc.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            cached = self._lru.get(key)
            if cached and cached[0] == fp:
                return cached[1]

        db_path = self._ensure_index(path, fp)
        result: dict[str, Any] | None = None
        if db_path is not None:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            try:
                rows = conn.execute(
                    """
                    SELECT timestamp_geometry_utc, rated_power_w, tracker_angle_deg,
                           surface_tilt_deg, surface_azimuth_deg, poa_wm2, cell_temp_c,
                           power_w, power_pu, closure_flag
                    FROM sweep
                    WHERE timestamp_utc = ?
                    ORDER BY tracker_angle_deg ASC
                    """,
                    (key,),
                ).fetchall()
            finally:
                conn.close()
            if rows:
                result = {
                    "timestamp_utc": timestamp_utc.tz_convert("UTC").isoformat(),
                    "timestamp_geometry_utc": pd.Timestamp(rows[0][0]).tz_convert("UTC").isoformat() if rows[0][0] else None,
                    "rated_power_w": float(rows[0][1]),
                    "points": [
                        {
                            "tracker_angle_deg": float(r[2]),
                            "surface_tilt_deg": float(r[3]),
                            "surface_azimuth_deg": float(r[4]),
                            "poa_wm2": float(r[5]),
                            "cell_temp_c": float(r[6]),
                            "power_w": float(r[7]),
                            "power_pu": float(r[8]),
                            "closure_flag": bool(r[9]),
                        }
                        for r in rows
                    ],
                }
        else:
            # Fallback chunk scan without loading whole sweep into memory
            matched: list[pd.DataFrame] = []
            for chunk in pd.read_csv(path, usecols=SWEEP_COLUMNS, chunksize=100_000):
                ts = pd.to_datetime(chunk["timestamp_utc"], utc=True)
                mask = ts == timestamp_utc.tz_convert("UTC")
                if mask.any():
                    matched.append(chunk.loc[mask].copy())
                elif matched:
                    break
            if matched:
                df = pd.concat(matched, ignore_index=True).sort_values("tracker_angle_deg")
                geom_ts = pd.to_datetime(df["timestamp_geometry_utc"].iloc[0], utc=True).isoformat()
                result = {
                    "timestamp_utc": timestamp_utc.tz_convert("UTC").isoformat(),
                    "timestamp_geometry_utc": geom_ts,
                    "rated_power_w": float(df["rated_power_w"].iloc[0]),
                    "points": [
                        {
                            "tracker_angle_deg": float(r.tracker_angle_deg),
                            "surface_tilt_deg": float(r.surface_tilt_deg),
                            "surface_azimuth_deg": float(r.surface_azimuth_deg),
                            "poa_wm2": float(r.poa_wm2),
                            "cell_temp_c": float(r.cell_temp_c),
                            "power_w": float(r.power_w),
                            "power_pu": float(r.power_pu),
                            "closure_flag": bool(r.closure_flag),
                        }
                        for r in df.itertuples(index=False)
                    ],
                }

        with self._lock:
            if len(self._lru) >= 128:
                oldest = next(iter(self._lru))
                del self._lru[oldest]
            self._lru[key] = (fp, result)
        return result
