@echo off
cd /d "%~dp0"
more +5 "%~f0" | uv run python -
goto :eof

from pathlib import Path
import os, shutil

IGNORE = {'.git', '.venv', 'venv', '__pycache__', '.uv', 'build', 'dist', '.ruff_cache', '.pytest_cache', 'Codebase'}
EXTS = {'.py', '.glsl', '.vert', '.frag', '.json', '.toml'}
MAX_LINES = 8000

out_dir = Path('Codebase')
if out_dir.exists():
    shutil.rmtree(out_dir)
out_dir.mkdir()

files = []
for root, dirs, fnames in os.walk('.'):
    dirs[:] = sorted(d for d in dirs if d not in IGNORE and not d.startswith('.'))
    for f in sorted(fnames):
        p = Path(root, f)
        if p.suffix.lower() in EXTS and f != 'codebase_map.md':
            files.append(p.relative_to('.'))

part = 1
cur_lines = 0
out = None

def start_part(idx):
    f_out = open(out_dir / f'codebase_{idx:02d}.md', 'w', encoding='utf-8')
    lines = 0
    if idx == 1:
        tree = '# File Tree\n```text\n' + '\n'.join(f.as_posix() for f in files) + '\n```\n\n'
        f_out.write(tree)
        lines = tree.count('\n')
    return f_out, lines

out, cur_lines = start_part(part)

for f in files:
    content = f.read_text(encoding='utf-8', errors='ignore')
    block = f'## `{f.as_posix()}`\n```{f.suffix.lstrip(".")}\n{content}\n```\n\n'
    block_lines = block.count('\n')

    if cur_lines > 0 and cur_lines + block_lines > MAX_LINES:
        out.close()
        part += 1
        out, cur_lines = start_part(part)

    out.write(block)
    cur_lines += block_lines

if out:
    out.close()

print(f'Packed {len(files)} files into {part} markdown file(s) inside Codebase/')
