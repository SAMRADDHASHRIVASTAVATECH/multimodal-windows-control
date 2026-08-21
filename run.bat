@echo off
setlocal EnableExtensions
title Webcam Detect
color 0B

rem Always run from this folder, even when double-clicked from Explorer.
cd /d "%~dp0"

echo.
echo  ============================================================
echo   Webcam Detect
echo   Double-click this file. It finds your NVIDIA GPU, installs
echo   the GPU runtime if needed, downloads models on first run,
echo   and runs detection on the GPU ^(not the CPU^).
echo  ============================================================
echo.

rem --- find a Python interpreter ---
set "PY="
where py >nul 2>&1 && (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>&1 && (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
        if not errorlevel 1 set "PY=python"
    )
)
if not defined PY (
    where python3 >nul 2>&1 && (
        python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
        if not errorlevel 1 set "PY=python3"
    )
)
if not defined PY (
    echo [ERROR] Python 3.9 or newer was not found.
    echo Install Python from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

set "VENV=%~dp0.venv"
set "VENVPY=%VENV%\Scripts\python.exe"
set "PYTHONPATH=%~dp0"

if not exist "%VENVPY%" (
    echo [setup] Creating local environment .venv ...
    %PY% -m venv "%VENV%"
    if errorlevel 1 (
        echo [ERROR] Could not create .venv
        pause
        exit /b 1
    )
)

rem --- base packages ---
"%VENVPY%" -c "import cv2, numpy" >nul 2>&1
if errorlevel 1 (
    echo [setup] Installing numpy + OpenCV ...
    "%VENVPY%" -m pip install --upgrade pip
    "%VENVPY%" -m pip install "numpy>=1.24" "opencv-python>=4.8"
    if errorlevel 1 goto :fail_pip
)
"%VENVPY%" -c "from PySide6.QtWidgets import QApplication" >nul 2>&1
if errorlevel 1 (
    echo [setup] Installing Control Center ^(PySide6^) ...
    "%VENVPY%" -m pip install "PySide6>=6.6"
    if errorlevel 1 goto :fail_pip
)

rem --- GPU: DirectML on Windows unless a real CUDA toolkit is present ---
where nvidia-smi >nul 2>&1
if not errorlevel 1 (
    echo [gpu] NVIDIA driver found. GPU list:
    nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
)

set "WHEEL=directml"
set "WHEELFILE=%TEMP%\webcam_detect_wheel.txt"
"%VENVPY%" -c "from webcam_detect.inference.gpu import needed_ort_wheel; print(needed_ort_wheel())" > "%WHEELFILE%" 2>nul
if exist "%WHEELFILE%" set /p WHEEL=<"%WHEELFILE%"
echo [gpu] Selected runtime: %WHEEL%

if /I "%WHEEL%"=="directml" (
    "%VENVPY%" -c "import onnxruntime as o; raise SystemExit(0 if 'DmlExecutionProvider' in o.get_available_providers() else 1)" >nul 2>&1
    if errorlevel 1 (
        echo [gpu] Installing onnxruntime-directml ^(uses your RTX through Windows, no CUDA 13 needed^) ...
        "%VENVPY%" -m pip uninstall -y onnxruntime onnxruntime-gpu onnxruntime-directml >nul 2>&1
        "%VENVPY%" -m pip install "onnxruntime-directml"
        if errorlevel 1 goto :fail_pip
    )
    echo [gpu] DirectML is ready. Detection will run on the NVIDIA GPU.
) else if /I "%WHEEL%"=="cuda" (
    "%VENVPY%" -c "import onnxruntime as o; raise SystemExit(0 if 'CUDAExecutionProvider' in o.get_available_providers() else 1)" >nul 2>&1
    if errorlevel 1 (
        echo [gpu] Installing onnxruntime-gpu ...
        "%VENVPY%" -m pip uninstall -y onnxruntime onnxruntime-gpu onnxruntime-directml >nul 2>&1
        "%VENVPY%" -m pip install "onnxruntime-gpu>=1.16"
        if errorlevel 1 goto :fail_pip
    )
    echo [gpu] CUDA is ready. Detection will run on the NVIDIA GPU.
) else (
    "%VENVPY%" -c "import onnxruntime" >nul 2>&1
    if errorlevel 1 (
        echo [setup] No NVIDIA GPU. Installing CPU runtime ...
        "%VENVPY%" -m pip install "onnxruntime>=1.16"
        if errorlevel 1 goto :fail_pip
    )
)

set "WEBCAM_DETECT_CACHE=%~dp0weights"

echo.
echo  Starting detector on the GPU.
echo  First launch downloads official models into:
echo    %WEBCAM_DETECT_CACHE%
echo  Later launches reuse those files. Press Q in the preview to quit.
echo.

"%VENVPY%" -m webcam_detect --preset balanced --camera 0 --device auto
set "ERR=%ERRORLEVEL%"

if not "%ERR%"=="0" (
    echo.
    echo [ERROR] The detector exited with code %ERR%.
    echo If the webcam was not found, plug it in and click run.bat again.
    echo.
    pause
    exit /b %ERR%
)
exit /b 0

:fail_pip
echo.
echo [ERROR] Package install failed. Check your internet connection and retry.
echo.
pause
exit /b 1
