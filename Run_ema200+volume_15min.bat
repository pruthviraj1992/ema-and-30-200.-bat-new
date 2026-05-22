@echo off
echo Starting ema200+volume_15min Scanner...
REM Updated to use shared EMA utility (ema_utils)
echo Running with Python 3.13 for stability.
py -3.13 "d:\ema200-1min-main\ema200+volume_15min.py"
pause
