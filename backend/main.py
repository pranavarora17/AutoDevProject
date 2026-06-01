"""
AutoDev Intelligence — FastAPI Backend
Main application entry point.
"""

import os
import uuid
import logging
import threading
import uvicorn
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from config import (
    UPLOAD_DIR, RESULTS_DIR, MAX_REPOS_PER_JOB,
    ENABLE_DOCKER, DOCKER_TIMEOUT, DOCKER_MEMORY_LIMIT, DOCKER_CPU_LIMIT,
    GITHUB_TOKEN,
)
from models import AnalysisJob, JobStatus, RepoAnalysis, FeasibilityStatus, StatsResponse
from modules.input_processor import process_input_file
from modules.github_scraper import scrape_repository
from modules.tech_stack_identifier import detect_tech_stack, classify_project_category
from modules.build_engine import run_build_checks
from modules.docker_runner import run_docker_build
from modules.error_parser import parse_build_output
from modules.feasibility_analyzer import analyze_feasibility
from modules.recommendation_engine import generate_recommendations, estimate_effort
from modules.output_generator import export_excel, export_json
from modules import db

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Jobs kept in memory: job_id -> AnalysisJob
JOBS: Dict[str, AnalysisJob] = {}
JOBS_LOCK = threading.Lock()

# Repos processed in parallel per job
ANALYSIS_WORKERS = int(os.getenv("ANALYSIS_WORKERS", "3"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Set up SQLite and reload saved jobs when the app starts."""
    db.init_db(os.path.join(RESULTS_DIR, "autodev.db"))
    restored = db.load_all_jobs()
    with JOBS_LOCK:
        JOBS.update(restored)
    logger.info(f"Startup complete — {len(restored)} job(s) restored from database")
    yield


app = FastAPI(
    title="AutoDev Intelligence API",
    description="GitHub Repository Analyzer & Build Feasibility Engine",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def analyze_single_repo(owner: str, repo_name: str, repo_url: str) -> RepoAnalysis:
    analysis = RepoAnalysis(
        repo_url=repo_url,
        owner=owner,
        repo_name=repo_name,
        full_name=f"{owner}/{repo_name}",
    )
    try:
        scraped = scrape_repository(owner, repo_name)
        if scraped is None:
            analysis.feasibility_status = FeasibilityStatus.ERROR
            analysis.error_message = "Repository not found or access denied"
            return analysis

        meta = scraped.get("metadata", {})
        analysis.description = meta.get("description")
        analysis.stars = meta.get("stars", 0)
        analysis.forks = meta.get("forks", 0)
        analysis.open_issues = meta.get("open_issues", 0)
        analysis.last_commit = meta.get("last_commit")
        analysis.created_at = meta.get("created_at")
        analysis.license = meta.get("license")
        analysis.topics = meta.get("topics", [])
        analysis.default_branch = meta.get("default_branch", "main")
        analysis.has_readme = scraped.get("has_readme", False)
        analysis.readme_length = scraped.get("readme_length", 0)
        analysis.has_dockerfile = scraped.get("has_dockerfile", False)
        analysis.dependency_files = scraped.get("dependency_files", [])
        analysis.ci_configs = scraped.get("ci_configs", [])

        tech_stack = detect_tech_stack(scraped)
        analysis.tech_stack = tech_stack
        analysis.category = classify_project_category(tech_stack, scraped.get("file_paths", []))

        build_checks, build_type = run_build_checks(scraped, analysis.dependency_files)
        analysis.build_checks = build_checks
        analysis.build_type = build_type
        analysis.build_files = scraped.get("build_files", [])

        docker_success: Optional[bool] = None
        docker_timed_out = False
        missing_items = []

        if ENABLE_DOCKER:
            branch = meta.get("default_branch", "main")
            logger.info(f"[Docker] Starting build for {owner}/{repo_name}")
            docker_result = run_docker_build(
                owner=owner,
                repo=repo_name,
                branch=branch,
                build_type=build_type,
                file_paths=scraped.get("file_paths", []),
                token=GITHUB_TOKEN,
                timeout=DOCKER_TIMEOUT,
                memory_limit=DOCKER_MEMORY_LIMIT,
                cpu_limit=DOCKER_CPU_LIMIT,
            )
            analysis.docker_attempted = docker_result.attempted
            analysis.docker_build_success = docker_result.success if docker_result.attempted else None
            analysis.docker_build_duration = docker_result.duration_s
            analysis.docker_timed_out = docker_result.timed_out
            analysis.docker_exit_code = docker_result.exit_code
            analysis.docker_log_snippet = docker_result.log[-2000:] if docker_result.log else None

            docker_success = docker_result.success if docker_result.attempted else None
            docker_timed_out = docker_result.timed_out

            if docker_result.attempted and not docker_result.success and docker_result.log:
                missing_items = parse_build_output(docker_result.log)
                analysis.missing_items = missing_items

        score, status, gaps, strengths = analyze_feasibility(
            scraped_data=scraped,
            build_checks=build_checks,
            tech_stack=tech_stack,
            dep_files=analysis.dependency_files,
            build_type=build_type,
            docker_success=docker_success,
            docker_timed_out=docker_timed_out,
            missing_items=missing_items,
        )
        analysis.feasibility_score = score
        analysis.feasibility_status = status
        analysis.gaps = gaps
        analysis.strengths = strengths

        recs = generate_recommendations(
            feasibility_status=status,
            build_type=build_type,
            build_checks=build_checks,
            tech_stack=tech_stack,
            dep_files=analysis.dependency_files,
            gaps=gaps,
            scraped_data=scraped,
        )
        analysis.recommendations = recs
        analysis.estimated_effort = estimate_effort(recs, status)
        analysis.analyzed_at = datetime.utcnow().isoformat()

    except Exception as e:
        logger.exception(f"Error analyzing {owner}/{repo_name}: {e}")
        analysis.feasibility_status = FeasibilityStatus.ERROR
        analysis.error_message = str(e)

    return analysis


def run_job(job_id: str, repos: List[tuple]):
    with JOBS_LOCK:
        JOBS[job_id].status = JobStatus.RUNNING
        JOBS[job_id].total_repos = len(repos)
    with JOBS_LOCK:
        snap = JOBS[job_id].model_copy()
    db.update_job(snap)                  # save running state

    logger.info(
        f"[Job {job_id}] Starting {len(repos)} repo(s) with "
        f"{ANALYSIS_WORKERS} parallel worker(s)"
    )

    def _analyse_and_persist(owner: str, repo_name: str) -> RepoAnalysis:
        repo_url = f"https://github.com/{owner}/{repo_name}"
        logger.info(f"[Job {job_id}] → Analyzing {owner}/{repo_name}")
        result = analyze_single_repo(owner, repo_name, repo_url)
        with JOBS_LOCK:
            JOBS[job_id].results.append(result)
            JOBS[job_id].processed_repos += 1
            job_snap = JOBS[job_id].model_copy()
        db.persist_result(job_id, result)       # save new result
        db.update_job(job_snap)                 # save progress
        logger.info(
            f"[Job {job_id}] ✓ Done {owner}/{repo_name} "
            f"({JOBS[job_id].processed_repos}/{len(repos)})"
        )
        return result

    with ThreadPoolExecutor(max_workers=ANALYSIS_WORKERS) as pool:
        futures = {
            pool.submit(_analyse_and_persist, owner, repo_name): (owner, repo_name)
            for owner, repo_name in repos
        }
        for future in as_completed(futures):
            owner, repo_name = futures[future]
            try:
                future.result()
            except Exception as exc:
                logger.exception(
                    f"[Job {job_id}] Unhandled error for {owner}/{repo_name}: {exc}"
                )

    with JOBS_LOCK:
        JOBS[job_id].status = JobStatus.COMPLETED
        JOBS[job_id].completed_at = datetime.utcnow().isoformat()
        # Copy results while the lock is held to avoid races
        results_snapshot = list(JOBS[job_id].results)
    with JOBS_LOCK:
        snap = JOBS[job_id].model_copy()
    db.update_job(snap)                  # save completed state

    # Write export files
    try:
        excel_path = os.path.join(RESULTS_DIR, f"{job_id}.xlsx")
        json_path = os.path.join(RESULTS_DIR, f"{job_id}.json")
        export_excel(results_snapshot, excel_path)
        export_json(results_snapshot, json_path)
        logger.info(f"[Job {job_id}] Exports saved")
    except Exception as e:
        logger.warning(f"[Job {job_id}] Export failed: {e}")


# Routes

@app.get("/api/health")
def health():
    docker_ok = False
    try:
        import docker as docker_sdk
        c = docker_sdk.from_env(timeout=3)
        c.ping()
        docker_ok = True
    except Exception:
        pass
    return {
        "status": "ok",
        "version": "2.0.0",
        "docker_available": docker_ok,
        "docker_enabled": ENABLE_DOCKER,
        "github_token_set": bool(GITHUB_TOKEN),
        "analysis_workers": ANALYSIS_WORKERS,
    }


@app.get("/api/docker/containers")
def list_docker_containers():
    """
    List all AutoDev-related Docker containers (running or stopped).
    Useful for monitoring active sandbox builds.
    """
    try:
        import docker as docker_sdk
        client = docker_sdk.from_env(timeout=5)
        client.ping()
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Docker daemon not reachable: {e}"
        )

    containers = client.containers.list(all=True)
    autodev_containers = [
        c for c in containers
        if any(name.lstrip("/").startswith("autodev-") for name in c.attrs.get("Names", [c.name]))
        or (c.image.tags and any("autodev-" in t for t in c.image.tags))
    ]

    return {
        "total": len(autodev_containers),
        "containers": [
            {
                "id": c.short_id,
                "name": c.name,
                "status": c.status,
                "image": c.image.tags[0] if c.image.tags else c.image.short_id,
                "created": c.attrs.get("Created", "")[:19],
                "ports": c.ports,
            }
            for c in autodev_containers
        ],
    }


@app.post("/api/upload")
async def upload_file(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    """Upload an Excel/CSV file and start analysis."""
    allowed = {".xlsx", ".xls", ".csv"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{suffix}'. Use .xlsx or .csv")

    job_id = str(uuid.uuid4())
    save_path = os.path.join(UPLOAD_DIR, f"{job_id}{suffix}")

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    try:
        valid_repos, invalid_urls, total_found = process_input_file(save_path)
    except Exception as e:
        os.remove(save_path)
        raise HTTPException(status_code=422, detail=f"Could not parse file: {e}")

    if not valid_repos:
        os.remove(save_path)
        raise HTTPException(status_code=422, detail="No valid GitHub repository URLs found in the file.")

    # Respect the per-job repo limit
    if len(valid_repos) > MAX_REPOS_PER_JOB:
        logger.warning(f"[Job {job_id}] {len(valid_repos)} repos requested; capping at {MAX_REPOS_PER_JOB}")
        valid_repos = valid_repos[:MAX_REPOS_PER_JOB]

    job = AnalysisJob(
        job_id=job_id,
        total_repos=len(valid_repos),
        filename=file.filename,
    )
    with JOBS_LOCK:
        JOBS[job_id] = job
    db.persist_job(job)                  # save new job

    background_tasks.add_task(run_job, job_id, valid_repos)

    return {
        "job_id": job_id,
        "total_repos": len(valid_repos),
        "invalid_urls": invalid_urls[:10],
        "message": f"Analysis started for {len(valid_repos)} repositories.",
    }


@app.get("/api/job/{job_id}/status")
def get_job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job_id,
        "status": job.status.value,
        "total_repos": job.total_repos,
        "processed_repos": job.processed_repos,
        "progress_pct": job.progress_pct,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }


@app.get("/api/job/{job_id}/results")
def get_job_results(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job_id,
        "status": job.status.value,
        "total_repos": job.total_repos,
        "processed_repos": job.processed_repos,
        "results": [r.model_dump() for r in job.results],
    }


@app.get("/api/job/{job_id}/export/excel")
def download_excel(job_id: str):
    path = os.path.join(RESULTS_DIR, f"{job_id}.xlsx")
    if not os.path.exists(path):
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status != JobStatus.COMPLETED:
            raise HTTPException(status_code=400, detail="Job not yet completed")
        try:
            export_excel(job.results, path)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"autodev_report_{job_id[:8]}.xlsx",
    )


@app.get("/api/job/{job_id}/export/json")
def download_json(job_id: str):
    path = os.path.join(RESULTS_DIR, f"{job_id}.json")
    if not os.path.exists(path):
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status != JobStatus.COMPLETED:
            raise HTTPException(status_code=400, detail="Job not yet completed")
        try:
            export_json(job.results, path)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    return FileResponse(path, media_type="application/json",
                        filename=f"autodev_results_{job_id[:8]}.json")


@app.get("/api/jobs")
def list_jobs():
    with JOBS_LOCK:
        return [
            {
                "job_id": jid,
                "status": j.status.value,
                "filename": j.filename,
                "total_repos": j.total_repos,
                "processed_repos": j.processed_repos,
                "created_at": j.created_at,
            }
            for jid, j in sorted(JOBS.items(), key=lambda x: x[1].created_at, reverse=True)
        ]


@app.get("/api/stats", response_model=StatsResponse)
def get_stats():
    """Aggregate statistics across all completed jobs."""
    all_results: List[RepoAnalysis] = []
    with JOBS_LOCK:
        for job in JOBS.values():
            if job.status == JobStatus.COMPLETED:
                all_results.extend(job.results)

    if not all_results:
        return StatsResponse()

    lang_counts: Dict[str, int] = {}
    fw_counts: Dict[str, int] = {}
    cat_counts: Dict[str, int] = {}
    bt_counts: Dict[str, int] = {}

    for r in all_results:
        for lang in r.tech_stack.languages:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
        for fw in r.tech_stack.frontend + r.tech_stack.backend:
            fw_counts[fw] = fw_counts.get(fw, 0) + 1
        cat = r.category or "Unknown"
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        if r.build_type:
            bt_counts[r.build_type] = bt_counts.get(r.build_type, 0) + 1

    total = len(all_results)
    docker_attempted = [r for r in all_results if r.docker_attempted]
    docker_success_rate = 0.0
    if docker_attempted:
        docker_success_rate = round(
            sum(1 for r in docker_attempted if r.docker_build_success) / len(docker_attempted) * 100, 1
        )

    return StatsResponse(
        total_analyzed=total,
        buildable=sum(1 for r in all_results if r.feasibility_status == FeasibilityStatus.BUILDABLE),
        buildable_with_fixes=sum(1 for r in all_results if r.feasibility_status == FeasibilityStatus.BUILDABLE_WITH_FIXES),
        non_buildable=sum(1 for r in all_results if r.feasibility_status == FeasibilityStatus.NON_BUILDABLE),
        errors=sum(1 for r in all_results if r.feasibility_status == FeasibilityStatus.ERROR),
        avg_feasibility_score=round(sum(r.feasibility_score for r in all_results) / total, 1),
        top_languages=dict(sorted(lang_counts.items(), key=lambda x: -x[1])[:10]),
        top_frameworks=dict(sorted(fw_counts.items(), key=lambda x: -x[1])[:10]),
        category_distribution=cat_counts,
        build_type_distribution=bt_counts,
        docker_success_rate=docker_success_rate,
    )


# Frontend serving
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(FRONTEND_DIR):
    # Mount each folder only if it exists.
    css_dir = os.path.join(FRONTEND_DIR, "css")
    js_dir  = os.path.join(FRONTEND_DIR, "js")
    if os.path.isdir(css_dir):
        app.mount("/static", StaticFiles(directory=css_dir), name="css")
    if os.path.isdir(js_dir):
        app.mount("/js", StaticFiles(directory=js_dir), name="js")

    @app.get("/", include_in_schema=False)
    def serve_frontend():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
