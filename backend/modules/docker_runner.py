"""
Docker sandbox build runner.

Downloads a repo from GitHub, extracts it, creates a Dockerfile when needed,
and runs docker build in a limited container.
"""

import io
import os
import re
import time
import logging
import tarfile
import zipfile
import tempfile
import textwrap
import requests
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)

DOCKERFILE_TEMPLATES: Dict[str, str] = {
    "pip": textwrap.dedent("""\
        FROM python:3.11-slim
        WORKDIR /app
        COPY . .
        RUN pip install --no-cache-dir --upgrade pip && \\
            pip install --no-cache-dir -r requirements.txt
        """),

    "poetry": textwrap.dedent("""\
        FROM python:3.11-slim
        WORKDIR /app
        RUN pip install --no-cache-dir poetry
        COPY pyproject.toml poetry.lock* ./
        RUN poetry config virtualenvs.create false \\
         && (poetry install --no-interaction --no-ansi --no-root --without dev \\
          || poetry install --no-interaction --no-ansi --no-root \\
          || (poetry export --without-hashes -f requirements.txt -o /tmp/req.txt \\
           && pip install --no-cache-dir -r /tmp/req.txt))
        COPY . .
        """),

    "pipenv": textwrap.dedent("""\
        FROM python:3.11-slim
        WORKDIR /app
        RUN pip install --no-cache-dir pipenv
        COPY . .
        RUN pipenv install --system --deploy
        """),

    "npm": textwrap.dedent("""\
        FROM node:20-slim
        WORKDIR /app
        COPY . .
        RUN npm install --legacy-peer-deps
        """),

    "yarn": textwrap.dedent("""\
        FROM node:20-slim
        WORKDIR /app
        RUN npm install -g yarn
        COPY . .
        RUN yarn install --frozen-lockfile || yarn install
        """),

    "maven": textwrap.dedent("""\
        FROM maven:3.9-eclipse-temurin-17
        WORKDIR /app
        COPY . .
        RUN mvn dependency:resolve -B -q || mvn package -B -DskipTests -q
        """),

    "gradle": textwrap.dedent("""\
        FROM gradle:8-jdk17
        WORKDIR /app
        COPY . .
        RUN gradle dependencies --no-daemon -q || gradle build --no-daemon -x test -q
        """),

    "go": textwrap.dedent("""\
        FROM golang:1.22-alpine
        WORKDIR /app
        COPY . .
        RUN go mod download && go build ./...
        """),

    "cargo": textwrap.dedent("""\
        FROM rust:alpine
        RUN apk add --no-cache musl-dev
        WORKDIR /app
        COPY . .
        RUN cargo fetch && cargo build
        """),

    "composer": textwrap.dedent("""\
        FROM php:8.2-cli
        RUN curl -sS https://getcomposer.org/installer | php -- --install-dir=/usr/local/bin --filename=composer
        WORKDIR /app
        COPY . .
        RUN composer install --no-interaction --no-dev --optimize-autoloader
        """),

    "bundler": textwrap.dedent("""\
        FROM ruby:3.2-slim
        WORKDIR /app
        COPY . .
        RUN bundle install
        """),

    "make": textwrap.dedent("""\
        FROM ubuntu:22.04
        RUN apt-get update -qq && apt-get install -y build-essential
        WORKDIR /app
        COPY . .
        RUN make || make all
        """),

    "cmake": textwrap.dedent("""\
        FROM ubuntu:22.04
        RUN apt-get update -qq && apt-get install -y cmake build-essential
        WORKDIR /app
        COPY . .
        RUN cmake -S . -B build && cmake --build build
        """),
}

DOCKERFILE_FALLBACK = textwrap.dedent("""\
    FROM ubuntu:22.04
    WORKDIR /app
    COPY . .
    RUN echo "No build system detected — listing files:" && ls -la
    """)


@dataclass
class DockerBuildResult:
    attempted: bool = False
    success: bool = False
    exit_code: Optional[int] = None
    log: str = ""
    duration_s: float = 0.0
    timed_out: bool = False
    error_message: Optional[str] = None
    image_id: Optional[str] = None


def _download_repo_zip(owner: str, repo: str, branch: str, token: str) -> Optional[bytes]:
    """Download the repository as a ZIP archive from GitHub."""
    url = f"https://github.com/{owner}/{repo}/archive/refs/heads/{branch}.zip"
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        resp = requests.get(url, headers=headers, timeout=60, stream=True)
        if resp.status_code == 404:
            # Fall back to master
            url = url.replace(f"/{branch}.zip", "/master.zip")
            resp = requests.get(url, headers=headers, timeout=60, stream=True)
        if resp.status_code == 200:
            return resp.content
    except Exception as e:
        logger.warning(f"ZIP download failed for {owner}/{repo}: {e}")
    return None


def _extract_zip_to_dir(zip_bytes: bytes, target_dir: str) -> bool:
    """Extract a GitHub ZIP archive (has top-level folder) into target_dir."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            members = zf.namelist()
            if not members:
                return False
            # GitHub archives usually include a top-level folder like repo-main/
            top = members[0].split("/")[0] + "/"
            for member in members:
                # Remove that top-level folder from the extracted path
                rel = member[len(top):]
                if not rel:
                    continue
                dest = os.path.join(target_dir, rel)
                if member.endswith("/"):
                    os.makedirs(dest, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with zf.open(member) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
        return True
    except Exception as e:
        logger.warning(f"ZIP extraction failed: {e}")
        return False


def _make_tar_context(src_dir: str) -> io.BytesIO:
    """Create an in-memory tar archive of src_dir for Docker build context."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        tar.add(src_dir, arcname=".")
    buf.seek(0)
    return buf


def _strip_buildkit_syntax(content: str) -> str:
        """
        Remove BuildKit-only syntax so older Docker builders can still run it.
        """
    original = content

    # Remove BuildKit parser directives at the top of the file.
    content = re.sub(
        r"^[ \t]*#[ \t]*(syntax|escape)[ \t]*=.*\r?\n?",
        "",
        content,
        flags=re.IGNORECASE | re.MULTILINE,
    )

    # Remove common BuildKit-only RUN flags.
    content = re.sub(
        r"--(?:mount|network|security|shm-size)=[^\s\\]*[ \t]*",
        "",
        content,
        flags=re.IGNORECASE,
    )

    if content != original:
        logger.info("[Docker] Stripped BuildKit-only syntax from Dockerfile")
    return content



def _get_dockerfile_content(src_dir: str, build_type: Optional[str], file_paths: List[str]) -> str:
    """Return Dockerfile content: reuse one if present, otherwise generate it."""
    # Look for an existing Dockerfile in the repo root.
    for candidate in ["Dockerfile", "dockerfile"]:
        df_path = os.path.join(src_dir, candidate)
        if os.path.isfile(df_path):
            try:
                with open(df_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                    if content.strip():
                        logger.info("Using existing Dockerfile from repo")
                        return _strip_buildkit_syntax(content)
            except Exception:
                pass

    # Check nested paths too, like docker/Dockerfile.
    for fp in file_paths:
        if fp.lower().endswith("dockerfile") or os.path.basename(fp).lower() == "dockerfile":
            nested = os.path.join(src_dir, fp.replace("/", os.sep))
            if os.path.isfile(nested):
                try:
                    with open(nested, "r", encoding="utf-8", errors="replace") as f:
                        return _strip_buildkit_syntax(f.read())
                except Exception:
                    pass

    # Fall back to a generated Dockerfile based on the build type.
    template = DOCKERFILE_TEMPLATES.get(build_type or "", DOCKERFILE_FALLBACK)
    logger.info(f"Generated Dockerfile for build_type={build_type!r}")
    return template


def run_docker_build(
    owner: str,
    repo: str,
    branch: str,
    build_type: Optional[str],
    file_paths: List[str],
    token: str,
    timeout: int = 180,
    memory_limit: str = "1g",
    cpu_limit: float = 1.0,
) -> DockerBuildResult:
    """Download the repo, build a Docker context, and run the sandbox build."""
    result = DockerBuildResult(attempted=True)
    image_tag = f"autodev-{owner.lower()}-{repo.lower()}:{int(time.time())}"
    image_tag = re.sub(r"[^a-z0-9:._-]", "-", image_tag)[:128]

    try:
        import docker as docker_sdk
        client = docker_sdk.from_env(timeout=10)
        client.ping()
    except Exception as e:
        result.attempted = False
        result.error_message = f"Docker not available: {e}"
        logger.warning(result.error_message)
        return result

    logger.info(f"[Docker] Downloading {owner}/{repo}@{branch}")
    zip_bytes = _download_repo_zip(owner, repo, branch, token)
    if not zip_bytes:
        result.error_message = "Could not download repository archive"
        return result

    with tempfile.TemporaryDirectory(prefix="autodev_") as tmpdir:
        if not _extract_zip_to_dir(zip_bytes, tmpdir):
            result.error_message = "Failed to extract repository archive"
            return result

        df_content = _get_dockerfile_content(tmpdir, build_type, file_paths)
        df_path = os.path.join(tmpdir, "Dockerfile")
        with open(df_path, "w", encoding="utf-8") as f:
            f.write(df_content)

        tar_context = _make_tar_context(tmpdir)
        logger.info(f"[Docker] Building image {image_tag} (timeout={timeout}s)")
        t0 = time.monotonic()
        log_lines: List[str] = []

        try:
            generator = client.api.build(
                fileobj=tar_context,
                custom_context=True,
                tag=image_tag,
                rm=True,
                forcerm=True,
                decode=True,
                timeout=timeout,
            )

            for chunk in generator:
                if time.monotonic() - t0 > timeout:
                    result.timed_out = True
                    break
                if "stream" in chunk:
                    line = chunk["stream"].rstrip("\n")
                    if line:
                        log_lines.append(line)
                elif "error" in chunk:
                    log_lines.append(f"ERROR: {chunk['error']}")
                elif "aux" in chunk:
                    result.image_id = chunk["aux"].get("ID")

            if not result.timed_out:
                result.success = True
                result.exit_code = 0

        except Exception as e:
            err_str = str(e)
            if "timeout" in err_str.lower() or "timed out" in err_str.lower():
                result.timed_out = True
                log_lines.append(f"Build timed out after {timeout}s")
            else:
                result.exit_code = 1
                log_lines.append(f"Build exception: {err_str}")

        result.duration_s = round(time.monotonic() - t0, 1)
        full_log = "\n".join(log_lines)
        result.log = full_log[-3000:] if len(full_log) > 3000 else full_log

        if result.success:
            lower_log = full_log.lower()
            definitive_fail = "returned a non-zero code" in lower_log
            INFRA_PREFIXES = (
                "failed to export",
                "failed to solve",
                "failed to create",
                "failed to read",
                "failed to copy files",
            )
            has_build_error = "error:" in lower_log and not any(
                p in lower_log for p in INFRA_PREFIXES
            )
            if definitive_fail or has_build_error:
                result.success = False
                result.exit_code = 1

        try:
            client.images.remove(image_tag, force=True, noprune=False)
        except Exception:
            pass

    logger.info(
        f"[Docker] {owner}/{repo} — success={result.success}, "
        f"timed_out={result.timed_out}, duration={result.duration_s}s"
    )
    return result
