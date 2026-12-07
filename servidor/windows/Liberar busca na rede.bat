@echo off
chcp 65001 >nul
title Smart Home Emocional - liberar busca na rede
rem Libera a busca automatica (mDNS, UDP 5353) so em rede PRIVADA.
rem Sem isso o celular nao acha o servidor sozinho (precisa de QR ou endereco).

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Pedindo permissao de administrador...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

netsh advfirewall firewall delete rule name="Smart Home Emocional - busca na rede (mDNS)" >nul 2>&1
netsh advfirewall firewall add rule name="Smart Home Emocional - busca na rede (mDNS)" dir=in action=allow protocol=UDP localport=5353 profile=private
if %errorlevel% neq 0 (
  echo.
  echo Nao foi possivel criar a regra.
) else (
  echo.
  echo Pronto: o celular ja pode achar o servidor sozinho nesta rede privada.
  echo Desligue e ligue o servidor pelo atalho para aplicar a outra correcao.
)
echo.
pause
