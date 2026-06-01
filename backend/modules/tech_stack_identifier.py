"""
Tech stack detection helpers.

Identifies languages, frameworks, databases, and tooling from repo evidence.
"""

import json
import re
from typing import Dict, List, Optional, Any, Set
from models import TechStack


FRONTEND_REGISTRY: Dict[str, Dict] = {
    "React": {
        "npm": ["react", "react-dom", "react-scripts", "@testing-library/react"],
        "readme": [r"\bReactJS\b", r"\bcreate-react-app\b"],
    },
    "Next.js": {
        "npm": ["next"],
        "files": ["next.config.js", "next.config.ts", "next.config.mjs"],
        "readme": [r"\bNext\.js\b", r"\bNextJS\b"],
    },
    "Vue.js": {
        "npm": ["vue", "@vue/cli-service", "@vue/cli"],
        "files": ["vue.config.js", "vue.config.ts"],
        "readme": [r"\bVue\.js\b", r"\bVueJS\b"],
    },
    "Nuxt.js": {
        "npm": ["nuxt", "@nuxt/kit", "@nuxt/schema"],
        "files": ["nuxt.config.js", "nuxt.config.ts"],
        "readme": [r"\bNuxt\.js\b", r"\bNuxtJS\b"],
    },
    "Angular": {
        "npm": ["@angular/core", "@angular/cli", "@angular/common"],
        "files": ["angular.json"],
        "readme": [r"\bAngular\b"],
    },
    "Svelte": {
        "npm": ["svelte", "@sveltejs/kit", "@sveltejs/adapter-auto"],
        "files": ["svelte.config.js", "svelte.config.ts"],
        "readme": [r"\bSvelteKit\b", r"\bSvelte\b"],
    },
    "Gatsby": {
        "npm": ["gatsby"],
        "files": ["gatsby-config.js", "gatsby-config.ts"],
        "readme": [r"\bGatsby\b"],
    },
    "Remix": {
        "npm": ["@remix-run/react", "@remix-run/node", "@remix-run/serve"],
        "readme": [r"\bRemix\b"],
    },
    "Astro": {
        "npm": ["astro", "@astrojs/core"],
        "files": ["astro.config.mjs", "astro.config.ts", "astro.config.js"],
        "readme": [r"\bAstro\b"],
    },
    "Vite": {
        "npm": ["vite", "@vitejs/plugin-react", "@vitejs/plugin-vue",
                "@vitejs/plugin-svelte"],
        "files": ["vite.config.js", "vite.config.ts"],
        "readme": [r"\bVite\b"],
    },
    "Webpack": {
        "npm": ["webpack", "webpack-cli", "webpack-dev-server"],
        "files": ["webpack.config.js", "webpack.config.ts"],
        "readme": [r"\bWebpack\b"],
    },
    "Tailwind CSS": {
        "npm": ["tailwindcss"],
        "files": ["tailwind.config.js", "tailwind.config.ts", "tailwind.config.cjs"],
        "readme": [r"\bTailwind(?:\s*CSS)?\b"],
    },
    "Bootstrap": {
        "npm": ["bootstrap", "react-bootstrap", "ng-bootstrap"],
        "readme": [r"\bBootstrap\b"],
    },
}

BACKEND_REGISTRY: Dict[str, Dict] = {
    "Django": {
        "pip": ["django", "djangorestframework", "django-rest-framework",
                "django-cors-headers", "django-environ", "django-extensions",
                "django-allauth", "django-filter"],
        "files": ["manage.py"],
        "readme": [r"\bDjango\b"],
    },
    "Flask": {
        "pip": ["flask", "flask-restful", "flask-sqlalchemy", "flask-login",
                "flask-wtf", "flask-migrate", "flask-cors", "flask-jwt-extended"],
        "readme": [r"\bFlask\b"],
    },
    "FastAPI": {
        "pip": ["fastapi", "uvicorn", "starlette"],
        "readme": [r"\bFastAPI\b"],
    },
    "Express.js": {
        "npm": ["express", "koa", "@koa/router"],
        "readme": [r"\bExpress(?:\.js)?\b", r"\bKoa(?:\.js)?\b"],
    },
    "NestJS": {
        "npm": ["@nestjs/core", "@nestjs/common", "@nestjs/platform-express",
                "@nestjs/platform-fastify"],
        "readme": [r"\bNestJS\b", r"\bNest\.js\b"],
    },
    "Spring Boot": {
        "pom": ["spring-boot", "spring-web", "spring-core", "org.springframework.boot"],
        "files": ["application.properties", "application.yml", "application.yaml"],
        "readme": [r"\bSpring Boot\b"],
    },
    "Laravel": {
        "files": ["artisan"],           # artisan CLI is unique to Laravel
        "readme": [r"\bLaravel\b"],
    },
    "Ruby on Rails": {
        "files": ["config/routes.rb", "app/controllers", "Gemfile"],
        "readme": [r"\bRuby on Rails\b", r"\bRails\b"],
    },
    "ASP.NET": {
        "files": [".csproj", ".sln", "Program.cs", "Startup.cs", "appsettings.json"],
        "readme": [r"\bASP\.NET\b", r"\b\.NET\s+(?:Core|API|MVC)\b"],
    },
    "Gin": {
        "readme": [r"\bgin-gonic\b", r"gin-gonic/gin"],
    },
    "Fiber": {
        "readme": [r"\bGoFiber\b", r"gofiber/fiber"],
    },
    "Echo": {
        "readme": [r"\blabstack/echo\b", r"\bEcho\s+framework\b"],
    },
    "Actix": {
        "readme": [r"\bActix(?:-web)?\b"],
    },
    "Rocket": {
        "readme": [r"\bRocket(?:\.rs)?\b"],
    },
    "Phoenix": {
        "files": ["mix.exs"],
        "readme": [r"\bPhoenix(?:\s+Framework)?\b"],
    },
    "Tornado": {
        "pip": ["tornado"],
        "readme": [r"\bTornado\b"],
    },
    "Celery": {
        "pip": ["celery"],
        "readme": [r"\bCelery\b"],
    },
    "GraphQL": {
        "npm": ["graphql", "@apollo/server", "@apollo/client", "apollo-server",
                "apollo-server-express", "graphql-yoga"],
        "pip": ["graphene", "strawberry-graphql", "ariadne"],
        "readme": [r"\bGraphQL\b"],
    },
    "tRPC": {
        "npm": ["@trpc/server", "@trpc/client"],
        "readme": [r"\btRPC\b"],
    },
}

DATABASE_REGISTRY: Dict[str, Dict] = {
    "PostgreSQL": {
        "pip": ["psycopg2", "psycopg2-binary", "asyncpg", "psycopg"],
        "npm": ["pg", "pg-pool", "pg-promise"],
        "pom": ["postgresql"],
        "readme": [r"\bPostgres(?:QL)?\b"],
    },
    "MySQL": {
        "pip": ["mysqlclient", "pymysql", "mysql-connector-python", "aiomysql"],
        "npm": ["mysql2", "mysql"],
        "pom": ["mysql-connector"],
        "readme": [r"\bMySQL\b"],
    },
    "MongoDB": {
        "pip": ["pymongo", "motor", "mongoengine", "beanie"],
        "npm": ["mongoose", "mongodb"],
        "readme": [r"\bMongoDB\b"],
    },
    "Redis": {
        "pip": ["redis", "aioredis", "django-redis", "hiredis"],
        "npm": ["ioredis", "redis"],
        "readme": [r"\bRedis\b"],
    },
    "SQLite": {
        "pip": ["aiosqlite"],
        "npm": ["better-sqlite3", "sqlite3"],
        "files": [".db", ".sqlite", ".sqlite3"],
        "readme": [r"\bSQLite\b"],
    },
    "Elasticsearch": {
        "pip": ["elasticsearch", "elasticsearch-async", "elasticsearch-dsl"],
        "npm": ["@elastic/elasticsearch"],
        "readme": [r"\bElasticsearch\b"],
    },
    "Cassandra": {
        "pip": ["cassandra-driver"],
        "readme": [r"\bCassandra\b"],
    },
    "Supabase": {
        "pip": ["supabase"],
        "npm": ["@supabase/supabase-js"],
        "readme": [r"\bSupabase\b"],
    },
    "Firebase": {
        "pip": ["firebase-admin"],
        "npm": ["firebase", "@firebase/app"],
        "files": [".firebaserc", "firebase.json", "firestore.rules"],
        "readme": [r"\bFirebase\b"],
    },
    "DynamoDB": {
        "npm": ["@aws-sdk/client-dynamodb"],
        "readme": [r"\bDynamoDB\b"],
    },
    "Neo4j": {
        "pip": ["neo4j", "py2neo"],
        "npm": ["neo4j-driver"],
        "readme": [r"\bNeo4j\b"],
    },
    "InfluxDB": {
        "pip": ["influxdb", "influxdb-client"],
        "npm": ["@influxdata/influxdb-client"],
        "readme": [r"\bInfluxDB\b"],
    },
    "Prisma": {
        "npm": ["prisma", "@prisma/client"],
        "files": ["prisma/schema.prisma", "schema.prisma"],
        "readme": [r"\bPrisma\b"],
    },
    "SQLAlchemy": {
        "pip": ["sqlalchemy", "alembic"],
        "readme": [r"\bSQLAlchemy\b"],
    },
}

DEVOPS_REGISTRY: Dict[str, Dict] = {
    "Docker": {
        "files": ["Dockerfile", "docker-compose.yml", "docker-compose.yaml"],
        "readme": [r"\bDocker(?:file|Compose)?\b"],
    },
    "Kubernetes": {
        "files": ["k8s/", "kubernetes/", "helm/", "Chart.yaml", "helmfile.yaml"],
        "readme": [r"\bKubernetes\b", r"\bHelm\b", r"\bkubectl\b"],
    },
    "GitHub Actions": {
        "files": [".github/workflows/"],
        "readme": [r"\bGitHub Actions\b"],
    },
    "Travis CI": {
        "files": [".travis.yml", ".travis.yaml"],
        "readme": [r"\bTravis\s*CI\b"],
    },
    "Jenkins": {
        "files": ["Jenkinsfile"],
        "readme": [r"\bJenkins(?:file)?\b"],
    },
    "CircleCI": {
        "files": [".circleci/"],
        "readme": [r"\bCircle\s*CI\b"],
    },
    "GitLab CI": {
        "files": [".gitlab-ci.yml"],
        "readme": [r"\bGitLab\s*CI\b"],
    },
    "Terraform": {
        "files": [".tf", "terraform/", ".tfvars"],
        "readme": [r"\bTerraform\b"],
    },
    "Ansible": {
        "files": ["playbook.yml", "playbook.yaml", "ansible/", "inventory/"],
        "readme": [r"\bAnsible\b"],
    },
    "AWS": {
        "pip": ["boto3", "botocore"],
        "npm": ["@aws-sdk/client-s3", "@aws-sdk/client-lambda"],
        "files": ["serverless.yml", "serverless.yaml", "template.yaml", ".aws/"],
        "readme": [r"\bAWS\b", r"\bAmazon Web Services\b"],
    },
    "GCP": {
        "pip": ["google-cloud-storage", "google-cloud-bigquery",
                "google-cloud-pubsub", "google-cloud-firestore"],
        "npm": ["@google-cloud/storage"],
        "files": [".gcloudignore", "app.yaml", "cloudbuild.yaml", "cloudbuild.yml"],
        "readme": [r"\bGCP\b", r"\bGoogle Cloud\b"],
    },
    "Azure": {
        "pip": ["azure-storage-blob", "azure-identity", "azure-mgmt-compute"],
        "npm": ["@azure/storage-blob", "@azure/identity"],
        "files": ["azure-pipelines.yml", "azure-pipelines.yaml"],
        "readme": [r"\bAzure\b"],
    },
    "Nginx": {
        "files": ["nginx.conf", "nginx/", "default.conf"],
        "readme": [r"\bNginx\b"],
    },
}

ML_REGISTRY: Dict[str, Dict] = {
    "TensorFlow": {
        "pip": ["tensorflow", "tensorflow-gpu", "tensorflow-cpu", "tf-keras"],
        "readme": [r"\bTensorFlow\b", r"\bKeras\b"],
    },
    "PyTorch": {
        "pip": ["torch", "torchvision", "torchaudio", "pytorch-lightning",
                "lightning"],
        "readme": [r"\bPyTorch\b"],
    },
    "scikit-learn": {
        "pip": ["scikit-learn", "scikit_learn"],
        "readme": [r"\bscikit-learn\b", r"\bsklearn\b"],
    },
    "Pandas": {
        "pip": ["pandas"],
        "readme": [r"\bPandas\b"],
    },
    "NumPy": {
        "pip": ["numpy"],
        "readme": [r"\bNumPy\b"],
    },
    "Hugging Face": {
        "pip": ["transformers", "datasets", "huggingface-hub", "peft", "trl",
                "diffusers", "accelerate"],
        "npm": ["@huggingface/inference"],
        "readme": [r"\bHugging Face\b", r"\btransformers\b"],
    },
    "OpenCV": {
        "pip": ["opencv-python", "opencv-contrib-python", "opencv-python-headless"],
        "readme": [r"\bOpenCV\b"],
    },
    "LangChain": {
        "pip": ["langchain", "langchain-core", "langchain-community",
                "langchain-openai", "langchain-anthropic"],
        "readme": [r"\bLangChain\b"],
    },
    "OpenAI": {
        "pip": ["openai"],
        "npm": ["openai"],
        "readme": [r"\bOpenAI\b", r"\bChatGPT\b"],
    },
    "Matplotlib": {
        "pip": ["matplotlib"],
        "readme": [r"\bMatplotlib\b"],
    },
    "Seaborn": {
        "pip": ["seaborn"],
        "readme": [r"\bSeaborn\b"],
    },
    "XGBoost": {
        "pip": ["xgboost"],
        "readme": [r"\bXGBoost\b"],
    },
    "Jupyter": {
        "pip": ["jupyter", "jupyterlab", "ipykernel", "notebook"],
        "files": [".ipynb"],
        "readme": [r"\bJupyter\b"],
    },
}


# Manifest parsers

def _extract_pkg_json_deps(pkg_json_content: Optional[str]) -> Set[str]:
    """Return all dependency names from package.json as a lowercase set."""
    if not pkg_json_content:
        return set()
    try:
        data = json.loads(pkg_json_content)
        deps: Set[str] = set()
        for section in ("dependencies", "devDependencies", "peerDependencies",
                        "optionalDependencies"):
            deps.update(data.get(section, {}).keys())
        return {d.lower() for d in deps}
    except Exception:
        return set()


def _extract_requirements(req_content: Optional[str]) -> Set[str]:
    """Return package names from requirements.txt as a lowercase set."""
    if not req_content:
        return set()
    pkgs: Set[str] = set()
    for line in req_content.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-", "git+")):
            continue
        # Remove version specifiers, extras, and env markers
        name = re.split(r"[=><!;\[\s]", line)[0].strip()
        if name:
            pkgs.add(name.lower())
    return pkgs


def compute_language_percentages(language_bytes: Dict[str, int]) -> Dict[str, float]:
    """Convert language byte-counts to percentages."""
    total = sum(language_bytes.values())
    if total == 0:
        return {}
    return {lang: round((count / total) * 100, 1)
            for lang, count in language_bytes.items()}


# Core matching logic

def _file_matches(pattern: str, file_paths: List[str]) -> bool:
    """
    Smart file-path matcher with three strategies:
    - "dir/"     → any path that contains that folder segment
    - ".ext"     → any path that ends with that extension
    - "basename" → exact filename match, or a path substring for multi-part patterns
    """
    if pattern.endswith("/"):
        # Folder presence
        return any(pattern in fp for fp in file_paths)

    if pattern.startswith(".") and "/" not in pattern:
        # Extension match
        return any(fp.endswith(pattern) for fp in file_paths)

    if "/" in pattern:
        # Path substring match for multi-part patterns like "prisma/schema.prisma"
        return any(pattern in fp for fp in file_paths)

    # Exact basename match
    return any(fp.split("/")[-1] == pattern for fp in file_paths)


def _match_tech(
    defn: Dict,
    npm_deps: Set[str],
    pip_pkgs: Set[str],
    file_paths: List[str],
    pom_content: str,
    readme: str,
) -> bool:
    """
    Returns True if the tech definition matches any evidence tier.
    Checked in descending confidence order so higher-quality signals dominate.
    """
    # Tier 1: exact npm package name
    if npm_deps.intersection(k.lower() for k in defn.get("npm", [])):
        return True

    # Tier 2: exact pip package name
    if pip_pkgs.intersection(k.lower() for k in defn.get("pip", [])):
        return True

    # Tier 3: file or folder presence
    for pat in defn.get("files", []):
        if _file_matches(pat, file_paths):
            return True

    # Tier 4: pom.xml artifact or groupId match
    if pom_content:
        for pat in defn.get("pom", []):
            if pat.lower() in pom_content.lower():
                return True

    # Tier 5: README regex match, lowest confidence
    for pattern in defn.get("readme", []):
        if re.search(pattern, readme, re.IGNORECASE):
            return True

    return False


def _detect_from_registry(
    registry: Dict[str, Dict],
    npm_deps: Set[str],
    pip_pkgs: Set[str],
    file_paths: List[str],
    pom_content: str,
    readme: str,
) -> List[str]:
    return [
        tech for tech, defn in registry.items()
        if _match_tech(defn, npm_deps, pip_pkgs, file_paths, pom_content, readme)
    ]


# Public API

def detect_tech_stack(scraped_data: Dict[str, Any]) -> TechStack:
    """
    Analyse the scraped data and return a TechStack object.
    """
    languages: Dict[str, int] = scraped_data.get("languages", {})
    readme: str = scraped_data.get("readme_content", "") or ""
    file_paths: List[str] = scraped_data.get("file_paths", [])
    pom_content: str = scraped_data.get("pom_content", "") or ""

    # Parse manifests into package sets
    npm_deps = _extract_pkg_json_deps(scraped_data.get("pkg_json_content"))
    pip_pkgs = _extract_requirements(scraped_data.get("req_content"))

    # Shared detector inputs
    ctx = (npm_deps, pip_pkgs, file_paths, pom_content, readme)

    frontend = _detect_from_registry(FRONTEND_REGISTRY, *ctx)
    backend  = _detect_from_registry(BACKEND_REGISTRY,  *ctx)
    database = _detect_from_registry(DATABASE_REGISTRY, *ctx)
    devops   = _detect_from_registry(DEVOPS_REGISTRY,   *ctx)
    ml_libs  = _detect_from_registry(ML_REGISTRY,       *ctx)

    # Fold ML/AI libraries into backend for this schema
    for ml in ml_libs:
        if ml not in backend:
            backend.append(ml)

    # Language percentages
    lang_pct = compute_language_percentages(languages)
    primary = max(lang_pct, key=lang_pct.get) if lang_pct else None

    return TechStack(
        frontend=frontend[:8],
        backend=backend[:10],
        database=database[:5],
        devops=devops[:6],
        languages=lang_pct,
        primary_language=primary,
    )


def classify_project_category(tech_stack: TechStack, file_paths: List[str]) -> str:
    """Heuristically classify the project into a high-level category."""
    has_frontend = bool(tech_stack.frontend)
    has_backend  = bool(tech_stack.backend)
    primary = (tech_stack.primary_language or "").lower()

    ml_techs = {
        "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy",
        "hugging face", "openai", "langchain", "jupyter", "xgboost",
        "seaborn", "matplotlib", "opencv",
    }
    is_ml = bool(ml_techs & {t.lower() for t in tech_stack.backend})

    # Mobile projects are detected by language or file type
    mobile_exts = (".swift", ".kt", ".dart", ".m", ".mm")
    mobile_langs = {"swift", "kotlin", "dart", "objective-c"}
    if (primary in mobile_langs
            or any(p.endswith(mobile_exts) for p in file_paths[:50])):
        return "Mobile"

    # ML / AI
    if is_ml or primary in ("jupyter notebook", "r"):
        return "ML/AI"

    # Library / SDK: no web framework and a small repo
    if not has_frontend and not has_backend and len(file_paths) < 50:
        return "Library"

    # Full-stack
    if has_frontend and has_backend:
        return "Fullstack"

    # Frontend only
    if has_frontend:
        return "Frontend"

    # Backend only
    if has_backend:
        return "Backend"

    # DevOps-only repo
    if tech_stack.devops:
        return "DevOps"

    return "Backend"
