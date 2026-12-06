# App Android — etapa 5 (coleta)

Extraia este zip em `C:\Users\yasmi\smart-home-emocional\app` (a pasta do projeto do
Android Studio). Ele substitui `AndroidManifest.xml`, `MainActivity.java` e
`activity_main.xml` e acrescenta as demais classes.

Arquivos:
- `AndroidManifest.xml` — permissões (internet, notificações, FC, passos, segundo plano) e a
  tela de política de privacidade exigida pelo Health Connect.
- `res/xml/network_security_config.xml` — libera HTTP para o servidor local (limitação RNF02).
- `Amostra.java` — uma medição (momento, FC, passos da janela).
- `Config.java` — endereço, token e marco do último envio (armazenamento privado do app).
- `LeitorHealthConnect.java` — leitura de FC e passos pela API do sistema (Android 14+) e
  associação dos passos à janela de 10 min de cada amostra.
- `ClienteServidor.java`, `ErroServidor.java` — chamadas à API (HttpURLConnection + org.json).
- `Sincronizador.java` — um ciclo: lê desde o último envio (com 60 min de sobreposição) e envia.
- `SincronizacaoWorker.java` — sincronização automática a cada 15 min (WorkManager).
- `MainActivity.java` + `activity_main.xml` — tela de configuração e diagnóstico (T01).
- `PoliticaPrivacidadeActivity.java` — texto de privacidade aberto pelo Health Connect.

## Atualização: passos por diferença
- `CalculadoraPassos.java` (novo) — o Haylou Fun grava passos em blocos de 1 h cujo total cresce a
  cada sincronização. O app guarda o último total visto de cada bloco e divide o aumento entre as
  medições de FC que chegaram no mesmo lote (resolução ~10–15 min em vez de 1 h). No primeiro uso,
  sem total anterior, espalha o total pelo tempo já decorrido do bloco.
- Alterados: `Config.java`, `LeitorHealthConnect.java`, `Sincronizador.java`, `MainActivity.java`.
