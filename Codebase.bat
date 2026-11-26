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
IGNORE_FILES = {'codebase_map.md', 'SpriteMapper.py'}
EXTS = {'.py', '.glsl', '.vert', '.frag', '.toml'}
PKG_ROOT = Path('src/collectiveconciousness')

def remove_readonly(func, path, _):
    os.chmod(path, stat.S_IWRITE)
    func(path)

def compact_python(src: str) -> str:
    if not STRIP_DOCS_AND_COMMENTS:
        return src
    try:
        tree = ast.parse(src)
        doc_lines = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.body and isinstance(node.body, ast.Expr) and isinstance(node.body.value, ast.Constant) and isinstance(node.body.value.value, str):
                    doc = node.body
                    doc_lines.update(range(doc.lineno, doc.end_lineno + 1))

        out_tokens = []
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                continue
            if tok.type == tokenize.STRING and tok.start in doc_lines:
                continue
            out_tokens.append(tok)

        cleaned = tokenize.untokenize(out_tokens)
        return '\n'.join(line.rstrip() for line in cleaned.splitlines() if line.strip())
    except Exception:
        return '\n'.join(line.rstrip() for line in src.splitlines() if line.strip() and not line.lstrip().startswith('#'))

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
            content = compact_python(raw) if p.suffix.lower() == '.py' else '\n'.join(l.rstrip() for l in raw.splitlines() if l.strip())
            rel = p.relative_to('.')
            all_files.append(rel)

            try:
                sub_dir = rel.parent.relative_to(PKG_ROOT)
            except ValueError:
                sub_dir = Path('.')

            folder_map.setdefault(sub_dir, []).append((rel, content))

for sub_dir in sorted(folder_map.keys(), key=lambda p: (len(p.parts), p.as_posix())):
    items = folder_map[sub_dir]
    if sub_dir == Path('.'):
        target_dir = out_root / 'Core'
        out_name = 'Core_bundle.py'
    else:
        target_dir = out_root / sub_dir
        out_name = f'{sub_dir.name}_bundle.py'

    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / out_name
    with open(out_file, 'w', encoding='utf-8') as out:
        out.write('# AUTO-GENERATED READ-ONLY BUNDLE — DO NOT EDIT\n')
        if sub_dir == Path('.'):
            out.write('# REPO TREE:\n' + '\n'.join(f'#   {p.as_posix()}' for p in all_files) + '\n\n')
        for rel, content in items:
            out.write(f'# === {rel.as_posix()} ===\n')
            if rel.suffix.lower() == '.py':
                out.write(f'{content}\n\n')
            else:
                out.write(f'"""\n{content}\n"""\n\n')
    os.chmod(out_file, stat.S_IREAD)

total_lines = sum(c.count('\n') + 2 for items in folder_map.values() for _, c in items)
print(f'Packed {len(all_files)} files into {len(folder_map)} read-only *_bundle.py file(s) (~{total_lines} total lines)')
