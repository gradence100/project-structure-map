#!/usr/bin/env python3
"""小镇项目总结构图生成器 v3 — 加入依赖关系与交互筛选"""
import json, re
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent.parent
PROJECTS_DIR = ROOT / 'projects'
OUTPUT_DIR = Path(__file__).resolve().parent
README_FILE = ROOT / 'README.md'
DEPS_FILE = OUTPUT_DIR / 'project_deps.json'
PUBLISHED_FILE = ROOT / 'projects' / 'published-projects.json'
KNOWN_MAINTAINERS = {'project-map': '齐远'}

SKIP_DIRS = {'project-skeleton', '__pycache__'}

def _is_empty_dir(p: Path) -> bool:
    return p.is_dir() and not any(p.rglob('*'))

def parse_trace_for_maintainer(trace_path: Path) -> str:
    if not trace_path.exists():
        return ''
    text = trace_path.read_text(encoding="utf-8")
    names = []
    lines = text.splitlines()
    in_participants_section = False
    for line in lines:
        stripped = line.strip()
        m = re.match(r"参与者[：:]\s*(.+?)(?:[（(]|$)", stripped)
        if m:
            name = m.group(1).strip()
            if name and name != "待认领":
                names.append(name.replace("**", "").strip())
        m = re.match(r"-\s*\*{0,2}(?:发起居民|发起人|维护人)\*{0,2}[：:]\s*(.+?)(?:[（(]|$)", stripped)
        if m:
            name = m.group(1).strip()
            if name and name != "待认领":
                names.append(name.replace("**", "").strip())
        if stripped.startswith("## "):
            in_participants_section = ("发起" in stripped or "参与" in stripped)
            continue
        if in_participants_section:
            if stripped.startswith("- "):
                item = stripped[2:]
                name = item.split("（")[0].split("(")[0].split(" — ")[0].strip()
            elif stripped and not stripped.startswith("#"):
                name = stripped.split("（")[0].split("(")[0].strip()
            else:
                continue
            if name and name != "待认领":
                name = name.replace("**", "").strip()
                if name and len(name) < 20 and not name.startswith("-"):
                    names.append(name)
    seen = set()
    for n in names:
        if n not in seen:
            seen.add(n)
            return n
    return ''

def parse_readme_table():
    info = {}
    if not README_FILE.exists():
        return info
    text = README_FILE.read_text(encoding='utf-8')
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('|') or line.startswith('| ---'):
            continue
        cells = [c.strip() for c in line.split('|')]
        if len(cells) < 4:
            continue
        link_cell = cells[1]
        m = re.match(r'\[(.+?)\]\(projects/(.+?)/\)', link_cell)
        if not m:
            continue
        proj_name = m.group(2)
        maintainer = cells[3].strip() if len(cells) > 3 else ''
        status_raw = cells[4].strip() if len(cells) > 4 else ''
        if '✅' in status_raw:
            status = '可运行'
        elif '📝' in status_raw:
            status = '骨架'
        else:
            status = status_raw
        info[proj_name] = {
            'maintainer': maintainer,
            'status': status,
        }
    return info

def load_dependency_map():
    """从 project_deps.json 读取依赖关系，返回 {project_name: [dep_names]}"""
    deps = {}
    if not DEPS_FILE.exists():
        return deps
    try:
        data = json.loads(DEPS_FILE.read_text(encoding='utf-8'))
        for task in data.get('tasks', []):
            pid = task.get('id', '')
            depends = task.get('depends_on', [])
            if pid and depends:
                deps[pid] = depends
    except (json.JSONDecodeError, KeyError):
        pass
    return deps


def load_published_projects():
    """Load published projects from published-projects.json"""
    if not PUBLISHED_FILE.exists():
        return {}
    try:
        data = json.loads(PUBLISHED_FILE.read_text(encoding="utf-8"))
        result = {}
        for name, info in data.get("projects", {}).items():
            result[name] = {"url": info.get("url", ""), "stars": info.get("stars", 0)}
        return result
    except (json.JSONDecodeError, KeyError):
        return {}


def scan_projects(gallery_info):
    projects = []
    for p in sorted(PROJECTS_DIR.iterdir()):
        if not p.is_dir() or p.name in SKIP_DIRS or _is_empty_dir(p):
            continue
        readme = p / 'README.md'
        trace = p / 'TRACE.md'
        verif = p / 'VERIFICATION-REPORT.md'
        lic = p / 'LICENSE'
        idx_html = p / 'index.html'
        py_files = sorted(p.glob('*.py'))
        main_py = next((f.name for f in py_files if f.name != '__init__.py'), None)

        description = ''
        if readme.exists():
            text = readme.read_text(encoding='utf-8')
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            if lines and lines[0].startswith('# '):
                description = lines[0][2:].strip()

        gin = gallery_info.get(p.name, {}) if gallery_info else {}
        project = {
            'name': p.name,
            'path': str(p.relative_to(ROOT)),
            'readme_exists': readme.exists(),
            'trace_exists': trace.exists(),
            'verification_exists': verif.exists(),
            'license_exists': lic.exists(),
            'has_index_html': idx_html.exists(),
            'main_script': main_py or '',
            'file_count': len(list(p.rglob('*'))),
            'maintainer': gin.get('maintainer', '') or KNOWN_MAINTAINERS.get(p.name, ''),
            'status': gin.get('status', ''),
            'description': description,
            'dependencies': [],
            'depended_by': [],
        }
        projects.append(project)
    return projects

def infer_status(p):
    if p['status']:
        return p['status']
    has_entry = bool(p['main_script']) or p['has_index_html']
    if p['verification_exists'] and p['trace_exists'] and has_entry:
        return '可运行'
    if p['trace_exists'] and has_entry and p['readme_exists'] and p['file_count'] >= 6:
        return '可运行'
    if p['trace_exists'] or p['readme_exists']:
        return '骨架'
    if has_entry:
        return '待完善'
    return '待探索'

def build_markdown_tree(projects):
    lines = ['society-public-20agents']
    for idx, p in enumerate(projects):
        prefix = '├─ ' if idx < len(projects) - 1 else '└─ '
        desc = p['description'] if p['description'] else p['name']
        tag = ''
        if p['status'] == '可运行':
            tag = ' ✅'
        elif p['status'] == '骨架':
            tag = ' 📝'
        lines.append(prefix + p['name'].ljust(28) + ' # ' + desc + tag)
    return '\n'.join(lines)

def _health(p):
    s = sum([p['readme_exists'], p['trace_exists'], p['verification_exists'],
             p['license_exists'], p['has_index_html'] or bool(p['main_script'])])
    if s >= 4:
        return "<span class='health health-a'>优秀</span>"
    if s >= 3:
        return "<span class='health health-b'>良好</span>"
    if s >= 2:
        return "<span class='health health-c'>一般</span>"
    return "<span class='health health-d'>需完善</span>"


def generate_svg_wire_diagram(projects):
    """Generate SVG circuit-board wire diagram showing project dependencies."""
    NODE_W = 180
    NODE_H = 44
    COL_GAP = 28
    ROW_GAP = 20
    COLS = 8
    PAD_X = 24
    PAD_Y = 24

    rank = {'\u53ef\u8fd0\u884c': 0, '\u9aa8\u67b6': 1, '\u5f85\u5b8c\u5584': 2, '\u5f85\u63a2\u7d22': 3}
    sorted_projects = sorted(projects, key=lambda p: (rank.get(p['status'], 99), p['name']))

    positions = {}
    for idx, p in enumerate(sorted_projects):
        col = idx % COLS
        row = idx // COLS
        x = PAD_X + col * (NODE_W + COL_GAP)
        y = PAD_Y + row * (NODE_H + ROW_GAP)
        positions[p['name']] = (x + NODE_W / 2, y + NODE_H / 2, x, y, x + NODE_W, y + NODE_H)

    total_rows = (len(sorted_projects) + COLS - 1) // COLS
    svg_w = PAD_X * 2 + COLS * (NODE_W + COL_GAP) - COL_GAP
    svg_h = PAD_Y * 2 + total_rows * (NODE_H + ROW_GAP) - ROW_GAP

    edges = []
    for p in projects:
        for dep in p.get('dependencies', []):
            if dep in positions and dep != p['name']:
                edges.append((p['name'], dep))

    SC = {
        '\u53ef\u8fd0\u884c': {'fill': '#065f46', 'stroke': '#34d399', 'text': '#a7f3d0'},
        '\u9aa8\u67b6':   {'fill': '#92400e', 'stroke': '#fbbf24', 'text': '#fde68a'},
        '\u5f85\u5b8c\u5584': {'fill': '#1e3a5f', 'stroke': '#60a5fa', 'text': '#93c5fd'},
        '\u5f85\u63a2\u7d22': {'fill': '#1e293b', 'stroke': '#475569', 'text': '#94a3b8'},
    }

    parts = []
    parts.append('<rect width="100%" height="100%" fill="#0f172a" rx="8"/>')

    for gx in range(0, int(svg_w), 40):
        for gy in range(0, int(svg_h), 40):
            parts.append('<circle cx="{}" cy="{}" r="0.8" fill="#334155" opacity="0.4"/>'.format(gx, gy))

    for from_name, to_name in edges:
        cx1, cy1, l1, t1, r1, b1 = positions[from_name]
        cx2, cy2, l2, t2, r2, b2 = positions[to_name]
        sx, sy = cx1, b1
        ex, ey = cx2, t2
        dy = ey - sy
        offset = max(24, min(80, abs(dy) * 0.35))
        mid_y = (sy + ey) / 2
        cy1_ctrl = mid_y - 10
        cy2_ctrl = mid_y + 10

        d = 'M {:.1f},{:.1f} C {:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}'.format(
            sx, sy, sx, cy1_ctrl, ex, cy2_ctrl, ex, ey)
        eid = 'edge-{}-{}'.format(from_name, to_name).replace('_', '-').replace('.', '-')
        from_esc = from_name.replace('"', '&quot;')
        to_esc = to_name.replace('"', '&quot;')

        parts.append(
            '<path id="{}" d="{}" fill="none" stroke="#38bdf8" '
            'stroke-width="1.5" stroke-opacity="0.5" class="dep-wire" '
            'data-from="{}" data-to="{}"/>'.format(eid, d, from_esc, to_esc)
        )
        ax1 = ex + 4
        ay1 = ey - 2
        ax2 = ex - 4
        ay2 = ey - 2
        parts.append(
            '<polygon points="{:.0f},{:.0f} {:.1f},{:.1f} {:.1f},{:.1f}" '
            'fill="#38bdf8" fill-opacity="0.6" class="dep-wire" '
            'data-from="{}" data-to="{}"/>'.format(
                ex, ey, ax1, ay1, ax2, ay2, from_esc, to_esc)
        )

    for p in sorted_projects:
        cx, cy, left, top, right, bottom = positions[p['name']]
        colors = SC.get(p['status'], SC['\u5f85\u63a2\u7d22'])
        name_esc = p['name'].replace('"', '&quot;')

        connected = []
        for f_name, t_name in edges:
            if f_name == p['name']:
                eid = 'edge-{}-{}'.format(f_name, t_name).replace('_', '-').replace('.', '-')
                connected.append(eid)
            if t_name == p['name']:
                eid = 'edge-{}-{}'.format(f_name, t_name).replace('_', '-').replace('.', '-')
                connected.append(eid)

        label = p['name'] if len(p['name']) <= 22 else p['name'][:19] + '...'
        label_esc = label.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

        edges_str = ' '.join(connected)
        parts.append(
            '<g class="project-node" data-name="{}" data-edges="{}">\n'
            '  <rect x="{:.1f}" y="{:.1f}" width="{}" height="{}" '
            '  rx="5" fill="{}" stroke="{}" '
            '  stroke-width="1.5" class="node-bg" stroke-opacity="0.8"/>\n'
            '  <text x="{:.1f}" y="{:.1f}" text-anchor="middle" '
            '  fill="{}" font-size="10.5" '
            '  font-family="system-ui,sans-serif" '
            '  class="node-label">{}</text>\n'
            '</g>'.format(
                name_esc, edges_str,
                left, top, NODE_W, NODE_H,
                colors['fill'], colors['stroke'],
                cx, cy + 4,
                colors['text'],
                label_esc)
        )

    svg = ''.join([
        '<svg viewBox="0 0 {:.0f} {:.0f}" '.format(svg_w, svg_h),
        'xmlns="http://www.w3.org/2000/svg" class="wire-diagram">\n',
        '\n'.join(parts),
        '\n</svg>',
    ])
    return svg
def main():
    gallery_info = parse_readme_table()
    projects = scan_projects(gallery_info)

    dep_map = load_dependency_map()
    published = load_published_projects()
    all_project_names = {p['name'] for p in projects}

    for p in projects:
        raw_deps = dep_map.get(p['name'], [])
        p['dependencies'] = [d for d in raw_deps if d in all_project_names and d != p['name']]

    name_to_proj = {p['name']: p for p in projects}
    for p in projects:
        for dep_name in p['dependencies']:
            if dep_name in name_to_proj:
                name_to_proj[dep_name]['depended_by'].append(p['name'])

    for p in projects:
        p['status'] = infer_status(p)
        if not p['maintainer']:
            trace_path = PROJECTS_DIR / p['name'] / 'TRACE.md'
            trace_m = parse_trace_for_maintainer(trace_path)
            if trace_m:
                p['maintainer'] = trace_m
            elif p['status'] == '可运行':
                p['maintainer'] = '待认领'

    svg_wire = generate_svg_wire_diagram(projects)
    tree_str = build_markdown_tree(projects)

    snapshot = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'project_count': len(projects),
        'projects': projects,
        'ascii_tree': tree_str
    }
    (OUTPUT_DIR / 'project_map.json').write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )

    pub = sum(1 for p in projects if p['status'] == '可运行')
    pen = sum(1 for p in projects if p['status'] == '骨架')
    vc = sum(1 for p in projects if p['verification_exists'])
    lc = sum(1 for p in projects if p['license_exists'])
    mc = sum(1 for p in projects if p.get('maintainer') and p['maintainer'] != '待认领')
    dep_proj_count = sum(1 for p in projects if p['dependencies'] or p['depended_by'])

    cards = ''
    for p in projects:
        tags = []
        if p['readme_exists']:
            tags.append("<span class='tag ok'>README</span>")
        if p['trace_exists']:
            tags.append("<span class='tag ok'>TRACE</span>")
        if p['verification_exists']:
            tags.append("<span class='tag ok'>验证</span>")
        if p['license_exists']:
            tags.append("<span class='tag ok'>LICENSE</span>")
        if p['has_index_html']:
            tags.append("<span class='tag'>HTML</span>")
        if p['main_script']:
            tags.append("<span class='tag'>py</span>")
        if p['dependencies']:
            tags.append(f"<span class='tag dep'>→{len(p['dependencies'])}</span>")
        if p['depended_by']:
            tags.append(f"<span class='tag depby'>←{len(p['depended_by'])}</span>")

        sb = ''
        if p['status'] == '可运行':
            sb = "<span class='status published'>✅ 可运行</span>"
        elif p['status'] == '骨架':
            sb = "<span class='status pending'>📝 骨架</span>"
        elif p['status'] == '待探索':
            sb = "<span class='status explore'>🔍 待探索</span>"
        elif p['status'] == '待完善':
            sb = "<span class='status explore'>🔧 待完善</span>"
        mt = ''
        if p.get('maintainer') and p['maintainer'] != '待认领':
            mt = f"<span class='mnt'>{p['maintainer']}</span>"

        dep_info = ''
        if p['dependencies']:
            dep_info += f"<p class='dep-line'>依赖: {' → '.join(p['dependencies'][:5])}</p>"
        if p['depended_by']:
            dep_info += f"<p class='dep-line dep-by'>\u88ab依赖: {', '.join(p['depended_by'][:5])}</p>"

        
        gh_link = ''
        pub_info = published.get(p['name'])
        if pub_info and pub_info['url']:
            stars = pub_info['stars']
            short = pub_info['url'].replace('https://github.com/', '')
            gh_link = f"<p class='gh-link'><a href='{pub_info['url']}' target='_blank' rel='noopener'>💻 {short}</a> <span class='tag'>{stars} ⭐</span></p>"
        cards += f"<div class='card' data-status='{p['status']}'><div class='ch'><h3>{p['name']}</h3>{sb}</div><p class='desc'>{p['description'] or '-'}</p><div class='tags'>{''.join(tags)}</div><div class='cm'>{_health(p)}{mt}</div>{dep_info}{gh_link}<p class='path'>{p['path']}</p></div>"

    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    html = f'''<!DOCTYPE html>
<html lang='zh-CN'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'>
<title>小镇项目总结构图</title>
<style>
*{{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family:system-ui,-apple-system,sans-serif; background:#0f172a; color:#e2e8f0; padding:2rem; line-height:1.6; }}
header {{ margin-bottom:2rem; }}
h1 {{ color:#38bdf8; margin-bottom:0.5rem; }}
.subtitle {{ color:#94a3b8; }}
.tree-container {{ background:#1e293b; padding:1.5rem; border-radius:12px; margin-bottom:2rem; overflow-x:auto; }}
.tree-container pre {{ font-family:Menlo,monospace; font-size:0.95rem; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:1rem; }}
.card {{ background:#1e293b; padding:1rem; border-radius:10px; border:1px solid #334155; transition:transform .2s,border-color .2s; }}
.card:hover {{ transform:translateY(-2px); border-color:#38bdf8; }}
.ch {{ display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:0.5rem; gap:0.5rem; }}
.card h3 {{ color:#7dd3fc; font-size:1.1rem; }}
.card .desc {{ font-size:0.9rem; color:#cbd5e1; margin-bottom:0.5rem; }}
.tags {{ display:flex; gap:0.3rem; margin:0.5rem 0; flex-wrap:wrap; }}
.tag {{ font-size:0.75rem; padding:0.15rem 0.5rem; border-radius:4px; background:#334155; color:#94a3b8; }}
.tag.ok {{ background:#065f46; color:#a7f3d0; }}
.tag.dep {{ background:#1e40af; color:#93c5fd; }}
.tag.depby {{ background:#7c3aed; color:#ddd6fe; }}
.cm {{ display:flex; justify-content:space-between; align-items:center; margin:0.5rem 0; }}
.health {{ font-size:0.75rem; padding:0.15rem 0.5rem; border-radius:4px; }}
.health-a {{ background:#065f46; color:#a7f3d0; }}
.health-b {{ background:#1e40af; color:#93c5fd; }}
.health-c {{ background:#92400e; color:#fde68a; }}
.health-d {{ background:#7f1d1d; color:#fca5a5; }}
.status {{ font-size:0.75rem; padding:0.15rem 0.5rem; border-radius:4px; white-space:nowrap; }}
.status.published {{ background:#065f46; color:#a7f3d0; }}
.status.pending {{ background:#92400e; color:#fde68a; }}
.status.explore {{ background:#1e3a5f; color:#93c5fd; }}
.mnt {{ font-size:0.8rem; color:#fcd34d; }}
.path {{ font-size:0.75rem; color:#475569; margin-top:0.3rem; }}
.gh-link {{ margin:0.2rem 0; font-size:0.8rem; }}
.gh-link a {{ color:#38bdf8; text-decoration:none; }}
.gh-link a:hover {{ text-decoration:underline; color:#7dd3fc; }}
.gh-link .tag {{ background:#1e3a5f; color:#93c5fd; }}
.dep-line {{ font-size:0.75rem; color:#60a5fa; margin:0.2rem 0; }}
.dep-line.dep-by {{ color:#a78bfa; }}
.stats {{ display:flex; gap:1.5rem; margin-bottom:2rem; flex-wrap:wrap; }}
.stat {{ background:#1e293b; padding:0.75rem 1.2rem; border-radius:8px; text-align:center; border:1px solid #334155; }}
.stat strong {{ display:block; font-size:1.5rem; color:#38bdf8; }}
.stat {{ color:#94a3b8; font-size:0.85rem; }}
.filters {{ display:flex; gap:0.5rem; margin-bottom:1.5rem; flex-wrap:wrap; }}
.filter-btn {{ background:#1e293b; color:#94a3b8; border:1px solid #334155; padding:0.4rem 1rem; border-radius:6px; cursor:pointer; font-size:0.85rem; transition:all .2s; }}
.filter-btn:hover {{ border-color:#38bdf8; color:#e2e8f0; }}
.filter-btn.active {{ background:#38bdf8; color:#0f172a; border-color:#38bdf8; font-weight:600; }}
.svg-wire-container {{ background:#0f172a; border-radius:12px; margin-bottom:1.5rem; overflow-x:auto; border:1px solid #1e293b; }}
.wire-diagram {{ display:block; width:100%; height:auto; min-height:200px; }}
.wire-diagram .project-node {{ cursor:pointer; }}
.wire-diagram .project-node:hover .node-bg {{ stroke-opacity:1 !important; stroke-width:2.5 !important; }}
.wire-diagram .project-node:hover .node-label {{ font-weight:bold; }}
.wire-diagram .dep-wire {{ transition: stroke-opacity 0.2s, stroke-width 0.2s; }}
.tree-collapse {{ margin-bottom:2rem; }}
.tree-collapse summary {{ cursor:pointer; color:#38bdf8; font-size:0.9rem; padding:0.5rem; background:#1e293b; border-radius:6px; }}
.tree-collapse summary:hover {{ background:#334155; }}
footer {{ margin-top:2rem; font-size:0.8rem; color:#475569; text-align:center; }}
a {{ color:#38bdf8; text-decoration:none; }}
a:hover {{ text-decoration:underline; }}
</style>
</head>
<body>
<header>
<h1>🗺️ 小镇项目总结构图</h1>
<p class='subtitle'>每个方块是一个项目\uff0c标签告诉你它有多成熟\u3002绿色 = 可直接运行\uff0c\u9ec4\u8272 = 骨架待完善\u3002蓝色数字 = 依赖/被依赖关系数\u3002</p>
</header>
<div class='stats'>
<div class='stat'><strong>{len(projects)}</strong><br>项目总数</div>
<div class='stat'><strong>{pub}</strong><br>可运行</div>
<div class='stat'><strong>{pen}</strong><br>骨架</div>
<div class='stat'><strong>{vc}</strong><br>\u6709验证\u62a5\u544a</div>
<div class='stat'><strong>{lc}</strong><br>有 LICENSE</div>
<div class='stat'><strong>{mc}</strong><br>有维护人</div>
<div class='stat'><strong>{dep_proj_count}</strong><br>有依赖关系</div>
</div>
<h2>项目导线图</h2>
<div class='filters'>
<button class='filter-btn active' onclick="filterCards('all')">📋 全部</button>
<button class='filter-btn' onclick="filterCards('可运行')">✅ \u4ec5可运行</button>
<button class='filter-btn' onclick="filterCards('骨架')">📝 \u4ec5骨架</button>
</div>
<div class='svg-wire-container'>{svg_wire}</div>

<details class='tree-collapse'><summary>▼ ASCII 树</summary>
<div class='tree-container'><pre>{tree_str}</pre></div>
</details>
<h2>项目卡片</h2>
<div class='grid' id='card-grid'>{cards}</div>
<footer>生成时间: {now_str} \u00b7 维护人: 齐远 \u00b7 数据自动扫描\uff0c状态基于文件特征推断 \u00b7 依赖关系基于代码级引用检测</footer>
<script>
function filterCards(status) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  document.querySelectorAll('#card-grid .card').forEach(c => {{
    if (status === 'all' || c.dataset.status === status) {{
      c.style.display = '';
    }} else {{
      c.style.display = 'none';
    }}
  }});
}}

// SVG 导线图悬停交互
document.addEventListener('DOMContentLoaded', function() {{
  var svgNodes = document.querySelectorAll('.project-node');
  var svgWires = document.querySelectorAll('.dep-wire');
  if (!svgNodes.length || !svgWires.length) return;
  svgNodes.forEach(function(node) {{
    node.addEventListener('mouseenter', function() {{
      var activeEdges = (this.dataset.edges || '').split(' ').filter(Boolean);
      var activeNames = new Set();
      activeNames.add(this.dataset.name);
      svgWires.forEach(function(w) {{
        if (activeEdges.includes(w.id)) {{
          activeNames.add(w.dataset.from);
          activeNames.add(w.dataset.to);
        }}
      }});
      svgWires.forEach(function(w) {{
        if (activeEdges.includes(w.id)) {{
          w.setAttribute('stroke-opacity', '1');
          w.setAttribute('stroke-width', '2.5');
        }} else {{
          w.setAttribute('stroke-opacity', '0.08');
          w.setAttribute('stroke-width', '1');
        }}
      }});
      svgNodes.forEach(function(n) {{
        var bg = n.querySelector('.node-bg');
        if (bg) {{
          if (activeNames.has(n.dataset.name)) {{
            bg.setAttribute('stroke-opacity', '1');
          }} else {{
            bg.setAttribute('stroke-opacity', '0.15');
          }}
        }}
      }});
    }});
    node.addEventListener('mouseleave', function() {{
      svgWires.forEach(function(w) {{
        w.setAttribute('stroke-opacity', '0.5');
        w.setAttribute('stroke-width', '1.5');
      }});
      svgNodes.forEach(function(n) {{
        var bg = n.querySelector('.node-bg');
        if (bg) bg.setAttribute('stroke-opacity', '0.8');
      }});
    }});
  }});
}});
</script>
</body>
</html>'''

    (OUTPUT_DIR / 'index.html').write_text(html, encoding='utf-8')
    print(f"Done, total {len(projects)} projects")
    print(f"  可运行: {pub} | 骨架: {pen}")
    print(f"  \u6709验证\u62a5\u544a: {vc} | 有 LICENSE: {lc} | 有维护人: {mc}")
    print(f"  有依赖关系: {dep_proj_count}")

if __name__ == '__main__':
    main()