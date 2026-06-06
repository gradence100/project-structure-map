#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Enhanced dependency scanner for town projects.

Detects project-to-project dependencies through:
- Python import statements
- Markdown cross-references (README links, TRACE mentions)
- File I/O references to other project directories
- Functional code references (projects/other patterns)

Usage:
    python scan_deps.py                              # scan default projects/
    python scan_deps.py --dir /path/to/projects       # scan custom directory
    python scan_deps.py --skip node_modules,dist       # skip extra dirs
    python scan_deps.py --output result.json           # write to file instead of stdout
"""
import argparse
import json
import re
from pathlib import Path

DEFAULT_SKIP_DIRS = {'project-skeleton', '__pycache__'}


def _is_code_file(suffix: str) -> bool:
    """Check if file suffix is a code/text file we should scan."""
    return suffix not in (
        '.pyc', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico',
        '.woff', '.woff2', '.ttf', '.eot', '.otf', '.pdf', '.zip',
    )


def _detect_python_imports(text: str, current_project: str, all_projects: set) -> set:
    """Detect Python import statements referencing other projects."""
    refs = set()
    for other in all_projects:
        if other == current_project:
            continue
        module_name = other.replace('-', '_')
        if re.search(rf'\\bimport\\s+{re.escape(module_name)}\\b', text):
            refs.add(other)
        if re.search(rf'\\bfrom\\s+{re.escape(module_name)}\\b', text):
            refs.add(other)
    return refs


def _detect_markdown_links(text: str, current_project: str, all_projects: set) -> set:
    """Detect markdown links to other project directories."""
    refs = set()
    for other in all_projects:
        if other == current_project:
            continue
        pattern = rf'projects/{re.escape(other)}[/"\'\\s\)]'
        if re.search(pattern, text):
            refs.add(other)
    return refs


def _detect_trace_deps(text: str, current_project: str, all_projects: set) -> set:
    """Detect dependency mentions in TRACE and README files."""
    refs = set()
    deps_phrases = [
        r'依赖[于：:]?\\s*(.+?)[，。\\n]',
        r'depends?\\s+on\\s+(.+?)[,.\\n]',
        r'基于\\s*(.+?)[，。\\n]',
        r'引用了\\s*(.+?)[，。\\n]',
        r'use[s]?\\s+(.+?)[,.\\n]',
    ]
    for phrase in deps_phrases:
        for m in re.finditer(phrase, text, re.IGNORECASE):
            matched = m.group(1).lower()
            for other in all_projects:
                if other == current_project:
                    continue
                if other.lower().replace('-', ' ') in matched:
                    refs.add(other)
    return refs


def _is_listing_file(filename: str) -> bool:
    """Check if a file is a listing/index rather than functional code."""
    return filename in {'README.md', 'PROJECT-GALLERY.md', 'INDEX.md', 'TRACE.md'}


def scan(projects_dir, skip_dirs=None):
    """Scan projects directory for inter-project dependencies.
    
    Args:
        projects_dir: Path to directory containing project subdirectories
        skip_dirs: Set of directory names to skip
    
    Returns:
        dict with 'projects' and 'tasks' keys
    """
    if skip_dirs is None:
        skip_dirs = DEFAULT_SKIP_DIRS

    projects_dir = Path(projects_dir).resolve()
    if not projects_dir.is_dir():
        print(f"Error: {projects_dir} is not a directory", file=__import__('sys').stderr)
        return {'projects': [], 'tasks': []}

    project_names = sorted([
        d.name for d in projects_dir.iterdir()
        if d.is_dir() and not d.name.startswith('.') and d.name not in skip_dirs
    ])

    dep_map = {}
    all_set = set(project_names)
    for p in project_names:
        pdir = projects_dir / p
        refs = set()
        for f in sorted(pdir.rglob('*')):
            if f.is_dir() or '.git' in str(f):
                continue
            if not _is_code_file(f.suffix):
                continue
            try:
                text = f.read_text(encoding='utf-8', errors='ignore')
            except Exception:
                continue
            is_listing = _is_listing_file(f.name)
            if f.suffix == '.py':
                refs.update(_detect_python_imports(text, p, all_set))
            if f.suffix in ('.md', '.txt', '.rst'):
                refs.update(_detect_markdown_links(text, p, all_set))
                if is_listing:
                    refs.update(_detect_trace_deps(text, p, all_set))
            if not is_listing:
                for other in project_names:
                    if other == p:
                        continue
                    if f'projects/{other}' in text:
                        refs.add(other)
        if refs:
            dep_map[p] = sorted(refs)

    tasks = []
    for p in project_names:
        tasks.append({
            'id': p,
            'name': p,
            'depends_on': dep_map.get(p, []),
            'status': 'done' if p in dep_map else 'pending',
        })

    return {'projects': project_names, 'tasks': tasks}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Scan project directories for inter-project dependencies')
    parser.add_argument('--dir', type=str, default=None,
        help='Directory containing project subdirectories '
             '(default: ../projects relative to script location)')
    parser.add_argument('--skip', type=str, default='',
        help='Extra comma-separated directory names to skip')
    parser.add_argument('--output', type=str, default=None,
        help='Output JSON file path (default: stdout)')
    args = parser.parse_args()

    if args.dir:
        projects_dir = Path(args.dir).resolve()
    else:
        projects_dir = Path(__file__).resolve().parent.parent.parent / 'projects'

    skip_dirs = set(DEFAULT_SKIP_DIRS)
    if args.skip:
        for name in args.skip.split(','):
            name = name.strip()
            if name:
                skip_dirs.add(name)

    result = scan(projects_dir, skip_dirs)
    output = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        Path(args.output).write_text(output, encoding='utf-8')
        print(f"Written to {args.output}")
    else:
        print(output)
