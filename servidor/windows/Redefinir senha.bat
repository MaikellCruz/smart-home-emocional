@echo off
rem Recuperacao "de ultima instancia": troca a senha da conta pelo proprio computador
rem do servidor (nao precisa de e-mail, codigo nem Google). Encerra as sessoes do app.
chcp 65001 >nul
cd /d "%~dp0.."
title Smart Home Emocional - Redefinir senha
if not exist ".venv\Scripts\python.exe" (
  echo Nao encontrei o Python do servidor em "%cd%\.venv".
  pause
  exit /b 1
)
echo === Redefinir a senha da conta ===
echo A senha nao aparece enquanto voce digita. Depois, entre de novo no app.
echo.
".venv\Scripts\python.exe" -m scripts.redefinir_senha
echo.
pause
