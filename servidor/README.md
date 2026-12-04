# Smart Home Emocional — servidor

Servidor local (FastAPI + PostgreSQL) que recebe as amostras do aplicativo Android.
Estado atual: **etapa 1** (saúde, consentimento e recebimento de amostras sem duplicar).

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

## Endpoints da etapa 1

| Método e caminho | Token | Função |
|---|---|---|
| `GET /v1/saude` | não | Verifica se o servidor e o banco respondem |
| `POST /v1/consentimento` | sim | `{"aceito": true}` registra; `false` revoga |
| `POST /v1/amostras` | sim | Recebe até 500 amostras; `403` sem consentimento; duplicadas não são regravadas |
