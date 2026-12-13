@echo off
rem True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
rem Double-click to install True 3D for yourself (no administrator rights). It asks before every download.
title True 3D setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\install.ps1" -Source "%~dp0." %*
