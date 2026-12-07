@echo off
rem Gera as metricas dos testes do TCC (T01, T03 a T08) dos ultimos 7 dias.
rem Se existir metricas\sessoes_t03.csv, inclui o T03. So le o banco: nao muda nada.
chcp 65001 >nul
cd /d "%~dp0.."
title Smart Home Emocional - Metricas
if not exist ".venv\Scripts\python.exe" (
  echo Nao encontrei o Python do servidor em "%cd%\.venv".
  pause
  exit /b 1
)
set SESSOES=
if exist "metricas\sessoes_t03.csv" set SESSOES=--sessoes metricas\sessoes_t03.csv
echo Gerando as metricas (pode levar alguns segundos; o T08 roda os testes de privacidade)...
".venv\Scripts\python.exe" -m scripts.metricas %SESSOES% --t08
echo.
explorer metricas
pause
