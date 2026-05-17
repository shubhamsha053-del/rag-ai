@echo off
title RAG Video Security - Ngrok Public Access
color 0A

echo ================================================
echo   RAG Video Feed Security
echo   PUBLIC ACCESS via Ngrok
echo   Shubham Kumar (2313117) - Usha Martin University
echo ================================================
echo.

:: ── STEP 0: Check ngrok exists ───────────────────────────────
if not exist "%~dp0ngrok.exe" (
    echo [ERROR] ngrok.exe not found in project folder!
    echo.
    echo  Follow these steps:
    echo  1. Go to https://ngrok.com and sign up free
    echo  2. Download ngrok for Windows
    echo  3. Extract ngrok.exe to:
    echo     C:\Users\shubh\OneDrive\Desktop\rag-ai\
    echo  4. Run this bat file again
    echo.
    pause
    exit /b 1
)

:: ── STEP 1: Set Ollama to listen on all interfaces ───────────
echo [1/4] Configuring Ollama...
set OLLAMA_HOST=0.0.0.0
set OLLAMA_ORIGINS=*

:: ── STEP 2: Start Ollama ─────────────────────────────────────
echo [2/4] Starting Ollama server...
start "Ollama Server" cmd /k "set OLLAMA_HOST=0.0.0.0 && set OLLAMA_ORIGINS=* && ollama serve"
timeout /t 10 /nobreak >nul
echo       Ollama started.

:: ── STEP 3: Start Streamlit ──────────────────────────────────
echo [3/4] Starting Streamlit app...
cd /d "%~dp0"
start "Streamlit App" cmd /k "streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true"
timeout /t 8 /nobreak >nul
echo       Streamlit started on port 8501.

:: ── STEP 4: Start Ngrok tunnel ───────────────────────────────
echo [4/4] Starting Ngrok tunnel...
echo.
echo ================================================
echo   YOUR PUBLIC URL will appear below.
echo   Share it with ANYONE anywhere in the world!
echo   (Look for "Forwarding https://xxx.ngrok-free.app")
echo ================================================
echo.

"%~dp0ngrok.exe" http 8501

pause
