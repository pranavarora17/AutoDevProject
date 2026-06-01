"""
Feasibility scoring helpers.

Scores and classifies each repository as Buildable, Buildable with Fixes, or Non-Buildable.
"""

from typing import Dict, List, Any, Tuple, Optional
from models import BuildCheck, FeasibilityStatus, TechStack, MissingItem
from config import SCORE_BUILDABLE, SCORE_FIXABLE


def _score_component(
    checks: List[BuildCheck],
    dep_files: List[str],
    has_dockerfile: bool,
    has_readme: bool,
    has_ci: bool,
    readme_length: int,
    tech_stack: TechStack,
    build_type: str,
    scraped_meta: Dict,
    docker_success: Optional[bool],
    docker_timed_out: bool,
    missing_items: List[MissingItem],
) -> Tuple[float, List[str], List[str]]:
    """Compute a score from 0 to 100 and collect gaps and strengths."""
    score = 0.0
    gaps: List[str] = []
    strengths: List[str] = []

    if dep_files:
        score += 20
        strengths.append(f"Dependency files found ({len(dep_files)})")
    else:
        gaps.append("No dependency/build files detected")

    if build_type:
        score += 15
        strengths.append(f"Build system detected: {build_type}")
    else:
        gaps.append("No recognized build system")

    if has_readme and readme_length > 500:
        score += 10
        strengths.append("Detailed README available")
    elif has_readme:
        score += 5
        gaps.append("README exists but is minimal")
    else:
        gaps.append("No README documentation")

    if has_ci:
        score += 5
        strengths.append("CI/CD pipeline configured")
    else:
        gaps.append("No CI/CD configuration")

    total_techs = len(tech_stack.frontend) + len(tech_stack.backend)
    if total_techs >= 2:
        score += 10
        strengths.append(f"Tech stack identified ({total_techs} technologies)")
    elif total_techs == 1:
        score += 5
    else:
        gaps.append("Technology stack could not be identified")

    error_checks = [c for c in checks if not c.passed and c.severity == "error"]
    warning_checks = [c for c in checks if not c.passed and c.severity == "warning"]
    if not error_checks and not warning_checks:
        score += 5
        strengths.append("All static build checks passed")
    elif not error_checks:
        score += 2
        for w in warning_checks[:2]:
            gaps.append(f"Warning: {w.name} — {w.message}")
    else:
        for e in error_checks[:2]:
            gaps.append(f"Build check failed: {e.name} — {e.message}")

    if docker_success is True:
        score += 30
        strengths.append("Docker sandbox build succeeded")
    elif docker_timed_out:
        gaps.append("Docker build timed out (unable to determine buildability)")
    elif docker_success is False:
        if missing_items:
            gaps.append(f"Docker build failed — {len(missing_items)} issue(s) found")
            for item in missing_items[:3]:
                gaps.append(f"  {item.description}")
        else:
            gaps.append("Docker sandbox build failed")
    else:
        if has_dockerfile:
            score += 15
            strengths.append(
                "Dockerfile present — containerisation ready "
                "(full sandbox credit available when Docker is enabled)"
            )

    if (scraped_meta or {}).get("archived"):
        score = max(0, score - 20)
        gaps.append("Repository is archived")

    return min(score, 100.0), gaps, strengths


def analyze_feasibility(
    scraped_data: Dict[str, Any],
    build_checks: List[BuildCheck],
    tech_stack: TechStack,
    dep_files: List[str],
    build_type: Optional[str],
    docker_success: Optional[bool] = None,
    docker_timed_out: bool = False,
    missing_items: Optional[List[MissingItem]] = None,
) -> Tuple[float, FeasibilityStatus, List[str], List[str]]:
    """Return score, status, gaps, and strengths."""
    meta = scraped_data.get("metadata") or {}
    has_dockerfile = scraped_data.get("has_dockerfile", False)
    has_readme = scraped_data.get("has_readme", False)
    has_ci = bool(scraped_data.get("ci_configs"))
    readme_length = scraped_data.get("readme_length", 0)

    score, gaps, strengths = _score_component(
        checks=build_checks,
        dep_files=dep_files,
        has_dockerfile=has_dockerfile,
        has_readme=has_readme,
        has_ci=has_ci,
        readme_length=readme_length,
        tech_stack=tech_stack,
        build_type=build_type or "",
        scraped_meta=meta,
        docker_success=docker_success,
        docker_timed_out=docker_timed_out,
        missing_items=missing_items or [],
    )

    if score >= SCORE_BUILDABLE:
        status = FeasibilityStatus.BUILDABLE
    elif score >= SCORE_FIXABLE:
        status = FeasibilityStatus.BUILDABLE_WITH_FIXES
    else:
        status = FeasibilityStatus.NON_BUILDABLE

    return round(score, 1), status, gaps, strengths
