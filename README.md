# Smart Home Emocional

**Uma casa que acompanha o ritmo da pessoa.** Protótipo que lê os batimentos cardíacos de um smartwatch comercial, estima o nível de estresse comparando com o padrão de repouso da própria pessoa e, quando o batimento sobe, avisa o usuário e ajusta a casa: luz mais quente, ar-condicionado em dias quentes, áudio relaxante e respiração guiada. Quando a pessoa se acalma, a casa volta a como estava.

Trabalho de Conclusão de Curso do **Tecnólogo em Análise e Desenvolvimento de Sistemas** do **Instituto Federal de Goiás (IFG), Câmpus Jataí**, 2026.
Autor: **Maikell Freitas Oliveira Cruz** · Orientadora: **Profa. Me. Eliane Raimann**

> **Uso não clínico.** O sistema não identifica emoções nem faz diagnóstico. Ele compara a frequência cardíaca com o padrão do próprio usuário e trata o resultado como indício de estresse.

---

## Como funciona

```mermaid
flowchart LR
    R[Haylou Watch 2] --> F[Haylou Fun]
    F --> HC[Health Connect]
    HC --> A[App Android<br/>Java]
    A -- "amostras (HTTP, rede local)" --> S[Servidor<br/>FastAPI + PostgreSQL]
    S -- "estado, ações e notificação" --> A
    S -- "API REST" --> HA[Home Assistant]
    HA --> L[Luminária Tuya]
    HA --> AC[Ar-condicionado LG]
```

1. O relógio mede frequência cardíaca e passos; o app do fabricante grava os dados no **Health Connect**.
2. O **aplicativo Android** lê o Health Connect a cada 15 minutos e envia as amostras ao servidor da casa.
3. O **servidor** agrupa as amostras em janelas de 10 minutos e calcula o escore z em relação à linha de base do usuário: `z = (FC − μ) / máx(σ, 3)`.
4. Uma **máquina de estados com histerese** decide entre `NORMAL`, `LEVE` e `ELEVADO`, descartando janelas com movimento (mais de 80 passos) ou com poucas amostras.
5. Quando o estado sobe, o servidor guarda como os aparelhos estavam, aciona a casa pelo **Home Assistant** e devolve ao app a notificação pronta.
6. Com "Estou bem" ou a volta ao normal, a casa é **restaurada**, exceto o que o usuário mudou à mão.

## Principais recursos

- Coleta automática em segundo plano, sem ação do usuário.
- Inferência por regras explicáveis, com parâmetros configuráveis e calibração pessoal.
- Autorrelato ("Estou bem" / "Estou estressado") para acionar a casa e avaliar as regras.
- Restauração do ambiente que respeita alterações manuais.
- Falha de um aparelho não interrompe os outros (atuadores em paralelo, com tempo limite).
- **Modo offline:** sem o servidor, o app continua estimando o estado no celular e envia os dados ao reconectar, sem duplicar.
- **Conexão sem configuração:** o app encontra o servidor na rede por mDNS; QR code e código de 6 dígitos como alternativa.
- Login no Home Assistant pelo navegador: o app nunca vê a senha.
- Conta com senha e biometria, consentimento, exportação e exclusão de dados (LGPD).
- Modo demonstração, que simula os estados sem gravar medições.

## Tecnologias

| Camada | Tecnologias |
|---|---|
| Aplicativo | Java, Android 14+ (API 34), telas em XML com Material Design, Health Connect, WorkManager, NsdManager (mDNS) |
| Servidor | Python, FastAPI, PostgreSQL, SQLAlchemy, httpx, zeroconf, pytest |
| Casa | Home Assistant (API REST), integrações Tuya e LG ThinQ, Open-Meteo para a temperatura externa |
| Ferramentas | Android Studio, Git, GitHub |

## Estrutura do repositório

```
smart-home-emocional/
├── app/                    # Aplicativo Android (projeto do Android Studio)
│   └── app/release/        # APK de produção assinado (app-release.apk)
└── servidor/               # Servidor local
    ├── app/                # API, inferência, atuadores, rede e banco
    ├── tests/              # Testes automáticos (pytest)
    ├── scripts/            # Teste dos aparelhos, métricas, segurança, senha
    ├── windows/            # Atalhos .bat para ligar, desligar e verificar
    ├── metricas/           # Modelos para as métricas dos testes
    ├── README.md           # Detalhes do servidor e da API
    └── SEGURANCA.md        # Orientações de segurança
```

## Como executar

### O que é preciso

- Computador com Windows na mesma rede Wi-Fi do celular, com **Python 3** e **PostgreSQL** instalados.
- **Home Assistant** na rede local (no protótipo, Home Assistant OS em máquina virtual), com os aparelhos integrados.
- Celular com **Android 14 ou superior**, com o **Health Connect** e o app do relógio gravando os dados nele.

### Servidor

No PowerShell, dentro da pasta `servidor`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env        # preencha a senha do banco e as demais configurações
```

Depois, abra a pasta `servidor\windows` e dê dois cliques em **Instalar atalhos.bat** (só uma vez). A partir daí, use **Ligar Smart Home** e **Desligar Smart Home** na área de trabalho. Ao ligar, o navegador abre a página de pareamento, com o código para conectar o app.

Na primeira execução, permita que o Python use **redes privadas** no Firewall do Windows; sem isso o celular não encontra o servidor (o atalho **Liberar busca na rede.bat** ajuda nisso).

Para desenvolvimento, o servidor também pode ser iniciado direto:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

A documentação interativa da API fica em `http://localhost:8000/docs`.

### Aplicativo

- **Instalação direta:** copie `app/app/release/app-release.apk` para o celular e instale (é preciso permitir a instalação de fontes externas).
- **Pelo código:** abra a pasta `app` no Android Studio e execute no celular por depuração USB ou sem fio.

Ao abrir, um assistente guia a configuração: conectar o servidor da casa, conectar o Home Assistant e escolher os aparelhos, permitir o acesso aos batimentos e calibrar o padrão de repouso.

## Testes

```powershell
cd servidor
python -m pytest
```

São 237 testes automáticos, que usam um banco separado e um Home Assistant simulado. Eles conferem, entre outros pontos, que o servidor reproduz passo a passo a simulação das regras, que a falha de um aparelho não afeta os outros e que toda rota exige autenticação, exceto uma lista fechada de rotas públicas.

## Segurança e privacidade

- Os dados de saúde ficam no servidor da casa; nada é enviado para a nuvem do projeto.
- O arquivo `.env` (senhas e chaves) **nunca é versionado**: o repositório traz apenas o modelo `.env.example`.
- Senhas e códigos de recuperação são guardados só como hash (scrypt com sal); tokens de sessão, como SHA-256.
- O atalho **Verificar seguranca.bat** confere a configuração do computador e roda os testes de segurança, sem mostrar senhas.

Mais detalhes em [`servidor/SEGURANCA.md`](servidor/SEGURANCA.md).

## Limitações conhecidas

- O app do relógio (Haylou Fun) só envia os dados ao Health Connect enquanto está aberto; fechado, o atraso mediano observado foi de 146 minutos. Por isso a casa não reage a dados com mais de 30 minutos.
- A avaliação foi feita com um único participante: os resultados indicam viabilidade, não validam a inferência de estados emocionais.
- A integração com a Alexa foi prevista, mas não concluída.

## Licença das fontes

O aplicativo usa a fonte Inter, distribuída sob a SIL Open Font License (`app/licencas_fontes_Inter_OFL.txt`).
