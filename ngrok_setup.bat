@echo off
title Ngrok Setup - One Time Only
color 0B

echo ================================================
echo   NGROK SETUP - Run this ONCE only
echo ================================================
echo.

:: Check ngrok.exe exists
if not exist "%~dp0ngrok.exe" (
    echo [ERROR] ngrok.exe not found!
    echo.
    echo  1. Go to https://ngrok.com
    echo  2. Sign up for FREE account
    echo  3. Go to: https://dashboard.ngrok.com/get-started/setup
    echo  4. Download "Windows" version
    echo  5. Extract ngrok.exe to your project folder:
    echo     C:\Users\shubh\OneDrive\Desktop\rag-ai\
    echo  6. Run this file again
    echo.
    pause
    exit /b 1
)

echo [OK] ngrok.exe found!
echo.
echo Now enter your Ngrok Auth Token.
echo.
echo  Get it from: https://dashboard.ngrok.com/get-started/your-authtoken
echo  It looks like: 2abc123xyz_XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
echo.
set /p TOKEN="Paste your auth token here: "

if "%TOKEN%"=="" (
    echo [ERROR] No token entered. Run again.
    pause
    exit /b 1
)

"%~dp0ngrok.exe" config add-authtoken %TOKEN%

echo.
echo ================================================
echo   Setup complete!
echo   Now run ngrok_start.bat to launch your app
echo   with a public URL anyone can access.
echo ================================================
echo.
pause
