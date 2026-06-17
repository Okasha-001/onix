"""
ONIX — Workspace Janitor Agent
================================
Scans the project workspace for hygiene issues:
  - Dead files (Python modules never imported)
  - Orphan modules (no __init__.py reference)
  - Stale media cache files
  - Duplicate modules
  - Empty directories
  - Large unused files
  
Generates a cleanup report without automatically deleting anything.
The investigator reviews and approves deletions. (HITL)
"""
import os
import re
import logging
from pathlib import Path
from collections import defaultdict
from typing import Optional

logger = logging.getLogger(__name__)


class WorkspaceJanitor:
    """
    Workspace hygiene analyzer.
    
    Usage:
        janitor = WorkspaceJanitor("/path/to/onix")
        report = janitor.scan()
        print(report["summary"])
    """

    # Directories to skip
    SKIP_DIRS = {
        "__pycache__", ".git", ".venv", "venv", "env",
        "node_modules", ".mypy_cache", ".pytest_cache",
        ".eggs", "*.egg-info", "dist", "build",
    }

    # File extensions to analyze
    PYTHON_EXTS = {".py"}
    MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".mp4", ".webp", ".svg"}
    DATA_EXTS = {".json", ".csv", ".xlsx", ".db", ".sqlite"}

    def __init__(self, project_root: str = None):
        if project_root:
            self._root = Path(project_root)
        else:
            self._root = Path(__file__).parent.parent.parent  # onix/

    def scan(self) -> dict:
        """
        Perform a full workspace hygiene scan.
        
        Returns:
            Dict with issues found and recommendations
        """
        report = {
            "project_root": str(self._root),
            "total_files": 0,
            "total_python_files": 0,
            "total_size_mb": 0,
            "issues": [],
            "recommendations": [],
            "summary": "",
        }

        all_files = self._collect_files()
        report["total_files"] = len(all_files)

        python_files = [f for f in all_files if f.suffix == ".py"]
        report["total_python_files"] = len(python_files)

        total_size = sum(f.stat().st_size for f in all_files if f.exists())
        report["total_size_mb"] = round(total_size / (1024 * 1024), 2)

        # Run all checks
        report["issues"].extend(self._find_empty_files(python_files))
        report["issues"].extend(self._find_large_files(all_files))
        report["issues"].extend(self._find_empty_directories())
        report["issues"].extend(self._find_duplicate_filenames(all_files))
        report["issues"].extend(self._find_stale_cache_files(all_files))
        report["issues"].extend(self._find_orphan_files(python_files))
        report["issues"].extend(self._analyze_cache_health(all_files))

        # Generate summary
        issue_counts = defaultdict(int)
        for issue in report["issues"]:
            issue_counts[issue.get("type", "other")] += 1

        if not report["issues"]:
            report["summary"] = "Workspace is clean. No issues found."
        else:
            lines = [f"Found {len(report['issues'])} issue(s):"]
            for itype, count in sorted(issue_counts.items()):
                lines.append(f"  - {itype}: {count}")
            report["summary"] = "\n".join(lines)

        # Recommendations
        if issue_counts.get("empty_file", 0) > 0:
            report["recommendations"].append(
                "Review empty Python files — they may be placeholders or dead code"
            )
        if issue_counts.get("large_file", 0) > 0:
            report["recommendations"].append(
                "Large files detected — consider moving them to external storage"
            )
        if issue_counts.get("stale_cache", 0) > 0:
            report["recommendations"].append(
                "Stale cache files found — safe to delete for disk space recovery"
            )
        if issue_counts.get("orphan_file", 0) > 0:
            report["recommendations"].append(
                "Orphan python modules detected — verify if these are dead files or should be integrated"
            )
        if issue_counts.get("cache_warnings", 0) > 0:
            report["recommendations"].append(
                "Cache size is high — recommend clearing media cache for closed cases"
            )

        return report

    def _collect_files(self) -> list[Path]:
        """Recursively collect all project files."""
        files = []
        for dirpath, dirnames, filenames in os.walk(self._root):
            # Filter out skipped directories
            dirnames[:] = [
                d for d in dirnames
                if d not in self.SKIP_DIRS and not d.endswith(".egg-info")
            ]
            for fname in filenames:
                files.append(Path(dirpath) / fname)
        return files

    def _find_empty_files(self, python_files: list[Path]) -> list[dict]:
        """Find Python files that are empty or only have comments."""
        issues = []
        for f in python_files:
            try:
                content = f.read_text(encoding="utf-8", errors="ignore")
                # Strip comments and whitespace
                lines = [l.strip() for l in content.split("\n")
                         if l.strip() and not l.strip().startswith("#")]
                if not lines or (len(lines) == 1 and lines[0].startswith('"""')):
                    issues.append({
                        "type": "empty_file",
                        "filepath": str(f.relative_to(self._root)),
                        "size": f.stat().st_size,
                        "detail": "File is empty or contains only comments",
                    })
            except Exception:
                pass
        return issues

    def _find_large_files(self, all_files: list[Path],
                          threshold_mb: float = 10) -> list[dict]:
        """Find files larger than threshold."""
        issues = []
        for f in all_files:
            try:
                size = f.stat().st_size
                size_mb = size / (1024 * 1024)
                if size_mb > threshold_mb:
                    issues.append({
                        "type": "large_file",
                        "filepath": str(f.relative_to(self._root)),
                        "size_mb": round(size_mb, 2),
                        "detail": f"File is {size_mb:.1f}MB (threshold: {threshold_mb}MB)",
                    })
            except Exception:
                pass
        return issues

    def _find_empty_directories(self) -> list[dict]:
        """Find directories with no files."""
        issues = []
        for dirpath, dirnames, filenames in os.walk(self._root):
            dirnames[:] = [
                d for d in dirnames
                if d not in self.SKIP_DIRS
            ]
            path = Path(dirpath)
            if not filenames and not dirnames:
                try:
                    rel = path.relative_to(self._root)
                    issues.append({
                        "type": "empty_directory",
                        "filepath": str(rel),
                        "detail": "Directory is empty",
                    })
                except Exception:
                    pass
        return issues

    def _find_duplicate_filenames(self, all_files: list[Path]) -> list[dict]:
        """Find files with identical names in different directories."""
        name_map = defaultdict(list)
        for f in all_files:
            if f.suffix in self.PYTHON_EXTS:
                name_map[f.name].append(f)

        issues = []
        for name, paths in name_map.items():
            if len(paths) > 1 and name != "__init__.py":
                issues.append({
                    "type": "duplicate_filename",
                    "filepath": name,
                    "locations": [str(p.relative_to(self._root)) for p in paths],
                    "detail": f"File '{name}' exists in {len(paths)} locations",
                })
        return issues

    def _find_stale_cache_files(self, all_files: list[Path]) -> list[dict]:
        """Find stale cache and temporary files."""
        cache_patterns = [
            r".*\.pyc$", r".*\.pyo$", r".*\.log$",
            r".*\.tmp$", r".*\.bak$", r".*~$",
        ]
        issues = []
        for f in all_files:
            name = f.name.lower()
            for pattern in cache_patterns:
                if re.match(pattern, name):
                    try:
                        issues.append({
                            "type": "stale_cache",
                            "filepath": str(f.relative_to(self._root)),
                            "size": f.stat().st_size,
                            "detail": f"Cache/temporary file: {name}",
                        })
                    except Exception:
                        pass
                    break
        return issues

    def _find_orphan_files(self, python_files: list[Path]) -> list[dict]:
        """Find Python files that are never imported anywhere in the project."""
        imported_modules = set()
        import_re = re.compile(r'^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)')
        
        for f in python_files:
            try:
                content = f.read_text(encoding="utf-8", errors="ignore")
                for line in content.split("\n"):
                    match = import_re.match(line)
                    if match:
                        mod = match.group(1).split('.')[0]
                        imported_modules.add(mod)
            except Exception:
                pass

        issues = []
        for f in python_files:
            name = f.stem
            rel_path = f.relative_to(self._root)
            path_str = str(rel_path).replace('\\', '/')
            
            # Skip core files, test files, __init__ files
            if (name in ("main", "__init__", "setup") or name.startswith("test_") 
                or "venv" in path_str or "scratch" in path_str or ".gemini" in path_str):
                continue
                
            if name not in imported_modules and not any(name in imp for imp in imported_modules):
                issues.append({
                    "type": "orphan_file",
                    "filepath": str(rel_path),
                    "detail": f"Orphan Module: '{name}.py' is not imported anywhere in the project",
                })
        return issues

    def _analyze_cache_health(self, all_files: list[Path]) -> list[dict]:
        """Analyze cache directories size and health."""
        issues = []
        cache_size = 0
        cache_count = 0
        
        for f in all_files:
            path_str = str(f).lower()
            if "cache" in path_str or "temp" in path_str or ".tmp" in path_str:
                try:
                    cache_size += f.stat().st_size
                    cache_count += 1
                except Exception:
                    pass
                    
        cache_mb = cache_size / (1024 * 1024)
        if cache_mb > 1.0: # Trigger warning if cache size is > 1MB
            issues.append({
                "type": "cache_warnings",
                "filepath": "data/cache/",
                "size_mb": round(cache_mb, 2),
                "detail": f"Cache directory size is {cache_mb:.2f}MB across {cache_count} files. Recommend clearing to free space.",
            })
        return issues
