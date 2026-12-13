@echo off
rem True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
rem True 3D: the app window. Python is looked for in this order: TRUE3D_PYTHON, python_path.txt (one line), .venv, then pythonw on PATH.
cd /d "%~dp0"
set "PYW=pythonw.exe"
if exist ".venv\Scripts\pythonw.exe" set "PYW=.venv\Scripts\pythonw.exe"
if exist python_path.txt set /p PYW=<python_path.txt
if defined TRUE3D_PYTHON set "PYW=%TRUE3D_PYTHON%"
start "" "%PYW%" tools\true3d_app.py
