@echo off
title Small Business Copilot
python -m pip install -r requirements.txt
python -m streamlit run app.py
pause


$env:DB_PASSWORD="root123"