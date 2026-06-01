"""
Input processing helpers.

Reads Excel/CSV files with GitHub URLs, validates them, and returns repo pairs.
"""

import re
import pandas as pd
from typing import List, Tuple
from pathlib import Path


GITHUB_URL_PATTERN = re.compile(
    r"https?://(?:www\.)?github\.com/([a-zA-Z0-9_.-]+)/([a-zA-Z0-9_.-]+?)(?:\.git|/.*)?$"
)


def parse_excel(file_path: str) -> List[str]:
    """Read Excel or CSV and pull out unique GitHub URLs."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix in (".xlsx", ".xls"):
        df = pd.read_excel(file_path, dtype=str)
    elif suffix == ".csv":
        df = pd.read_csv(file_path, dtype=str)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")

    urls: List[str] = []

    for col in df.columns:
        for cell in df[col].dropna():
            found = re.findall(
                r"https?://(?:www\.)?github\.com/[a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+",
                str(cell).strip()
            )
            urls.extend(found)

    seen = set()
    unique_urls = []
    for u in urls:
        norm = u.rstrip("/").removesuffix(".git")
        if norm not in seen:
            seen.add(norm)
            unique_urls.append(norm)

    return unique_urls


def validate_and_parse_urls(urls: List[str]) -> Tuple[List[Tuple[str, str]], List[str]]:
    """Validate GitHub URLs and turn them into (owner, repo) tuples."""
    valid: List[Tuple[str, str]] = []
    invalid: List[str] = []

    for url in urls:
        url = url.strip().rstrip("/").removesuffix(".git")
        match = GITHUB_URL_PATTERN.match(url)
        if match:
            valid.append((match.group(1), match.group(2)))
        else:
            invalid.append(url)

    return valid, invalid


def process_input_file(file_path: str) -> Tuple[List[Tuple[str, str]], List[str], int]:
    """Run the full parse-and-validate flow."""
    raw_urls = parse_excel(file_path)
    valid_repos, invalid_urls = validate_and_parse_urls(raw_urls)
    return valid_repos, invalid_urls, len(raw_urls)
