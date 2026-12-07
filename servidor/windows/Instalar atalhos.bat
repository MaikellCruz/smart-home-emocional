@echo off
rem Dois cliques, uma vez so: cria os atalhos "Ligar Smart Home" e "Desligar Smart Home".
rem Esta janela fica aberta ate o fim, para mostrar qualquer erro.
cd /d "%~dp0.."
echo Pasta do servidor: %cd%
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo ERRO: nao encontrei o Python do servidor em "%cd%\.venv".
  echo A pasta "windows" precisa estar DENTRO da pasta "servidor".
  echo.
  pause
  exit /b 1
)
echo Criando os atalhos... (responda as perguntas que aparecerem)
".venv\Scripts\python.exe" "windows\smart_home.pyw" instalar
echo.
echo Terminado. Se algo deu errado, a mensagem esta acima.
pause
