"""Parse build logs for missing packages, files, tools, and environment variables."""

import re
from typing import List
from models import MissingItem

PATTERNS = [
    (r"ModuleNotFoundError: No module named '([^']+)'",
     "package", "Missing Python package: {0}", "pip install {0}"),
    (r"ImportError: cannot import name '([^']+)' from '([^']+)'",
     "package", "Import error: '{0}' not found in '{1}'", "pip install --upgrade {1}"),
    (r"ImportError: No module named ([^\s\n]+)",
     "package", "Missing Python module: {0}", "pip install {0}"),

    (r"Cannot find module '([^']+)'",
     "package", "Missing Node module: {0}", "npm install {0}"),
    (r"npm ERR! 404 Not Found.*'([^']+)'",
     "package", "npm package not found: {0}", "npm install {0}"),
    (r"Module not found: Error: Can't resolve '([^']+)'",
     "package", "Webpack can't resolve module: {0}", "npm install {0}"),

    (r"Could not resolve dependencies for project.*: Could not find artifact ([^\s]+)",
     "package", "Missing Maven artifact: {0}", "Add {0} to pom.xml dependencies"),
    (r"package ([^\s]+) does not exist",
     "package", "Missing Java package: {0}", "Add dependency for {0}"),
    (r"error: package ([^\s]+) does not exist",
     "package", "Missing Java package: {0}", None),

    (r'cannot find package "([^"]+)"',
     "package", "Missing Go package: {0}", "go get {0}"),
    (r'no required module provides ([^\s:]+)',
     "package", "Missing Go module: {0}", "go get {0}"),

    (r"error\[E0432\]: unresolved import `([^`]+)`",
     "package", "Missing Rust crate import: {0}", "cargo add {0}"),
    (r"no matching package named `([^`]+)`",
     "package", "Missing Rust crate: {0}", "cargo add {0}"),

    (r"\[Errno 2\] No such file or directory: '([^']+)'",
     "file", "Missing file: {0}", None),
    (r"ENOENT: no such file or directory, open '([^']+)'",
     "file", "Missing file: {0}", None),
    (r"error: could not read file `([^`]+)`",
     "file", "Missing file: {0}", None),
    (r"cannot find '([^']+)': No such file or directory",
     "file", "Missing file: {0}", None),

    (r"KeyError: '([A-Z_][A-Z0-9_]+)'",
     "env_var", "Missing environment variable: {0}", "export {0}=<value>"),
    (r"Environment variable ([A-Z_][A-Z0-9_]+) is not set",
     "env_var", "Missing env var: {0}", "export {0}=<value>"),
    (r"os\.environ\[.([A-Z_][A-Z0-9_]+).\]",
     "env_var", "Required environment variable: {0}", "export {0}=<value>"),

    (r"([a-zA-Z0-9_-]+): command not found",
     "system_dep", "Missing system command: {0}", "apt-get install {0}"),
    (r"sh: ([a-zA-Z0-9_-]+): not found",
     "system_dep", "Missing system tool: {0}", "apt-get install {0}"),

    (r"address already in use.*:(\d+)",
     "config", "Port {0} is already in use", None),
    (r"Database connection refused",
     "config", "Database not reachable", "Ensure database service is running"),
    (r"FATAL: password authentication failed",
     "config", "Database auth failed — check DB credentials", None),
]


def parse_build_output(output: str) -> List[MissingItem]:
    """Scan build output for known errors and return unique missing items."""
    items: List[MissingItem] = []
    seen: set = set()

    for pattern, item_type, desc_tmpl, fix_tmpl in PATTERNS:
        for match in re.finditer(pattern, output, re.IGNORECASE | re.MULTILINE):
            groups = match.groups()
            name = groups[0] if groups else match.group(0)
            key = (item_type, name)
            if key in seen:
                continue
            seen.add(key)

            try:
                description = desc_tmpl.format(*groups)
            except (IndexError, KeyError):
                description = desc_tmpl.format(name)

            fix = None
            if fix_tmpl:
                try:
                    fix = fix_tmpl.format(*groups)
                except (IndexError, KeyError):
                    fix = fix_tmpl.format(name)

            items.append(MissingItem(
                type=item_type,
                name=name,
                description=description,
                fix_command=fix,
            ))

    if not items and ("error" in output.lower() or "failed" in output.lower()):
        error_lines = [
            l.strip() for l in output.splitlines()
            if any(kw in l.lower() for kw in ["error:", "failed:", "fatal:", "exception:"])
            and len(l.strip()) > 5
        ]
        if error_lines:
            items.append(MissingItem(
                type="config",
                name="Build Error",
                description=error_lines[-1][:200],
                fix_command=None,
            ))

    return items[:15]  # keep the list manageable
