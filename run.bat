@echo off
cd /d "%~dp0"

echo Menjalankan src\main.py menggunakan uv...
echo ------------------------------------------

uv run python src\main.py

echo ------------------------------------------
echo Selesai.
pause
