# Smart Home Emocional — servidor

Servidor local (FastAPI + PostgreSQL) que recebe as amostras do aplicativo Android.
Estado atual: **etapas 1 a 4 concluídas** (servidor completo da versão 1).

## Primeira configuração (Windows, PowerShell, na pasta `servidor`)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env        # preencha a senha do banco e o token
```

## Rodar os testes

```powershell
python -m pytest
```

## Rodar o servidor

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Documentação interativa: http://localhost:8000/docs (botão **Authorize** → cole o token).
- Teste rápido: http://localhost:8000/v1/saude

## Variáveis do `.env`

| Variável | Uso |
|---|---|
| `DATABASE_URL` | Banco principal |
| `DATABASE_URL_TESTE` | Banco dos testes (apagado a cada teste; o nome deve conter "teste") |
| `API_TOKEN` | Token que o app envia em `Authorization: Bearer <token>` |

| `HA_URL`, `HA_TOKEN` | Endereço e token de longa duração do Home Assistant |
| `HA_ENTIDADE_LUZ`, `HA_ENTIDADE_AR`, `HA_ENTIDADE_VOZ` | entity_id de cada aparelho (vazio = não usar) |
| `LATITUDE`, `LONGITUDE` | Local para a temperatura externa (padrão: centro de Jataí) |
| `RETENCAO_DIAS` | Dias de guarda das amostras brutas (padrão 30) |
| `MODO_DEMONSTRACAO` | `true` liga `POST /v1/demo/estado` (padrão `false`) |

## Endpoints (todos com `Authorization: Bearer <API_TOKEN>`, exceto `/v1/saude`)

| Método e caminho | Função |
|---|---|
| `GET /v1/saude` | Servidor e banco respondem? (sem token) |
| `POST /v1/consentimento` | `{"aceito": true}` registra; `false` revoga |
| `POST /v1/amostras` | Até 500 amostras; avalia, age e devolve estado, ações e notificação. `403` sem consentimento |
| `GET /v1/estado` | Painel: estado, última amostra, calibrado, pausado, suspensão, episódio |
| `POST /v1/autorrelato` | `{"tipo": "BEM" \| "ESTRESSADO", "momento"}` |
| `GET`/`PUT /v1/preferencias` | Ações ativas, tipo de som, limites, pausa. `422` ROTINA_ALEXA sem nome |
| `GET`/`PUT /v1/regras` | Parâmetros das regras. `422` se incoerentes |
| `POST /v1/calibracao` | `{"inicio", "fim"}` de repouso → mu, sigma (12 janelas válidas) |
| `GET /v1/calibracao` | Linha de base vigente |
| `GET /v1/dispositivos` | Aparelhos (sem entity_id) |
| `GET /v1/historico?inicio=&fim=&limite=` | Avaliações, episódios com ações e autorrelatos (padrão: 24 h) |
| `POST /v1/episodios/atual/restaurar` | "Desfazer ambiente". `409` sem episódio |
| `DELETE /v1/dados` | Apaga os dados de saúde e derivados (LGPD) |
| `POST /v1/demo/estado` | `{"estado"}`: força o estado (só com `MODO_DEMONSTRACAO=true`) |

Erros: `{"erro": {"codigo", "mensagem", "detalhes"}}`. Falha de aparelho não gera erro HTTP.

## Como as regras funcionam (etapa 2)

- Janelas fixas de 10 min alinhadas ao relógio; cada janela é avaliada uma vez, assim que
  recebe a primeira amostra. Amostra atrasada de janela já avaliada é gravada, mas ignorada.
- Antes da primeira calibração, as janelas ficam descartadas (`SEM_LINHA_DE_BASE`).
- Janela com mais de 20 passos é descartada (`MOVIMENTO`) sem mexer nos contadores.
- A linha de base é recalculada a cada 24 h com as janelas NORMAL e sem passos dos últimos
  7 dias (mínimo de 12), gerando um registro `ATUALIZACAO`.
- Parâmetros na tabela `regras_config` (valores iniciais do TCC).
- `tests/test_regras.py` confere que a máquina de estados dá o mesmo resultado da
  simulação do TCC (`tests/referencia/simulacao_regras.py`).

## Atuação (etapa 3)

- Subida para LEVE: luz quente (2700 K) com 40% de brilho.
- Subida para ELEVADO: aviso por voz (se houver Echo configurado) e ar-condicionado em modo
  frio a 24 °C, se a temperatura externa for >= 28 °C.
- Antes da primeira ação em cada aparelho, o estado dele é guardado; na volta a NORMAL o
  ambiente é restaurado, exceto o aparelho que o usuário tiver alterado à mão.
- Falha de um aparelho não interrompe os outros nem gera erro HTTP: vai em `acoes`.

## Teste com os aparelhos reais

```powershell
python -m scripts.testar_aparelhos conexao
python -m scripts.testar_aparelhos clima
python -m scripts.testar_aparelhos luz --repeticoes 5 --espera 5
python -m scripts.testar_aparelhos ar --repeticoes 3 --espera 10
```

## Notificação e autorrelato (etapa 4)

- A resposta de `POST /v1/amostras` traz `notificacao` pronta. Notifica ao subir de nível e,
  no mesmo estado, no máximo a cada `cooldown_notif_min` (30 min).
- Botões: `TOCAR_AUDIO` (só com `tipo_som = CELULAR`) e `ESTOU_BEM`.
- "Estou bem": estado NORMAL, ambiente restaurado e ações e avisos suspensos por 30 min.
- "Estou estressado": no mínimo LEVE (aciona as ações de LEVE se estava NORMAL).
- Após um autorrelato, o tempo mínimo entre mudanças conta a partir do relato.

## Ligar sem PowerShell (Windows)

Depois de instalar o servidor (passos acima), abra a pasta `windows` e dê dois cliques em
**Instalar atalhos.bat** (só uma vez). Daí em diante use os atalhos **Ligar Smart Home** e
**Desligar Smart Home** da área de trabalho. Detalhes em `windows/LEIA-ME.txt`.

## Rede e modo offline (etapa 10)

Depois de atualizar, rode de novo `pip install -r requirements.txt` (entrou a biblioteca `zeroconf`).

- **O app acha o servidor sozinho.** O servidor se anuncia no Wi-Fi (mDNS, `_smarthomeemocional._tcp`)
  com uma identidade fixa. No app, escolha o computador e digite o **código de 6 dígitos** da página
  `http://localhost:8000/pareamento` (vale 5 min e uma vez; 5 erros param o pareamento por 1 min).
  QR e digitação continuam como alternativas.
- **Entrar com o Home Assistant.** O servidor procura o Home Assistant na rede e o app abre a página
  de login do próprio Home Assistant. O servidor recebe um acesso temporário e cria uma chave de longa
  duração (nome "Smart Home Emocional dd/mm/aaaa hh:mm", visível no perfil do Home Assistant, em
  Segurança). Colar o token continua em "Avançado".
- **Troca de rede.** O app procura de novo o servidor com a mesma identidade quando o IP antigo não
  responde. O servidor guarda o uuid do Home Assistant e, a cada minuto, se o endereço salvo não
  responder, procura o mesmo Home Assistant na rede e grava o endereço novo.
  Luminária, ar e Alexa guardam o nome e a senha do Wi-Fi: a rede nova precisa repetir os da rede
  de casa (e ser de 2,4 GHz para a luminária).
- **Modo offline.** O app guarda as regras e a calibração (`GET /v1/offline/pacote`) e, sem servidor,
  avalia no celular com as mesmas regras, avisa e guarda o que aconteceu. Ao reconectar, envia
  (`POST /v1/offline/itens`, sem duplicar). Amostras atrasadas não fazem a casa agir
  (`ATRASO_MAX_ACAO_MIN`).

Rotas novas: `GET /v1/servidor`, `POST /v1/pareamento/codigo`, `GET /v1/casa/ha/procurar`,
`POST /v1/casa/ha/entrar`, `GET /v1/casa/ha/retorno`, `POST /v1/casa/ha/reencontrar`,
`GET /v1/casa/situacao`, `GET /v1/offline/pacote`, `POST /v1/offline/itens`.
