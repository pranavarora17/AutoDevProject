import os
from dotenv import load_dotenv

load_dotenv()

# GitHub API settings
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_API_BASE = "https://api.github.com"

# App paths and limits
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")
MAX_REPOS_PER_JOB = int(os.getenv("MAX_REPOS_PER_JOB", "200"))
REQUEST_TIMEOUT = 15  # seconds

# Feasibility thresholds
SCORE_BUILDABLE = 70
SCORE_FIXABLE = 40

# Docker settings
ENABLE_DOCKER = os.getenv("ENABLE_DOCKER", "true").lower() == "true"
DOCKER_TIMEOUT = int(os.getenv("DOCKER_TIMEOUT", "180"))   # per build, in seconds
DOCKER_MEMORY_LIMIT = "1g"
DOCKER_CPU_LIMIT = 1.0

# Create folders if they are missing
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)
