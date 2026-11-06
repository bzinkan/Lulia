@echo off
rem Double-click to generate worksheet illustrations (reads token from C:\GitHub\lulia\.env)
cd /d "%~dp0"
echo Installing replicate package (first run only)...
pip install replicate --quiet
echo.
python generate_images.py %*
echo.
pause
