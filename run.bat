@echo off
chcp 65001 >nul 2>&1
title GemLogin Cookie Extractor
color 0b
echo ====================================================
echo      KHOI DONG GEMLOGIN COOKIE EXTRACTOR (GUI)
echo ====================================================
echo.
echo [*] Dang kiem tra moi truong Python...

:: Di chuyen den thu muc chua file bat
cd /d "%~dp0"

:: Tim Python
set "PY="

:: Thu tim python trong PATH
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    for /f "delims=" %%i in ('python -c "import sys, os; p = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'); print(p if os.path.exists(p) else 'pythonw')"') do set "PW=%%i"
    goto :FOUND
)

:: Thu cac duong dan mac dinh
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%d\python.exe" (
        set "PY=%%d\python.exe"
        set "PW=%%d\pythonw.exe"
        goto :FOUND
    )
)

:: Khong tim thay -> tai va cai Python
color 0e
echo [!] Khong tim thay Python! Dang tai va cai dat tu dong...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; (New-Object System.Net.WebClient).DownloadFile('https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe', '%~dp0python_installer.exe')"
if errorlevel 1 (
    color 0c
    echo [x] LOI: Khong the tai Python! Kiem tra ket noi mang.
    pause
    exit /b
)
echo [*] Dang cai dat Python (Silent Install)...
start /wait "" "%~dp0python_installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
del "%~dp0python_installer.exe" >nul 2>&1

:: Tim lai sau khi cai
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%d\python.exe" (
        set "PY=%%d\python.exe"
        set "PW=%%d\pythonw.exe"
        goto :FOUND
    )
)
color 0c
echo [x] LOI: Cai dat Python that bai!
echo [*] Vui long tai thu cong tu: https://python.org
pause
exit /b

:FOUND
echo [OK] Python: "%PY%"
echo.

:: Cai thu vien can thiet neu thieu
echo [*] Kiem tra thu vien websocket-client, psutil, gspread, google-auth...
"%PY%" -c "import websocket, psutil, gspread, google.oauth2" >nul 2>&1
if errorlevel 1 (
    echo [*] Dang cai dat thu vien...
    "%PY%" -m pip install --user websocket-client psutil gspread google-auth
    if errorlevel 1 (
        color 0c
        echo [x] LOI: Khong the cai thu vien!
        echo [*] Thu chay: pip install websocket-client psutil gspread google-auth
        pause
        exit /b
    )
    echo [OK] Da cai xong thu vien.
) else (
    echo [OK] Cac thu vien da san sang.
)
echo.

:: Kiem tra gui.py truoc khi chay
echo [*] Kiem tra gui.py...
"%PY%" -c "import sys,os; sys.path.insert(0,os.path.dirname(r'%~dp0.')); import gui" >nul 2>&1
if errorlevel 1 (
    color 0c
    echo [x] LOI khi nap gui.py! Chi tiet:
    echo ============================================
    "%PY%" -c "import sys,os; sys.path.insert(0,os.path.dirname(r'%~dp0.')); import gui"
    echo ============================================
    pause
    exit /b
)

:: Kiem tra phan mem Gemlogin
echo [*] Kiem tra phan mem Gemlogin...
tasklist /FI "IMAGENAME eq Gemlogin.exe" 2>nul | findstr /i "Gemlogin.exe" >nul
if not errorlevel 1 goto :GEMLOGIN_RUNNING

echo [!] Gemlogin chua chay. Dang tu dong khoi dong Gemlogin...
if exist "C:\Program Files\Gemlogin\Gemlogin.exe" (
    start "" "C:\Program Files\Gemlogin\Gemlogin.exe"
    goto :GEMLOGIN_STARTED
)
if exist "%LOCALAPPDATA%\Programs\Gemlogin\Gemlogin.exe" (
    start "" "%LOCALAPPDATA%\Programs\Gemlogin\Gemlogin.exe"
    goto :GEMLOGIN_STARTED
)
if exist "%PUBLIC%\Desktop\Gemlogin.lnk" (
    start "" "%PUBLIC%\Desktop\Gemlogin.lnk"
    goto :GEMLOGIN_STARTED
)

:GEMLOGIN_STARTED
echo [*] Cho Gemlogin khoi dong ban dau 3 giay...
ping 127.0.0.1 -n 4 >nul
goto :START_GUI

:GEMLOGIN_RUNNING
echo [OK] Gemlogin da dang chay san.

:START_GUI
echo.

:: Chay GUI
echo [*] Dang mo giao dien...
start "" "%PW%" gui.py
echo [OK] Da khoi chay thanh cong!
ping 127.0.0.1 -n 2 >nul
exit
