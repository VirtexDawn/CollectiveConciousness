@echo off
cd /d "%~dp0"
more +5 "%~f0" | uv run python -
goto :eof

from pathlib import Path
import os, shutil

IGNORE_DIRS = {
    '.git', '.venv', 'venv', '__pycache__', '.uv',
    'build', 'dist', '.ruff_cache', '.pytest_cache',
    'Codebase', 'Libraries', 'Assets', 'Seeder'
}
IGNORE_FILES = {'codebase_map.md', 'SpriteMapper.py'}
EXTS = {'.py', '.glsl', '.vert', '.frag', '.toml'}
MAX_LINES = 6500

out_dir = Path('Codebase')
if out_dir.exists():
    shutil.rmtree(out_dir)
out_dir.mkdir()

files = []
for root, dirs, fnames in os.walk('.'):
    dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS and not d.startswith('.'))
    for f in sorted(fnames):
        if f in IGNORE_FILES or f == '__init__.py' and Path(root) != Path('src/collectiveconciousness'):
            continue
        p = Path(root, f)
        if p.suffix.lower() in EXTS:
            content = p.read_text(encoding='utf-8', errors='ignore').strip()
            if content:
                files.append((p.relative_to('.'), content))

chunks = []
cur_chunk = []
cur_lines = 0

for rel_path, content in files:
    block = f'## `{rel_path.as_posix()}`\n```{rel_path.suffix.lstrip(".")}\n{content}\n```\n\n'
    block_lines = block.count('\n')

    if cur_chunk and cur_lines + block_lines > MAX_LINES:
        chunks.append(cur_chunk)
        cur_chunk = []
        cur_lines = 0

    cur_chunk.append((rel_path.as_posix(), block))
    cur_lines += block_lines

if cur_chunk:
    chunks.append(cur_chunk)

for idx, chunk in enumerate(chunks, start=1):
    with open(out_dir / f'codebase_{idx:02d}.md', 'w', encoding='utf-8') as out:
        if idx == 1:
            out.write('# Full Repository File Tree\n```text\n' + '\n'.join(p.as_posix() for p, _ in files) + '\n```\n\n')
        out.write(f'# Part {idx}/{len(chunks)} Contents\n```text\n' + '\n'.join(name for name, _ in chunk) + '\n```\n\n')
        for _, block in chunk:
            out.write(block)

print(f'Packed {len(files)} active files into {len(chunks)} markdown file(s) inside Codebase/')
