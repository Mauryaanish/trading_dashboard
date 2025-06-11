@echo off

:: Find and kill any existing Python process running application.py
for /f "tokens=2" %%i in ('tasklist /fi "imagename eq python.exe" /fi "windowtitle eq application.py" /nh') do taskkill /f /pid %%i

:: Activate virtual environment and run the Flask app
cmd /k ".\venv\Scripts\Activate & python application.py"
