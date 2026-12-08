@echo off
python "%~dp0rtb_design_deps.py" %*
exit /b %errorlevel%
