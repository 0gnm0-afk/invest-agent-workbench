@echo off
rem Telegram digest run: collector then librarian. Called by scheduled task InvestAgent-Telegram-Digest at 06:40, 12:15, 18:20.
chcp 65001 >nul
set PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe
set LOG=%~dp0..\data\librarian\_runs\scheduler.log
>>"%LOG%" echo [%date% %time%] start
"%PY%" -X utf8 -B "%~dp0..\02.telegram-raw\collector.py" >>"%LOG%" 2>&1
>>"%LOG%" echo [%date% %time%] collector exit %errorlevel%
"%PY%" -X utf8 -B "%~dp0librarian.py" >>"%LOG%" 2>&1
>>"%LOG%" echo [%date% %time%] librarian exit %errorlevel%
if errorlevel 1 goto :eof
"%PY%" -X utf8 -B "%~dp0..\02.telegram-raw\collector.py" --mark-read >>"%LOG%" 2>&1
>>"%LOG%" echo [%date% %time%] mark-read exit %errorlevel%
