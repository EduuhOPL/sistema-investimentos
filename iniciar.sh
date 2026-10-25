#!/usr/bin/env bash
# Uso: ./iniciar.sh          (seus dados)
#      ./iniciar.sh demo     (modo demonstração, dados fictícios)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Criando o ambiente Python na primeira execução..."
  python3 -m venv .venv
fi
source .venv/bin/activate
echo "Conferindo dependências..."
python -m pip install -q -r requirements-dev.txt
if [ "$1" = "demo" ]; then export INVESTE_MODO_DEMO=1; fi
python -m streamlit run app.py
