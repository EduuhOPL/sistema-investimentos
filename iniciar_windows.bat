@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Criando o ambiente Python na primeira execucao...
  python -m venv .venv
  if errorlevel 1 (
    echo Python nao encontrado. Instale em python.org e marque "Add Python to PATH".
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat
echo Conferindo dependencias...
python -m pip install -q -r requirements-dev.txt
python -m streamlit run app.py
pause
