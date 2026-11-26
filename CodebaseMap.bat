@echo off
cd /d "%~dp0"
more +5 "%~f0" | uv run python -
goto :eof

from pathlib import Path
import ast, io, os, shutil, stat, tokenize

STRIP_DOCS_AND_COMMENTS = True
IGNORE_DIRS = {
    '.git', '.venv', 'venv', '__pycache__', '.uv',
    'build', 'dist', '.ruff_cache', '.pytest_cache',
    'Codebase', 'Libraries', 'Assets', 'Seeder'
}
IGNORE_FILES = {'codebase_map.md', 'codebase_map.py', 'SpriteMapper.py'}
EXTS = {'.py', '.glsl', '.vert', '.frag', '.toml'}
PKG_ROOT = Path('src/collectiveconciousness')

def remove_readonly(func, path, _):
    os.chmod(path, stat.S_IWRITE)
    func(path)

def comment_out(text: str) -> str:
    return '\n'.join(f'# {line}' if line.strip() else '#' for line in text.splitlines())

def compact_python(src: str) -> str:
    if not STRIP_DOCS_AND_COMMENTS:
        return src
    try:
        tree = ast.parse(src)
        doc_lines = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                    doc = node.body[0]
                    doc_lines.update(range(doc.lineno, doc.end_lineno + 1))

        out_tokens = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                continue
            if tok.type == tokenize.STRING and tok.start[0] in doc_lines:
                continue
            out_tokens.append(tok)

        cleaned = tokenize.untokenize(out_tokens)
        return '\n'.join(line.rstrip() for line in cleaned.splitlines() if line.strip())
    except Exception:
        return '\n'.join(line.rstrip() for line in src.splitlines() if line.strip() and not line.lstrip().startswith('#'))

def render_ascii_tree(paths: list[Path]) -> list[str]:
    tree: dict = {}
    for p in paths:
        cur = tree
        for part in p.parts:
            cur = cur.setdefault(part, {})

    lines = ['.']
    def walk(node: dict, prefix: str = ''):
        entries = sorted(node.items(), key=lambda kv: (len(kv[1]) == 0, kv[0].lower()))
        for idx, (name, child) in enumerate(entries):
            is_last = idx == len(entries) - 1
            connector = '└── ' if is_last else '├── '
            lines.append(f'{prefix}{connector}{name}{"/" if child else ""}')
            if child:
                walk(child, prefix + ('    ' if is_last else '│   '))

    walk(tree)
    return lines

out_root = Path('Codebase')
if out_root.exists():
    shutil.rmtree(out_root, onerror=remove_readonly)
out_root.mkdir()

folder_map: dict[Path, list[tuple[Path, str]]] = {}
all_files: list[Path] = []

for root, dirs, fnames in os.walk('.'):
    dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS and not d.startswith('.'))
    root_path = Path(root)
    for f in sorted(fnames):
        if f in IGNORE_FILES or (f == '__init__.py' and root_path != PKG_ROOT):
            continue
        p = root_path / f
        if p.suffix.lower() in EXTS:
            raw = p.read_text(encoding='utf-8', errors='ignore').strip()
            if not raw:
                continue
            rel = p.relative_to('.')
            all_files.append(rel)
            content = compact_python(raw) if p.suffix.lower() == '.py' else '\n'.join(l.rstrip() for l in raw.splitlines() if l.strip())

            try:
                sub_dir = rel.parent.relative_to(PKG_ROOT)
            except ValueError:
                sub_dir = Path('.')

            folder_map.setdefault(sub_dir, []).append((rel, content))

# 1. Generate mirrored *_bundle.py files (100% commented out)
bundle_index: list[str] = []
for sub_dir in sorted(folder_map.keys(), key=lambda p: (len(p.parts), p.as_posix())):
    items = folder_map[sub_dir]
    if sub_dir == Path('.'):
        target_dir = out_root / 'Core'
        out_name = 'Core_bundle.py'
        src_label = 'Root & src/collectiveconciousness/*'
    else:
        target_dir = out_root / sub_dir
        out_name = f'{sub_dir.name}_bundle.py'
        src_label = f'src/collectiveconciousness/{sub_dir.as_posix()}/*'

    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / out_name
    bundle_rel = out_file.as_posix()
    bundle_index.append(f'{bundle_rel:<58} -> {src_label} ({len(items)} files)')

    with open(out_file, 'w', encoding='utf-8') as out:
        out.write('# AUTO-GENERATED READ-ONLY BUNDLE — DO NOT EDIT\n')
        for rel, content in items:
            out.write(f'# === {rel.as_posix()} ===\n')
            out.write(comment_out(content) + '\n#\n')
    os.chmod(out_file, stat.S_IREAD)

# 2. Generate pure directory & bundle map: Codebase/codebase_map.py
map_file = out_root / 'codebase_map.py'
with open(map_file, 'w', encoding='utf-8') as out:
    out.write('# AUTO-GENERATED PROJECT DIRECTORY MAP — DO NOT EDIT\n')
    out.write('# ============================================================================\n')
    out.write('# 1. BUNDLE INDEX (Attach the relevant *_bundle.py for implementation details)\n')
    out.write('# ============================================================================\n')
    for line in bundle_index:
        out.write(f'#   {line}\n')
    out.write('#\n# ============================================================================\n')
    out.write('# 2. DIRECTORY & FILE TREE\n')
    out.write('# ============================================================================\n')
    for tree_line in render_ascii_tree(all_files):
        out.write(f'#   {tree_line}\n')
os.chmod(map_file, stat.S_IREAD)

print(f'Generated pure directory map Codebase/codebase_map.py + {len(folder_map)} *_bundle.py file(s).')
