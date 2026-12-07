# Auditoria de segurança — Smart Home Emocional

Escopo: servidor (FastAPI + PostgreSQL), aplicativo Android e o computador que roda o servidor.
Feita por revisão do código e por testes automáticos (`tests/test_seguranca.py`, T08 e etapa 9)
mais a verificação do computador (`python -m scripts.verificar_seguranca`).

## 1. Dados (privacidade, LGPD)
| Controle | Como | Verificação |
|---|---|---|
| Consentimento antes de coletar | 403 sem consentimento | T08 (pytest) |
| Exclusão e retenção | `DELETE /v1/dados`; amostras antigas apagadas | T08 (pytest) |
| Senhas e códigos de recuperação | só hash scrypt com sal (n=2^14, r=8, p=1) | test_senha_e_sessao_guardadas_so_como_hash |
| Tokens de sessão | só SHA-256 no banco; 30 dias; caem ao trocar a senha | idem; testes da etapa 9 |
| Exportação | sem hashes nem tokens | idem |
| Backup do celular | `allowBackup=false` e regras de extração excluindo tudo | manifesto |
| Prints dos códigos de recuperação | `FLAG_SECURE` nessas telas | revisão |
| Segredos no Git | `.env` no `.gitignore` | test_segredos_fora_do_git; verificação do computador |

## 2. Sistema (acesso não autorizado)
| Controle | Como | Verificação |
|---|---|---|
| Toda rota exige login, salvo as públicas de propósito | lista fechada de rotas públicas | test_toda_rota_e_protegida_ou_publica_de_proposito; test_rota_protegida_recusa_sem_token (cada rota) |
| Força bruta na senha | 5 erros → 15 min; mesma mensagem para e-mail inexistente; tempo constante | testes da etapa 9 |
| Força bruta no código de 6 dígitos | uso único, 5 min, 5 erros → 1 min parado | test_etapa10 |
| Comparação do código da instalação | `secrets.compare_digest` | revisão |
| Páginas do computador (QR, código, situação, /docs) | recusadas para quem vem da rede (403) | test_paginas_so_do_computador |
| Injeção de SQL | só ORM com parâmetros; nenhum SQL montado com texto | test_nenhum_sql_montado_com_texto |
| XSS nas páginas do servidor | textos escapados (`html.escape` e `esc()` no JS) | revisão |
| Clickjacking e vazamento de endereço | `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `nosniff`, `no-store` | test_cabecalhos_de_seguranca |
| Login do Home Assistant | `state` secreto de uso único (10 min); a chave fica só no servidor | test_etapa10 |
| Componentes do app abertos a outros apps | só a abertura, a volta do login (só fecha) e a política de privacidade; notificações com `FLAG_IMMUTABLE` | revisão do manifesto |

## 3. Computador do servidor (controle do computador pelo sistema)
| Risco | Situação | Verificação |
|---|---|---|
| Alguém mandar o servidor executar comandos | nenhuma rota nem código do servidor chama o sistema operacional (sem subprocess, os.system, eval, exec) | test_nenhum_codigo_do_servidor_executa_comandos_no_computador |
| Ler ou gravar arquivos do computador pela rede | nenhuma rota recebe caminho de arquivo; a exportação devolve JSON gerado do banco | revisão |
| Servidor com poder de administrador | roda como usuário comum (atalho) | verificação do computador |
| Banco acessível pela rede | deve escutar só em 127.0.0.1; firewall sem regra para a 5432 | verificação do computador |
| Porta do servidor aberta em rede pública | regras do firewall só no perfil Privado | verificação do computador |
| Os atalhos do Windows (PowerShell, taskkill) | só rodam por clique no próprio computador; não têm rota de rede | revisão |

## 4. Limitações conhecidas (para o TCC)
- **Sem HTTPS na rede local.** A senha no login e o token de sessão trafegam sem criptografia no
  Wi-Fi. Quem estiver na mesma rede e capturar o tráfego pode ler. Mitigação: rede privada com
  senha; trabalho futuro: HTTPS com certificado próprio fixado no app.
- **Token do Home Assistant guardado em texto no banco.** Quem tiver acesso ao banco controla a
  casa. Mitigação: banco só local, senha forte, usuário do HA sem administrador.
- **Token de sessão no celular em SharedPreferences privadas.** Protegido pelo isolamento do Android,
  mas legível num celular com root. Trabalho futuro: Android Keystore.
- **Registro do servidor (logs/servidor.log)** guarda os endereços acessados, incluindo o código
  de uso único do login do Home Assistant (já usado; sem valor depois).
- **mDNS anuncia o nome do computador** na rede local.
- **Página do computador carrega o gerador de QR de uma CDN** (jsDelivr); só abre no próprio computador.
