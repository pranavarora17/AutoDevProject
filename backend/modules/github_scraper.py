"""
GitHub scraping helpers.

Fetches repo metadata, file trees, language stats, README content, and build files.
"""

import re
import time
import base64
import logging
import requests
from typing import Dict, List, Optional, Any
from config import GITHUB_TOKEN, GITHUB_API_BASE, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

# Files that usually point to a build or dependency system
DEPENDENCY_FILES = {
    # Python
    "requirements.txt", "requirements-dev.txt", "requirements-prod.txt",
    "setup.py", "setup.cfg", "pyproject.toml", "Pipfile", "Pipfile.lock",
    "poetry.lock", "conda.yml", "environment.yml",
    # Node.js / JS
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "bun.lockb",
    # Java / JVM
    "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle",
    "settings.gradle.kts", "gradlew", "mvnw",
    # Go
    "go.mod", "go.sum",
    # Rust
    "Cargo.toml", "Cargo.lock",
    # Ruby
    "Gemfile", "Gemfile.lock",
    # PHP
    "composer.json", "composer.lock",
    # .NET / C#
    "nuget.config", "packages.config",
    # Docker
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "docker-compose.dev.yml", "docker-compose.prod.yml",
    # Make
    "Makefile", "makefile", "GNUmakefile",
    # Swift / iOS
    "Package.swift", "Podfile", "Podfile.lock",
    # C / C++
    "CMakeLists.txt", "configure.ac", "configure",
}

CI_CONFIG_FILES = {
    ".travis.yml", ".travis.yaml",
    "Jenkinsfile",
    "circle.yml", ".circleci/config.yml",
    "azure-pipelines.yml",
    ".gitlab-ci.yml",
    "bitbucket-pipelines.yml",
    "Procfile",  # Heroku-style process file
}


def _get_headers() -> Dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def _get(url: str, params: Optional[Dict] = None) -> Optional[Dict]:
    """Send a GET request to the GitHub API and handle rate limits."""
    try:
        resp = requests.get(url, headers=_get_headers(), params=params, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 403 and "rate limit" in resp.text.lower():
            reset = int(resp.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 1)
            logger.warning(f"Rate limited. Waiting {wait:.0f}s …")
            time.sleep(min(wait, 60))
            resp = requests.get(url, headers=_get_headers(), params=params, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200:
            return resp.json()
        logger.debug(f"GitHub API {resp.status_code} for {url}")
        return None
    except Exception as e:
        logger.warning(f"Request failed for {url}: {e}")
        return None


def fetch_repo_metadata(owner: str, repo: str) -> Optional[Dict[str, Any]]:
    """Fetch basic repository metadata."""
    data = _get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
    if not data:
        return None

    return {
        "full_name": data.get("full_name", f"{owner}/{repo}"),
        "description": data.get("description", ""),
        "stars": data.get("stargazers_count", 0),
        "forks": data.get("forks_count", 0),
        "open_issues": data.get("open_issues_count", 0),
        "last_commit": data.get("pushed_at", ""),
        "created_at": data.get("created_at", ""),
        "default_branch": data.get("default_branch", "main"),
        "license": (data.get("license") or {}).get("name", None),
        "topics": data.get("topics", []),
        "size": data.get("size", 0),
        "archived": data.get("archived", False),
        "disabled": data.get("disabled", False),
        "homepage": data.get("homepage", ""),
    }


def fetch_languages(owner: str, repo: str) -> Dict[str, int]:
    """Fetch the language byte counts."""
    data = _get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/languages")
    return data if isinstance(data, dict) else {}


def fetch_file_tree(owner: str, repo: str, branch: str = "main") -> List[str]:
    """
    Fetch the full recursive file tree.
    Tries the requested branch, then master, then HEAD.
    """
    branches_to_try = [branch, "master", "main", "HEAD"]
    for b in branches_to_try:
        data = _get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{b}",
            params={"recursive": "1"}
        )
        if data and "tree" in data:
            return [item["path"] for item in data["tree"] if item["type"] == "blob"]
    return []


def fetch_file_content(owner: str, repo: str, path: str) -> Optional[str]:
    """Fetch decoded text from one file, up to about 1 MB."""
    data = _get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}")
    if not data or data.get("encoding") != "base64":
        return None
    try:
        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return content[:50_000]   # cap at 50 KB for performance
    except Exception:
        return None


def detect_special_files(file_paths: List[str]) -> Dict[str, List[str]]:
    """
    Detect dependency files, build files, CI configs, Dockerfiles, and README files.
    """
    result = {
        "dependency_files": [],
        "build_files": [],
        "ci_configs": [],
        "has_dockerfile": False,
        "readme_path": None,
    }

    path_basenames = {}
    for p in file_paths:
        bn = p.split("/")[-1]
        path_basenames[p] = bn

    for path, bn in path_basenames.items():
        bn_lower = bn.lower()

        # README
        if bn_lower.startswith("readme") and not result["readme_path"]:
            result["readme_path"] = path

        # Dockerfile
        if bn_lower == "dockerfile" or bn_lower.startswith("dockerfile."):
            result["has_dockerfile"] = True
            if path not in result["dependency_files"]:
                result["dependency_files"].append(path)

        # docker-compose
        if "docker-compose" in bn_lower and bn_lower.endswith((".yml", ".yaml")):
            result["dependency_files"].append(path)

        # CI configs
        if bn in CI_CONFIG_FILES or path in CI_CONFIG_FILES:
            result["ci_configs"].append(path)
        if ".github/workflows" in path and path.endswith((".yml", ".yaml")):
            if path not in result["ci_configs"]:
                result["ci_configs"].append(path)
        if ".circleci" in path:
            if path not in result["ci_configs"]:
                result["ci_configs"].append(path)

        # Dependency and build files
        if bn in DEPENDENCY_FILES:
            result["dependency_files"].append(path)
            # Treat common dependency files as build files too
            if bn in {"Makefile", "makefile", "GNUmakefile", "gradlew", "mvnw",
                      "setup.py", "pyproject.toml", "package.json", "pom.xml",
                      "build.gradle", "build.gradle.kts", "go.mod", "Cargo.toml",
                      "Gemfile", "composer.json", "CMakeLists.txt", "Package.swift"}:
                result["build_files"].append(path)

        # .NET extension-based detection (.csproj / .sln)
        if bn.endswith((".csproj", ".sln")):
            if path not in result["dependency_files"]:
                result["dependency_files"].append(path)
            if path not in result["build_files"]:
                result["build_files"].append(path)

        # Makefile catch-all
        if bn_lower == "makefile":
            if path not in result["build_files"]:
                result["build_files"].append(path)

    # Remove duplicates while keeping order
    for key in ["dependency_files", "build_files", "ci_configs"]:
        result[key] = list(dict.fromkeys(result[key]))

    return result


def scrape_repository(owner: str, repo: str) -> Optional[Dict[str, Any]]:
    """
    Scrape the repository and return the data needed for analysis.
    """
    metadata = fetch_repo_metadata(owner, repo)
    if metadata is None:
        return None

    branch = metadata.get("default_branch", "main")

    languages = fetch_languages(owner, repo)
    file_paths = fetch_file_tree(owner, repo, branch)
    special = detect_special_files(file_paths)

    # Load README content
    readme_content = ""
    if special.get("readme_path"):
        readme_content = fetch_file_content(owner, repo, special["readme_path"]) or ""

    # Load package.json if present
    pkg_json_content = None
    for p in file_paths:
        if p == "package.json":
            pkg_json_content = fetch_file_content(owner, repo, "package.json")
            break

    # Load requirements.txt if present
    req_content = None
    for p in file_paths:
        if p in ("requirements.txt", "requirements-dev.txt"):
            req_content = fetch_file_content(owner, repo, p)
            if req_content:
                break

    # Load pom.xml if present, but only keep a small slice
    pom_content = None
    if any(p.endswith("pom.xml") for p in file_paths):
        for p in file_paths:
            if p.endswith("pom.xml"):
                pom_content = fetch_file_content(owner, repo, p)
                if pom_content:
                    pom_content = pom_content[:5000]
                    break

    return {
        "metadata": metadata,
        "languages": languages,
        "file_paths": file_paths,
        "dependency_files": special["dependency_files"],
        "build_files": special["build_files"],
        "ci_configs": special["ci_configs"],
        "has_dockerfile": special["has_dockerfile"],
        "has_readme": bool(special.get("readme_path")),
        "readme_content": readme_content,
        "readme_length": len(readme_content),
        "pkg_json_content": pkg_json_content,
        "req_content": req_content,
        "pom_content": pom_content,
    }
