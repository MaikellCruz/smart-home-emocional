# Smart Home Emocional — servidor

Servidor local (FastAPI + PostgreSQL) que recebe as amostras do aplicativo Android.
Estado atual: **etapa 2** (amostras sem duplicar, regras de inferência, calibração e linha de base).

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

Nas próximas etapas entram `HA_URL`, `HA_TOKEN`, `LATITUDE` e `LONGITUDE`.

## Endpoints

| Método e caminho | Token | Função |
|---|---|---|
| `GET /v1/saude` | não | Verifica se o servidor e o banco respondem |
| `POST /v1/consentimento` | sim | `{"aceito": true}` registra; `false` revoga |
| `POST /v1/amostras` | sim | Recebe até 500 amostras; `403` sem consentimento; duplicadas não são regravadas |
| `POST /v1/calibracao` | sim | `{"inicio", "fim"}` de um período de repouso → mu, sigma (exige 12 janelas válidas) |
| `GET /v1/calibracao` | sim | Linha de base vigente (`calibrado: false` se ainda não houver) |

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
