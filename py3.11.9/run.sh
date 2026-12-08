#!/bin/sh
# roda o bot no macOS/Linux (precisa do python 3.11, os .pyc do devkit so carregam nele)
cd "$(dirname "$0")"
if [ -x ../.venv/bin/python ]; then
    exec ../.venv/bin/python Program.py
fi
exec python3.11 Program.py
