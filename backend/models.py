# pyrefly: ignore [missing-import]
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class FeasibilityStatus(str, Enum):
    BUILDABLE = "Buildable"
    BUILDABLE_WITH_FIXES = "Buildable with Fixes"
    NON_BUILDABLE = "Non-Buildable"
    PENDING = "Pending"
    ERROR = "Error"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TechStack(BaseModel):
    frontend: List[str] = []
    backend: List[str] = []
    database: List[str] = []
    devops: List[str] = []
    languages: Dict[str, float] = {}   # language share
    primary_language: Optional[str] = None


class BuildCheck(BaseModel):
    name: str
    passed: bool
    message: str
    severity: str = "info"  # info, warning, or error


class Recommendation(BaseModel):
    type: str           # install, fix, config, or add_file
    title: str
    description: str
    command: Optional[str] = None
    effort: str = "Low"  # Low, Medium, or High


class MissingItem(BaseModel):
    """One missing package, file, env var, or config item from Docker output."""
    type: str           # package, file, env_var, system_dep, or config
    name: str
    description: str
    fix_command: Optional[str] = None


class RepoAnalysis(BaseModel):
    # Basic identity
    repo_url: str
    owner: str = ""
    repo_name: str = ""
    full_name: str = ""

    # Repo metadata
    description: Optional[str] = None
    stars: int = 0
    forks: int = 0
    open_issues: int = 0
    last_commit: Optional[str] = None
    created_at: Optional[str] = None
    license: Optional[str] = None
    topics: List[str] = []
    default_branch: str = "main"

    # Detected stack
    tech_stack: TechStack = Field(default_factory=TechStack)

    # Detected files
    dependency_files: List[str] = []
    build_files: List[str] = []
    ci_configs: List[str] = []
    has_dockerfile: bool = False
    has_readme: bool = False
    readme_length: int = 0

    # Build checks
    build_checks: List[BuildCheck] = []
    build_type: Optional[str] = None   # npm, pip, maven, gradle, make, cargo, go, docker

    # Docker results
    docker_attempted: bool = False
    docker_build_success: Optional[bool] = None
    docker_build_duration: Optional[float] = None   # seconds
    docker_timed_out: bool = False
    docker_exit_code: Optional[int] = None
    docker_log_snippet: Optional[str] = None        # last part of the build log
    missing_items: List[MissingItem] = []           # parsed from Docker output

    # Feasibility
    feasibility_score: float = 0.0
    feasibility_status: FeasibilityStatus = FeasibilityStatus.PENDING
    gaps: List[str] = []
    strengths: List[str] = []

    # Recommendations
    recommendations: List[Recommendation] = []
    estimated_effort: str = "Unknown"

    # Category
    category: str = "Unknown"  # Frontend, Backend, Fullstack, ML/AI, DevOps, Mobile, Library

    # Processing
    analyzed_at: Optional[str] = None
    error_message: Optional[str] = None


class AnalysisJob(BaseModel):
    job_id: str
    status: JobStatus = JobStatus.QUEUED
    total_repos: int = 0
    processed_repos: int = 0
    results: List[RepoAnalysis] = []
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None
    filename: Optional[str] = None
    error: Optional[str] = None

    @property
    def progress_pct(self) -> float:
        if self.total_repos == 0:
            return 0.0
        return round((self.processed_repos / self.total_repos) * 100, 1)

    model_config = {"arbitrary_types_allowed": True}


class StatsResponse(BaseModel):
    total_analyzed: int = 0
    buildable: int = 0
    buildable_with_fixes: int = 0
    non_buildable: int = 0
    errors: int = 0
    avg_feasibility_score: float = 0.0
    top_languages: Dict[str, int] = {}
    top_frameworks: Dict[str, int] = {}
    category_distribution: Dict[str, int] = {}
    build_type_distribution: Dict[str, int] = {}
    docker_success_rate: float = 0.0

