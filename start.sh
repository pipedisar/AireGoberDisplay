#!/bin/bash

# Script de inicio rápido para entorno local (Linux/Mac)

# Definir nombre del entorno virtual
VENV_NAME="venv"

# Comprobar si existe el entorno virtual
if [ ! -d "$VENV_NAME" ]; then
    echo "📦 Creando entorno virtual..."
    python3 -m venv $VENV_NAME
    
    echo "⬇️ Instalando dependencias..."
    source $VENV_NAME/bin/activate
    pip install -r requirements.txt
else
    echo "✅ Entorno virtual detectado."
    source $VENV_NAME/bin/activate
fi

echo "🚀 Iniciando Aplicación..."
echo "Presiona Ctrl+C para detener."
streamlit run app.py
