"""Rule-based build checks and build type detection."""

import json
import re
from typing import Dict, List, Tuple, Optional, Any
from models import BuildCheck

BUILD_SYSTEM_RULES = {
    "npm":     {"trigger_files": {"package.json"}, "install_cmd": "npm install", "build_cmd": "npm run build", "test_cmd": "npm test", "start_cmd": "npm start"},
    "yarn":    {"trigger_files": {"yarn.lock"}, "install_cmd": "yarn install", "build_cmd": "yarn build", "test_cmd": "yarn test", "start_cmd": "yarn start"},
    "pip":     {"trigger_files": {"requirements.txt"}, "install_cmd": "pip install -r requirements.txt", "build_cmd": "python setup.py build", "test_cmd": "python -m pytest", "start_cmd": "python main.py"},
    "poetry":  {"trigger_files": {"pyproject.toml", "poetry.lock"}, "install_cmd": "poetry install", "build_cmd": "poetry build", "test_cmd": "poetry run pytest", "start_cmd": "poetry run python main.py"},
    "pipenv":  {"trigger_files": {"Pipfile"}, "install_cmd": "pipenv install", "build_cmd": "pipenv run python setup.py build", "test_cmd": "pipenv run pytest", "start_cmd": "pipenv run python main.py"},
    "maven":   {"trigger_files": {"pom.xml"}, "install_cmd": "mvn dependency:resolve", "build_cmd": "mvn package", "test_cmd": "mvn test", "start_cmd": "java -jar target/*.jar"},
    "gradle":  {"trigger_files": {"build.gradle", "build.gradle.kts", "gradlew"}, "install_cmd": "./gradlew dependencies", "build_cmd": "./gradlew build", "test_cmd": "./gradlew test", "start_cmd": "./gradlew bootRun"},
    "go":      {"trigger_files": {"go.mod"}, "install_cmd": "go mod download", "build_cmd": "go build ./...", "test_cmd": "go test ./...", "start_cmd": "go run ."},
    "cargo":   {"trigger_files": {"Cargo.toml"}, "install_cmd": "cargo fetch", "build_cmd": "cargo build", "test_cmd": "cargo test", "start_cmd": "cargo run"},
    "make":    {"trigger_files": {"Makefile", "makefile"}, "install_cmd": "make install", "build_cmd": "make", "test_cmd": "make test", "start_cmd": "make run"},
    "docker":  {"trigger_files": {"Dockerfile"}, "install_cmd": "docker build -t app .", "build_cmd": "docker build -t app .", "test_cmd": "docker run app test", "start_cmd": "docker run -p 8080:8080 app"},
    "composer":{"trigger_files": {"composer.json"}, "install_cmd": "composer install", "build_cmd": "composer install --no-dev", "test_cmd": "php vendor/bin/phpunit", "start_cmd": "php artisan serve"},
    "bundler": {"trigger_files": {"Gemfile"}, "install_cmd": "bundle install", "build_cmd": "bundle exec rake assets:precompile", "test_cmd": "bundle exec rspec", "start_cmd": "bundle exec rails server"},
    "cmake":   {"trigger_files": {"CMakeLists.txt"}, "install_cmd": "cmake -S . -B build", "build_cmd": "cmake --build build", "test_cmd": "ctest --test-dir build", "start_cmd": "./build/app"},
}


def detect_build_type(dep_files: List[str], file_paths: List[str]) -> Optional[str]:
    dep_basenames = {p.split("/")[-1] for p in dep_files}
    priority = ["poetry", "pipenv", "pip", "yarn", "npm", "maven", "gradle", "go", "cargo", "composer", "bundler", "cmake", "make", "docker"]
    for system in priority:
        if BUILD_SYSTEM_RULES[system]["trigger_files"] & dep_basenames:
            return system
    return None


def run_build_checks(scraped: Dict[str, Any], dep_files: List[str]) -> Tuple[List[BuildCheck], Optional[str]]:
    file_paths = scraped.get("file_paths", [])
    file_basenames = {p.split("/")[-1] for p in file_paths}
    build_type = detect_build_type(dep_files, file_paths)
    checks: List[BuildCheck] = []

    # General checks
    has_readme = scraped.get("has_readme", False)
    checks.append(BuildCheck(name="README Present", passed=has_readme,
                             message=f"README found ({scraped.get('readme_length',0)} chars)" if has_readme else "No README found",
                             severity="warning" if not has_readme else "info"))

    has_ci = bool(scraped.get("ci_configs"))
    checks.append(BuildCheck(name="CI/CD Config", passed=has_ci,
                             message="CI/CD config found" if has_ci else "No CI/CD configuration",
                             severity="info"))

    num_dep = len(dep_files)
    checks.append(BuildCheck(name="Dependency Files", passed=num_dep > 0,
                             message=f"{num_dep} dependency file(s) found" if num_dep else "No dependency/build files found",
                             severity="error" if num_dep == 0 else "info"))

    last_commit = (scraped.get("metadata") or {}).get("last_commit", "")
    if last_commit:
        from datetime import datetime, timezone
        try:
            commit_dt = datetime.fromisoformat(last_commit.replace("Z", "+00:00"))
            delta = (datetime.now(timezone.utc) - commit_dt).days
            recent = delta < 365
            checks.append(BuildCheck(name="Active Development", passed=recent,
                                     message=f"Last commit {delta} days ago" + (" — stale" if not recent else ""),
                                     severity="warning" if not recent else "info"))
        except Exception:
            pass

    # Build-system specific checks
    if build_type in ("npm", "yarn"):
        pkg = scraped.get("pkg_json_content")
        if pkg:
            try:
                data = json.loads(pkg)
                scripts = data.get("scripts", {})
                has_build = "build" in scripts or "start" in scripts
                checks.append(BuildCheck(name="Build Script", passed=has_build,
                                         message=f"Scripts: {', '.join(scripts)}" if has_build else "No build/start script in package.json",
                                         severity="warning" if not has_build else "info"))
                has_lock = bool({"package-lock.json", "yarn.lock", "pnpm-lock.yaml"} & file_basenames)
                checks.append(BuildCheck(name="Lockfile Present", passed=has_lock,
                                         message="Lockfile found" if has_lock else "No lockfile found",
                                         severity="warning" if not has_lock else "info"))
                node_ver = data.get("engines", {}).get("node")
                checks.append(BuildCheck(name="Node Version", passed=bool(node_ver),
                                         message=f"Node: {node_ver}" if node_ver else "No Node.js version specified",
                                         severity="info"))
            except json.JSONDecodeError:
                checks.append(BuildCheck(name="package.json Valid", passed=False,
                                         message="package.json is invalid JSON", severity="error"))

    elif build_type in ("pip", "poetry", "pipenv"):
        has_entry = any(p in file_basenames for p in ["main.py", "app.py", "run.py", "server.py", "manage.py", "wsgi.py", "asgi.py"])
        checks.append(BuildCheck(name="Entry Point", passed=has_entry,
                                 message="Python entry point found" if has_entry else "No entry point (main.py / app.py / manage.py)",
                                 severity="warning" if not has_entry else "info"))
        has_env = bool({".env.example", ".env.sample", ".env.template"} & file_basenames)
        checks.append(BuildCheck(name="Env Config Template", passed=has_env,
                                 message=".env example found" if has_env else "No .env.example — env vars undocumented",
                                 severity="info"))

    elif build_type in ("maven", "gradle"):
        if build_type == "maven":
            has_wrapper = "mvnw" in file_basenames
            checks.append(BuildCheck(name="Maven Wrapper", passed=has_wrapper,
                                     message="mvnw present" if has_wrapper else "No mvnw wrapper; requires system Maven",
                                     severity="info"))
            pom = scraped.get("pom_content", "") or ""
            m = re.search(r"<java.version>([\d.]+)</java.version>", pom)
            if m:
                checks.append(BuildCheck(name="Java Version", passed=True,
                                         message=f"Java {m.group(1)}", severity="info"))
        elif build_type == "gradle":
            has_wrapper = "gradlew" in file_basenames
            checks.append(BuildCheck(name="Gradle Wrapper", passed=has_wrapper,
                                     message="gradlew present" if has_wrapper else "No gradlew; requires system Gradle",
                                     severity="warning" if not has_wrapper else "info"))

    return checks, build_type
