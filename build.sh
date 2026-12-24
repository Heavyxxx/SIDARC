#!/usr/bin/env bash
# Construcción en Render: instala, prepara los archivos y genera los datos ficticios.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py sembrar_datos --reiniciar
python manage.py verificar_datos
