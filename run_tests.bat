
@echo off

echo ==================================
echo PERSONAL FINANCE TRACKER - TESTS
echo ==================================

call .venv\Scripts\activate.bat

python -m pytest tests -v --cov=src --cov-report=term-missing

pause
