"""
SQLite storage for AnalysisJob and RepoAnalysis.

Jobs and results survive restarts. WAL mode keeps reads and writes out of each other's way.
"""

import json
import logging
import os
import sqlite3
from typing import Dict

from models import AnalysisJob, JobStatus, RepoAnalysis

logger = logging.getLogger(__name__)

_DB_PATH: str = ""


# Connection helper

def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # safe for concurrent reads and writes
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# Lifecycle

def init_db(db_path: str) -> None:
    """Create tables and indexes when the database is first set up."""
    global _DB_PATH
    _DB_PATH = db_path

    conn = _connect()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id          TEXT PRIMARY KEY,
                status          TEXT NOT NULL DEFAULT 'queued',
                total_repos     INTEGER NOT NULL DEFAULT 0,
                processed_repos INTEGER NOT NULL DEFAULT 0,
                filename        TEXT,
                created_at      TEXT,
                completed_at    TEXT,
                error           TEXT
            );

            CREATE TABLE IF NOT EXISTS results (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id      TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
                result_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_results_job ON results(job_id);
        """)
        conn.commit()
    finally:
        conn.close()

    logger.info(f"[DB] Ready at {db_path}")


# Write operations

def persist_job(job: AnalysisJob) -> None:
    """Insert a job record the first time it is created."""
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO jobs
                (job_id, status, total_repos, processed_repos, filename, created_at, completed_at, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (job.job_id, job.status.value, job.total_repos, job.processed_repos,
             job.filename, job.created_at, job.completed_at, job.error),
        )
        conn.commit()
    finally:
        conn.close()


def update_job(job: AnalysisJob) -> None:
    """Update the job fields that can change over time."""
    conn = _connect()
    try:
        conn.execute(
            """
            UPDATE jobs
            SET status=?, total_repos=?, processed_repos=?, completed_at=?, error=?
            WHERE job_id=?
            """,
            (job.status.value, job.total_repos, job.processed_repos,
             job.completed_at, job.error, job.job_id),
        )
        conn.commit()
    finally:
        conn.close()


def persist_result(job_id: str, result: RepoAnalysis) -> None:
    """Add one repository result to a job."""
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO results (job_id, result_json) VALUES (?, ?)",
            (job_id, json.dumps(result.model_dump(), default=str)),
        )
        conn.commit()
    finally:
        conn.close()


# Read operations

def load_all_jobs() -> Dict[str, AnalysisJob]:
    """
    Rebuild jobs and results from the database.
    Called at startup to refill the in-memory JOBS map.
    """
    jobs: Dict[str, AnalysisJob] = {}

    conn = _connect()
    try:
        job_rows = conn.execute("SELECT * FROM jobs ORDER BY created_at").fetchall()

        for row in job_rows:
            job = AnalysisJob(
                job_id=row["job_id"],
                status=JobStatus(row["status"]),
                total_repos=row["total_repos"],
                processed_repos=row["processed_repos"],
                filename=row["filename"],
                created_at=row["created_at"],
                completed_at=row["completed_at"],
                error=row["error"],
            )

            result_rows = conn.execute(
                "SELECT result_json FROM results WHERE job_id=? ORDER BY id",
                (row["job_id"],),
            ).fetchall()

            for r_row in result_rows:
                try:
                    job.results.append(RepoAnalysis(**json.loads(r_row["result_json"])))
                except Exception as exc:
                    logger.warning(
                        f"[DB] Skipping malformed result for job {row['job_id']}: {exc}"
                    )

            jobs[row["job_id"]] = job

    finally:
        conn.close()

    logger.info(f"[DB] Restored {len(jobs)} job(s) from database")
    return jobs
