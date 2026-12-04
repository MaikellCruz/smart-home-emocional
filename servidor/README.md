# Smart Home Emocional — servidor

Servidor local (FastAPI + PostgreSQL) que recebe as amostras do aplicativo Android.
Estado atual: **etapa 3** (regras de inferência, calibração, atuação pelo Home Assistant, episódios e restauração).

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
