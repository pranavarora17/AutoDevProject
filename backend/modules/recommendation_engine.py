"""
Recommendation helpers.

Generates fix suggestions and effort estimates for each repository.
"""

import json
from typing import List, Optional, Dict, Any
from models import Recommendation, FeasibilityStatus, BuildCheck, TechStack
from modules.build_engine import BUILD_SYSTEM_RULES


def _effort(num_recs: int) -> str:
    if num_recs <= 1:
        return "Low"
    elif num_recs <= 3:
        return "Medium"
    return "High"


def generate_recommendations(
    feasibility_status: FeasibilityStatus,
    build_type: Optional[str],
    build_checks: List[BuildCheck],
    tech_stack: TechStack,
    dep_files: List[str],
    gaps: List[str],
    scraped_data: Dict[str, Any],
) -> List[Recommendation]:
    recs: List[Recommendation] = []
    file_basenames = {p.split("/")[-1] for p in scraped_data.get("file_paths", [])}

    if feasibility_status == FeasibilityStatus.BUILDABLE:
        if build_type and build_type in BUILD_SYSTEM_RULES:
            rules = BUILD_SYSTEM_RULES[build_type]
            recs.append(Recommendation(
                type="install",
                title=f"Install dependencies ({build_type})",
                description="Run the install command to set up dependencies.",
                command=rules["install_cmd"],
                effort="Low",
            ))
            recs.append(Recommendation(
                type="fix",
                title=f"Build the project",
                description="Run the build command.",
                command=rules["build_cmd"],
                effort="Low",
            ))
        return recs

    if not dep_files:
        recs.append(Recommendation(
            type="add_file",
            title="Add dependency/build file",
            description="No build system detected. Add a requirements.txt, package.json, pom.xml, go.mod, or similar file.",
            command=None,
            effort="High",
        ))

    if not scraped_data.get("has_readme"):
        recs.append(Recommendation(
            type="add_file",
            title="Add a README.md",
            description="Document setup steps, dependencies, and how to run the project.",
            command=None,
            effort="Low",
        ))

    if build_type in ("npm", "yarn"):
        pkg_content = scraped_data.get("pkg_json_content")
        if pkg_content:
            try:
                pkg = json.loads(pkg_content)
                scripts = pkg.get("scripts", {})
                if "build" not in scripts and "start" not in scripts:
                    recs.append(Recommendation(
                        type="fix",
                        title="Add build/start scripts to package.json",
                        description='Add a "scripts" section with "build" and "start" entries.',
                        command='npm pkg set scripts.start="node index.js"',
                        effort="Low",
                    ))
            except Exception:
                recs.append(Recommendation(
                    type="fix",
                    title="Fix malformed package.json",
                    description="package.json has invalid JSON syntax. Use a linter to locate and fix the issue.",
                    command="npx jsonlint package.json",
                    effort="Low",
                ))
        has_lock = bool({"package-lock.json", "yarn.lock"} & file_basenames)
        if not has_lock:
            recs.append(Recommendation(
                type="install",
                title="Generate lockfile",
                description="Run npm install or yarn install to generate a lockfile for reproducible builds.",
                command="npm install",
                effort="Low",
            ))

    elif build_type in ("pip", "poetry", "pipenv"):
        has_entry = any(p in file_basenames for p in ["main.py", "app.py", "run.py", "manage.py"])
        if not has_entry:
            recs.append(Recommendation(
                type="add_file",
                title="Add Python entry point",
                description="Create main.py or app.py as the application entry point.",
                command=None,
                effort="Medium",
            ))
        if build_type == "pip" and "requirements.txt" not in file_basenames:
            recs.append(Recommendation(
                type="add_file",
                title="Add requirements.txt",
                description="Generate a requirements.txt with all dependencies pinned.",
                command="pip freeze > requirements.txt",
                effort="Low",
            ))
        has_env_example = bool({".env.example", ".env.sample"} & file_basenames)
        if not has_env_example:
            recs.append(Recommendation(
                type="add_file",
                title="Add .env.example",
                description="Document required environment variables in a .env.example file.",
                command=None,
                effort="Low",
            ))

    elif build_type == "maven":
        if "mvnw" not in file_basenames:
            recs.append(Recommendation(
                type="install",
                title="Add Maven wrapper",
                description="Add mvnw so contributors don't need a system Maven installation.",
                command="mvn -N wrapper:wrapper",
                effort="Low",
            ))

    elif build_type == "gradle":
        if "gradlew" not in file_basenames:
            recs.append(Recommendation(
                type="install",
                title="Add Gradle wrapper",
                description="Add gradlew for reproducible builds without a system Gradle.",
                command="gradle wrapper",
                effort="Low",
            ))

    if not scraped_data.get("has_dockerfile"):
        recs.append(Recommendation(
            type="add_file",
            title="Add a Dockerfile",
            description="Containerise the app for reproducible, portable builds.",
            command=None,
            effort="Medium",
        ))

    if not scraped_data.get("ci_configs"):
        recs.append(Recommendation(
            type="config",
            title="Add CI/CD pipeline",
            description="Add a GitHub Actions workflow or similar to automate testing and deployment.",
            command=None,
            effort="Medium",
        ))

    if not build_type and dep_files:
        recs.append(Recommendation(
            type="fix",
            title="Clarify build system",
            description="Multiple or ambiguous build files detected. Consolidate to a single build system.",
            command=None,
            effort="Medium",
        ))

    if build_type and build_type in BUILD_SYSTEM_RULES:
        rules = BUILD_SYSTEM_RULES[build_type]
        recs.append(Recommendation(
            type="install",
            title=f"Install dependencies",
            description=f"Use {build_type} to install all dependencies.",
            command=rules["install_cmd"],
            effort="Low",
        ))

    return recs[:8]   # keep the list short


def estimate_effort(recs: List[Recommendation], feasibility_status: FeasibilityStatus) -> str:
    if feasibility_status == FeasibilityStatus.BUILDABLE:
        return "Low"
    if feasibility_status == FeasibilityStatus.NON_BUILDABLE:
        return "High"
    high_count = sum(1 for r in recs if r.effort == "High")
    med_count = sum(1 for r in recs if r.effort == "Medium")
    if high_count > 0:
        return "High"
    if med_count > 1:
        return "Medium"
    return "Low"
