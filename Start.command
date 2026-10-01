#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then
 echo 'Installeer Python 3 vanaf python.org en start opnieuw.'
 read -r -p 'Druk Enter om te sluiten.'
 exit 1
fi
if [ ! -d .venv ]; then python3 -m venv .venv || exit 1; fi
if ! .venv/bin/python -c 'import serial' 2>/dev/null; then
 .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
.venv/bin/python simulator.py
