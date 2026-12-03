@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 找到可用的 Python：优先 py 启动器，其次 python
set "PY=py"
where py >nul 2>nul || set "PY=python"
%PY% --version >nul 2>nul || (
  echo 没有找到 Python，请先安装 Python 3.9 及以上版本：https://www.python.org/downloads/
  pause
  exit /b 1
)

rem 第一次运行时自动装 pyserial
%PY% -c "import serial" >nul 2>nul || (
  echo 正在安装 pyserial ...
  %PY% -m pip install --quiet pyserial
)

%PY% monitor.py
if errorlevel 1 pause
