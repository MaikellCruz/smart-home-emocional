# Smart Home Emocional — servidor

Servidor local (Python, FastAPI e PostgreSQL) que recebe as amostras do aplicativo Android, avalia o nível de estresse por regras, aciona a casa pelo Home Assistant e devolve ao app o estado, as ações e a notificação.

Estado atual: **etapas 1 a 10 concluídas** (versão final do protótipo do TCC). Visão geral do projeto no [README da raiz](../README.md).

## Organização do código

| Pasta | Conteúdo |
|---|---|
| `app/api` | Rotas da API, esquemas de entrada e saída, autenticação e erros |
| `app/inferencia` | Linha de base, escore z e máquina de estados (interface `Inferidor`) |
| `app/acoes` | Política de ações: o que fazer em cada estado, horário de silêncio |
| `app/atuadores` | Cliente do Home Assistant e execução das ações em paralelo |
| `app/servicos` | Orquestração: avaliação das janelas, episódios, restauração e notificação |
| `app/persistencia` | Modelos do banco (SQLAlchemy) e acesso aos dados |
| `app/rede` | Anúncio por mDNS, pareamento, login no Home Assistant e troca de rede |
| `app/seguranca` | Hash de senhas, sessões e recuperação de acesso |
| `app/clima` | Temperatura externa (Open-Meteo) |
| `app/metricas` | Cálculos das métricas dos testes |
| `tests` | Testes automáticos (pytest), com Home Assistant simulado |
| `scripts` | Teste dos aparelhos reais, métricas, verificação de segurança e troca de senha |
| `windows` | Atalhos `.bat` para usar o servidor sem PowerShell |

## Primeira configuração (Windows)

### 1. Banco de dados

No PostgreSQL, crie um usuário e dois bancos: o principal e o dos testes. O nome do banco dos testes precisa conter `teste`, porque ele é apagado a cada teste.

```sql
CREATE USER smarthome WITH PASSWORD 'escolha_uma_senha';
CREATE DATABASE smarthome OWNER smarthome;
CREATE DATABASE smarthome_teste OWNER smarthome;
```

As tabelas são criadas automaticamente na primeira vez que o servidor liga.

### 2. Ambiente do Python

No PowerShell, dentro da pasta `servidor`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
```

No `.env`, preencha a senha do banco nas duas `DATABASE_URL` e gere o código da instalação (`API_TOKEN`):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

> O `.env` guarda senhas e **nunca vai para o Git** (está no `.gitignore`).

### 3. Atalhos

Abra a pasta `windows` e dê dois cliques em:

1. **Instalar atalhos.bat** (uma vez): cria **Ligar Smart Home** e **Desligar Smart Home** na área de trabalho e no menu Iniciar, e pergunta se o servidor deve ligar junto com o Windows.
2. **Liberar busca na rede.bat** (uma vez, pede administrador): libera o mDNS só em rede privada, para o app achar o servidor sozinho.

Na primeira execução, se o Windows perguntar se o Python pode usar a rede, marque **Redes privadas** e permita.

## Uso no dia a dia

- **Ligar Smart Home**: liga o servidor em segundo plano, sem janela de terminal, e abre a página de pareamento (`http://localhost:8000/pareamento`), com o código de 6 dígitos e o QR para conectar o app.
- **Desligar Smart Home**: desliga o servidor.
- O registro de funcionamento e de erros fica em `servidor\logs\servidor.log`.

Para desenvolvimento, o servidor também pode ser iniciado direto (com o ambiente ativado):

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

A documentação interativa da API fica em `http://localhost:8000/docs`. Ela só abre no próprio computador.

## Conectar o app e o Home Assistant

- **O app acha o servidor sozinho.** O servidor se anuncia no Wi-Fi por mDNS (`_smarthomeemocional._tcp`), com uma identidade fixa. No app, escolha o computador e digite o código de 6 dígitos da página de pareamento. O código vale 5 minutos e uma vez; 5 erros param o pareamento por 1 minuto. O QR e a digitação do endereço continuam como alternativas.
- **Primeira conta.** Antes de existir uma conta, vale o `API_TOKEN` do `.env`, que o app recebe pelo pareamento e usa para configurar e criar a conta. Depois disso, só valem os tokens de sessão obtidos com e-mail e senha, e o `API_TOKEN` deixa de liberar qualquer dado.
- **Entrar com o Home Assistant.** O servidor procura o Home Assistant na rede e o app abre a página de login do próprio Home Assistant no navegador do celular. O servidor recebe um acesso temporário e cria uma chave de longa duração (nome "Smart Home Emocional dd/mm/aaaa hh:mm", visível no perfil do Home Assistant, em Segurança). O app nunca vê a senha nem a chave. Colar o token à mão continua disponível em "Avançado".
- **Aparelhos pelo app.** O assistente do app lista a luminária e o ar-condicionado do Home Assistant e testa cada um. As variáveis `HA_ENTIDADE_*` do `.env` só são usadas enquanto os aparelhos não forem escolhidos pelo app.
- **Troca de rede.** Se o endereço salvo não responder, o app procura de novo o servidor com a mesma identidade, e o servidor procura o mesmo Home Assistant na rede a cada minuto e grava o endereço novo. Luminária, ar e Alexa guardam o nome e a senha do Wi-Fi: a rede nova precisa repetir os da rede de casa (e ser de 2,4 GHz para a luminária).

## Como as regras funcionam

- As amostras são agrupadas em janelas de **10 minutos**, alinhadas ao relógio. Cada janela é avaliada uma vez.
- Escore: `z = (FC média − μ) / máx(σ, 3)`, em que μ e σ são a linha de base do usuário.
- A janela é descartada, sem mexer no estado nem nos contadores, quando não há linha de base (`SEM_LINHA_DE_BASE`), quando tem poucas amostras (`POUCAS_AMOSTRAS`) ou quando tem **mais de 80 passos** (`MOVIMENTO`, esforço físico).
- Estados `NORMAL`, `LEVE` e `ELEVADO`, com histerese:
  - entra em LEVE com z ≥ 1,5 e em ELEVADO com z ≥ 3,0;
  - sai de LEVE com z < 1,0 e de ELEVADO com z < 2,5;
  - são precisas 2 janelas seguidas para subir e 3 para descer;
  - muda um nível por vez, com no mínimo 20 minutos entre mudanças.
- **Calibração**: `POST /v1/calibracao` com um período de repouso; exige 12 janelas válidas. A linha de base é recalculada a cada 24 h com as janelas NORMAL e sem passos dos últimos 7 dias.
- Os parâmetros ficam na tabela `regras_config` e podem ser lidos e alterados em `GET`/`PUT /v1/regras`.
- `tests/test_regras.py` confere que a máquina de estados dá o mesmo resultado da simulação do TCC (`tests/referencia/simulacao_regras.py`).

## Atuação na casa

- **Subida para LEVE**: luz quente (2700 K) com 40% de brilho.
- **Subida para ELEVADO**: ar-condicionado em modo frio a 24 °C, se a temperatura externa for de pelo menos 28 °C (limites ajustáveis nas preferências).
- Antes da primeira ação em cada aparelho, o estado dele é guardado. Na volta a NORMAL, o ambiente é restaurado, exceto o aparelho que o usuário tiver alterado à mão.
- Os aparelhos são acionados em paralelo, com limite de 25 s por aparelho. A falha de um não interrompe os outros nem gera erro HTTP: o resultado vai em `acoes`.
- No **horário de silêncio** (padrão 23:00 às 07:00, desligado até o usuário ativar), a luz e o aviso por voz não são acionados; o ar-condicionado continua podendo ligar e a notificação no celular é mantida.
- Amostras que chegam atrasadas ficam no histórico, mas só fazem a casa agir se a janela terminou há no máximo `ATRASO_MAX_ACAO_MIN` minutos (padrão 30).

## Notificação e autorrelato

- A resposta de `POST /v1/amostras` traz a `notificacao` pronta: o app só exibe. Há aviso ao subir de nível e, no mesmo estado, no máximo a cada 30 minutos.
- Botões da notificação: `TOCAR_AUDIO` e `ESTOU_BEM`.
- **"Estou bem"**: estado NORMAL, ambiente restaurado e ações e avisos suspensos por 30 minutos.
- **"Estou estressado"**: no mínimo LEVE (aciona as ações de LEVE se o estado era NORMAL).
- Depois de um autorrelato, o tempo mínimo entre mudanças conta a partir do relato.
- Ao fim de um episódio, o app pode perguntar "A casa ajudou?" (`POST /v1/episodios/{id}/feedback`).

## Modo offline

O app baixa as regras e a calibração (`GET /v1/offline/pacote`). Sem o servidor, ele avalia as janelas no próprio celular com as mesmas regras, avisa o usuário e guarda o que aconteceu. Ao reconectar, envia tudo (`POST /v1/offline/itens`), com um identificador que impede duplicar.

## Rotas da API

Todas as rotas exigem `Authorization: Bearer <token>`, exceto uma lista fechada de rotas públicas, conferida por teste automático. Erros seguem o formato `{"erro": {"codigo", "mensagem", "detalhes"}}`.

**Coleta, estado e histórico**

| Método e caminho | Função |
|---|---|
| `GET /v1/saude` | Servidor e banco respondem? (pública) |
| `POST /v1/consentimento` | `{"aceito": true}` registra; `false` revoga |
| `POST /v1/amostras` | Até 500 amostras; avalia, age e devolve estado, ações e notificação. `403` sem consentimento |
| `GET /v1/estado` | Estado, última amostra, calibração, pausa e episódio atual |
| `POST /v1/autorrelato` | `{"tipo": "BEM" \| "ESTRESSADO", "momento"}` |
| `GET /v1/historico` | Avaliações, episódios com ações e autorrelatos (padrão: 24 h) |
| `POST /v1/episodios/atual/restaurar` | "Desfazer ambiente". `409` sem episódio |
| `POST /v1/episodios/{id}/feedback` | "A casa ajudou?" |

**Configuração**

| Método e caminho | Função |
|---|---|
| `GET`/`PUT /v1/preferencias` | Ações ativas, tipo de som, limites de temperatura, pausa |
| `GET`/`PUT /v1/regras` | Parâmetros das regras. `422` se incoerentes |
| `GET`/`PUT /v1/silencio` | Horário de silêncio |
| `GET`/`POST /v1/calibracao` | Linha de base vigente / calibrar com um período de repouso |
| `GET /v1/dispositivos` | Aparelhos (sem o `entity_id`) |
| `POST /v1/demo/estado` | Força um estado. Só com `MODO_DEMONSTRACAO=true` |

**Dados (LGPD)**

| Método e caminho | Função |
|---|---|
| `GET /v1/dados/exportar` | Exporta os dados do usuário em JSON (sem hashes nem tokens) |
| `DELETE /v1/dados` | Apaga os dados de saúde e os derivados |

**Conta**

| Método e caminho | Função |
|---|---|
| `GET /v1/conta/estado` | Já existe conta? (pública) |
| `POST /v1/conta/criar` | Cria a primeira conta (exige o `API_TOKEN`) |
| `POST /v1/conta/entrar`, `POST /v1/conta/sair` | Login e logout. 5 erros bloqueiam por 15 min |
| `GET /v1/conta` | Nome, e-mail, códigos de recuperação restantes e sessões ativas |
| `DELETE /v1/conta/sessoes/{id}` | Encerra uma sessão |
| `POST /v1/conta/senha` | Troca a senha e encerra as sessões dos outros aparelhos |
| `POST /v1/conta/codigos` | Gera novos códigos de recuperação |
| `POST /v1/conta/recuperar/codigo` | Recupera o acesso com um código |
| `POST`/`DELETE /v1/conta/google`, `POST /v1/conta/recuperar/google` | Recuperação com a conta Google (opcional, exige `GOOGLE_CLIENT_ID`) |

**Casa e rede**

| Método e caminho | Função |
|---|---|
| `GET /v1/servidor` | Identidade e nome do computador (pública) |
| `POST /v1/pareamento/codigo` | Troca o código de 6 dígitos pelo acesso (pública) |
| `GET /v1/casa/ha/procurar` | Procura o Home Assistant na rede |
| `POST /v1/casa/ha/entrar` | Endereço de login do Home Assistant |
| `GET /v1/casa/ha/retorno` | Volta do login no Home Assistant (página "Casa conectada") |
| `POST /v1/casa/ha/reencontrar` | Procura de novo o Home Assistant após troca de rede |
| `GET`/`PUT /v1/casa/ha` | Situação da conexão / colar o token à mão |
| `GET`/`PUT /v1/casa/aparelhos` | Lista e escolhe a luminária e o ar |
| `POST /v1/casa/aparelhos/testar` | Testa um aparelho |
| `GET /v1/casa/situacao` | Situação do Home Assistant e de cada aparelho |
| `GET /v1/offline/pacote`, `POST /v1/offline/itens` | Modo offline |

As páginas do computador (`/pareamento`, `/docs` e a situação da casa) recusam acesso vindo da rede (`403`).

## Variáveis do `.env`

| Variável | Uso |
|---|---|
| `DATABASE_URL` | Banco principal |
| `DATABASE_URL_TESTE` | Banco dos testes (apagado a cada teste; o nome deve conter "teste") |
| `API_TOKEN` | Código da instalação, usado só até a primeira conta ser criada |
| `HA_URL`, `HA_TOKEN` | Endereço e chave do Home Assistant, se não forem configurados pelo app |
| `HA_ENTIDADE_LUZ`, `HA_ENTIDADE_AR`, `HA_ENTIDADE_VOZ` | `entity_id` de cada aparelho, se não forem escolhidos pelo app (vazio = não usar) |
| `LATITUDE`, `LONGITUDE` | Local da temperatura externa (padrão: centro de Jataí-GO) |
| `RETENCAO_DIAS` | Dias de guarda das amostras brutas (padrão 30) |
| `MODO_DEMONSTRACAO` | `true` liga `POST /v1/demo/estado` (padrão `false`) |
| `GOOGLE_CLIENT_ID` | Recuperação de senha com o Google (vazio = desligada) |
| `SESSAO_DIAS` | Dias sem uso até a sessão do app expirar (padrão 30) |
| `ANUNCIAR_NA_REDE` | Anunciar o servidor por mDNS e reencontrar o Home Assistant (padrão `true`) |
| `PORTA` | Porta do servidor (padrão 8000) |
| `ATRASO_MAX_ACAO_MIN` | Atraso máximo para uma janela ainda acionar a casa (padrão 30; 0 = sem limite) |

## Testes

```powershell
python -m pytest
```

Os testes usam sempre o banco de teste e um Home Assistant simulado, que permite provocar falhas difíceis de reproduzir com aparelhos reais: um aparelho que não responde, uma falha parcial, uma alteração manual no meio do episódio. São 237 testes, organizados por etapa (`test_api_etapa1.py` a `test_etapa10.py`), mais os das regras, dos atuadores, da notificação, das métricas e da segurança.

### Teste com os aparelhos reais

```powershell
python -m scripts.testar_aparelhos conexao
python -m scripts.testar_aparelhos clima
python -m scripts.testar_aparelhos luz --repeticoes 5 --espera 5
python -m scripts.testar_aparelhos ar --repeticoes 3 --espera 10
```

## Ferramentas (pasta `windows`)

| Atalho | Função |
|---|---|
| `Instalar atalhos.bat` | Cria os atalhos Ligar e Desligar Smart Home (uma vez) |
| `Liberar busca na rede.bat` | Libera o mDNS no firewall, só em rede privada (uma vez) |
| `Verificar seguranca.bat` | Confere senhas, Git, banco, firewall, rede, administrador e o usuário do Home Assistant, e roda os testes de segurança. Não mostra senhas |
| `Gerar metricas.bat` | Gera `metricas\<data>\relatorio.md` e as planilhas `.csv` dos testes. Só lê o banco |
| `Redefinir senha.bat` | Troca a senha da conta, se ela for esquecida |

Para o T03, copie `metricas\sessoes_t03_modelo.csv` para `metricas\sessoes_t03.csv` e preencha as sessões antes de gerar as métricas.

## Segurança

Os controles de privacidade e de acesso, e como cada um é verificado, estão em [`SEGURANCA.md`](SEGURANCA.md).
