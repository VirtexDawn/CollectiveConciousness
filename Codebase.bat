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
IGNORE_FILES = {'codebase_map.md', 'codebase_map.py', 'codebase_erd.py', 'SpriteMapper.py'}
EXTS = {'.py', '.glsl', '.vert', '.frag', '.toml'}
PKG_ROOT = Path('src/collectiveconciousness')
PKG_NAME = 'collectiveconciousness'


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
                if (
                    node.body
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)
                ):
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
        return '\n'.join(
            line.rstrip() for line in src.splitlines() if line.strip() and not line.lstrip().startswith('#')
        )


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


def path_to_module(rel_path: Path) -> str:
    try:
        sub = rel_path.relative_to(PKG_ROOT)
        parts = [PKG_NAME] + list(sub.with_suffix('').parts)
    except ValueError:
        parts = list(rel_path.with_suffix('').parts)
    if parts[-1] == '__init__':
        parts = parts[:-1]
    return '.'.join(parts)


def analyze_python_relations(raw_files: dict[Path, str]) -> tuple[dict, dict]:
    """
    Returns:
      - entities: {rel_path: {'module': str, 'classes': [...], 'functions': [...]}}
      - relations: {rel_path: {target_rel_path: set_of_imported_symbols}}
    """
    mod_to_path: dict[str, Path] = {}
    entities: dict[Path, dict] = {}

    for rel in raw_files:
        if rel.suffix.lower() != '.py':
            continue
        mod = path_to_module(rel)
        mod_to_path[mod] = rel
        entities[rel] = {'module': mod, 'classes': [], 'functions': []}

    relations: dict[Path, dict[Path, set[str]]] = {rel: {} for rel in entities}

    for rel, mod in ((r, d['module']) for r, d in entities.items()):
        try:
            tree = ast.parse(raw_files[rel])
        except Exception:
            continue

        # Collect top-level definitions (the "entity attributes")
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                entities[rel]['classes'].append(node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                entities[rel]['functions'].append(node.name)

        # Resolve internal imports (the "entity relations")
        pkg_parts = mod.split('.') if rel.name == '__init__.py' else mod.split('.')[:-1]

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = mod_to_path.get(alias.name)
                    if target and target != rel:
                        relations[rel].setdefault(target, set()).add(f'import {alias.name}')

            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    up = node.level - 1
                    base_parts = pkg_parts[: len(pkg_parts) - up] if up <= len(pkg_parts) else []
                    base_mod = '.'.join(base_parts + ([node.module] if node.module else []))
                else:
                    base_mod = node.module or ''

                if not base_mod:
                    continue

                # Case A: `from pkg.sub import module_file`
                for alias in node.names:
                    sub_mod = f'{base_mod}.{alias.name}'
                    if sub_mod in mod_to_path and mod_to_path[sub_mod] != rel:
                        relations[rel].setdefault(mod_to_path[sub_mod], set()).add(f'module:{alias.name}')
                    # Case B: `from pkg.module_file import func_or_class`
                    elif base_mod in mod_to_path and mod_to_path[base_mod] != rel:
                        relations[rel].setdefault(mod_to_path[base_mod], set()).add(alias.name)

    return entities, relations


out_root = Path('Codebase')
if out_root.exists():
    shutil.rmtree(out_root, onerror=remove_readonly)
out_root.mkdir()

folder_map: dict[Path, list[tuple[Path, str]]] = {}
raw_files: dict[Path, str] = {}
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
            raw_files[rel] = raw
            content = (
                compact_python(raw)
                if p.suffix.lower() == '.py'
                else '\n'.join(l.rstrip() for l in raw.splitlines() if l.strip())
            )

            try:
                sub_dir = rel.parent.relative_to(PKG_ROOT)
            except ValueError:
                sub_dir = Path('.')

            folder_map.setdefault(sub_dir, []).append((rel, content))

# Analyze script-to-script dependencies
entities, relations = analyze_python_relations(raw_files)

# Map each file to its group/folder name
file_to_group: dict[Path, str] = {}
for sub_dir, items in folder_map.items():
    group_name = 'Core' if sub_dir == Path('.') else sub_dir.as_posix()
    for rel, _ in items:
        file_to_group[rel] = group_name

# 1. Generate mirrored *_bundle.py & *_erd.py files per folder
bundle_index: list[str] = []
erd_index: list[str] = []
folder_edges: dict[tuple[str, str], set[tuple[Path, Path]]] = {}

# Build cross-folder edge aggregates for the Main ERD
for src_file, targets in relations.items():
    src_grp = file_to_group.get(src_file, 'Core')
    for dst_file in targets:
        dst_grp = file_to_group.get(dst_file, 'Core')
        if src_grp != dst_grp:
            folder_edges.setdefault((src_grp, dst_grp), set()).add((src_file, dst_file))

for sub_dir in sorted(folder_map.keys(), key=lambda p: (len(p.parts), p.as_posix())):
    items = folder_map[sub_dir]
    if sub_dir == Path('.'):
        target_dir = out_root / 'Core'
        out_name = 'Core_bundle.py'
        erd_name = 'Core_erd.py'
        group_label = 'Core'
        src_label = 'Root & src/collectiveconciousness/*'
    else:
        target_dir = out_root / sub_dir
        out_name = f'{sub_dir.name}_bundle.py'
        erd_name = f'{sub_dir.name}_erd.py'
        group_label = sub_dir.as_posix()
        src_label = f'src/collectiveconciousness/{sub_dir.as_posix()}/*'

    target_dir.mkdir(parents=True, exist_ok=True)

    # --- Write *_bundle.py ---
    out_file = target_dir / out_name
    bundle_index.append(f'{out_file.as_posix():<58} -> {src_label} ({len(items)} files)')
    with open(out_file, 'w', encoding='utf-8') as out:
        out.write('# AUTO-GENERATED READ-ONLY BUNDLE — DO NOT EDIT\n')
        for rel, content in items:
            out.write(f'# === {rel.as_posix()} ===\n')
            out.write(comment_out(content) + '\n#\n')
    os.chmod(out_file, stat.S_IREAD)

    # --- Write *_erd.py (Detailed Folder-Level Script ERD) ---
    erd_file = target_dir / erd_name
    erd_index.append(f'{erd_file.as_posix():<58} -> {group_label} script relations')
    with open(erd_file, 'w', encoding='utf-8') as out:
        out.write(f'# AUTO-GENERATED ENTITY-RELATION MAP [{group_label}] — DO NOT EDIT\n')
        out.write('# ============================================================================\n')
        out.write('# SCRIPT ENTITIES, EXPORTS & DEPENDENCY RELATIONS\n')
        out.write('# ============================================================================\n')

        py_items = [rel for rel, _ in items if rel in entities]
        if not py_items:
            out.write('# (No Python modules in this folder)\n')

        for rel in py_items:
            ent = entities[rel]
            outgoing = relations.get(rel, {})
            incoming = {
                caller: syms
                for caller, targets in relations.items()
                for tgt, syms in targets.items()
                if tgt == rel
            }

            out.write(f'#\n# [ENTITY] {rel.as_posix()} ({ent["module"]})\n')
            if ent['classes']:
                out.write(f'#   Classes   : {", ".join(ent["classes"])}\n')
            if ent['functions']:
                out.write(f'#   Functions : {", ".join(ent["functions"])}\n')
            if not ent['classes'] and not ent['functions']:
                out.write('#   Exports   : (Constants / Script-level execution)\n')

            if outgoing:
                out.write('#   Depends On (Outgoing):\n')
                for tgt in sorted(outgoing.keys(), key=lambda p: p.as_posix()):
                    syms = ', '.join(sorted(outgoing[tgt]))
                    out.write(f'#     ──▶ {tgt.as_posix()}  [{syms}]\n')
            else:
                out.write('#   Depends On (Outgoing): None\n')

            if incoming:
                out.write('#   Used By (Incoming):\n')
                for caller in sorted(incoming.keys(), key=lambda p: p.as_posix()):
                    syms = ', '.join(sorted(incoming[caller]))
                    out.write(f'#     ◀── {caller.as_posix()}  [{syms}]\n')
            else:
                out.write('#   Used By (Incoming): None (Entrypoint or standalone)\n')

    os.chmod(erd_file, stat.S_IREAD)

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

# 3. Generate High-Level Main ERD: Codebase/codebase_erd.py
main_erd_file = out_root / 'codebase_erd.py'
with open(main_erd_file, 'w', encoding='utf-8') as out:
    out.write('# AUTO-GENERATED HIGH-LEVEL ARCHITECTURE ERD — DO NOT EDIT\n')
    out.write('# ============================================================================\n')
    out.write('# 1. DETAILED FOLDER ERD INDEX (Attach *_erd.py for function/class-level links)\n')
    out.write('# ============================================================================\n')
    for line in erd_index:
        out.write(f'#   {line}\n')
    out.write('#\n# ============================================================================\n')
    out.write('# 2. DOMAIN-TO-DOMAIN DEPENDENCY FLOW (High-Level Relations)\n')
    out.write('# ============================================================================\n')
    if not folder_edges:
        out.write('#   (No cross-folder dependencies detected)\n')
    else:
        by_src: dict[str, list[tuple[str, int]]] = {}
        for (src_g, dst_g), pairs in sorted(folder_edges.items()):
            by_src.setdefault(src_g, []).append((dst_g, len(pairs)))

        for src_g, targets in by_src.items():
            out.write(f'#   [{src_g}]\n')
            for idx, (dst_g, count) in enumerate(targets):
                branch = '└──▶' if idx == len(targets) - 1 else '├──▶'
                link_word = 'link' if count == 1 else 'links'
                out.write(f'#       {branch} [{dst_g}] ({count} script {link_word})\n')
            out.write('#\n')
os.chmod(main_erd_file, stat.S_IREAD)

print(
    f'Generated Codebase/codebase_map.py, Codebase/codebase_erd.py, '
    f'and {len(folder_map)} bundle/ERD pair(s).'
)