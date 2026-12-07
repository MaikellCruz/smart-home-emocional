@echo off
rem Confere a seguranca do computador do servidor e roda os testes de seguranca.
rem Nao muda nada e nao mostra senhas. Resultado em metricas\seguranca_<data>.md
chcp 65001 >nul
cd /d "%~dp0.."
title Smart Home Emocional - Verificar seguranca
if not exist ".venv\Scripts\python.exe" (
  echo Nao encontrei o Python do servidor em "%cd%\.venv".
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m scripts.verificar_seguranca
echo.
pause
