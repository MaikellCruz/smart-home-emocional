# Novo visual do app + funcionalidades da etapa 7 — como aplicar

## 1. Copiar os arquivos
Extraia `app_etapa7.zip` dentro de `C:\Users\yasmi\smart-home-emocional\app`
(a mesma pasta onde ficam `build.gradle.kts` e a pasta `app\`). Aceite substituir os arquivos.

## 2. Apagar os dois arquivos que mudaram de nome (se ainda existirem)
No PowerShell, dentro de `C:\Users\yasmi\smart-home-emocional\app`:

    Remove-Item app\src\main\java\br\edu\ifg\smarthomeemocional\ConfiguracoesActivity.java
    Remove-Item app\src\main\res\layout\activity_configuracoes.xml

(A tela virou `DesenvolvedorActivity` / `activity_desenvolvedor.xml`.)

## 3. Fontes
Inter (textos) e Manrope (títulos) já vêm no pacote. O pacote da Manrope recebido vai até o
peso Bold, então os títulos grandes usam a Manrope Bold.

## 4. Dependências (leitor de QR e login com o Google)
Em `app\build.gradle.kts`, dentro de `dependencies { ... }`, confira que estas linhas
estão presentes e toque em *Sync Now*:

    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")
    implementation("androidx.credentials:credentials:1.5.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.5.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")

(Se o Android Studio sugerir versões mais novas, pode aceitar.)

## 5. Rodar
Android Studio: *File > Sync Project with Gradle Files* e depois *Run*.
Se o ícone antigo continuar na tela inicial, reinicie o celular. Não desinstale o app: isso apaga o endereço do servidor, o token e o marco de sincronização.

## Login (etapa 9)
- Ao abrir o app atualizado pela primeira vez, ele pede para **criar a conta** (usa o código
  de acesso do servidor que já está salvo). Depois disso, o código de acesso deixa de abrir
  os dados: só e-mail e senha.
- Recuperar a senha: código de recuperação, conta Google (se configurada) ou, no computador
  do servidor, `python -m scripts.redefinir_senha`.
- Ajustes > Conta e segurança: trocar senha, digital, Google, novos códigos, aparelhos e sair.

### Configurar o Google (opcional, uma vez)
1. Acesse console.cloud.google.com e crie um projeto (ex.: Smart Home Emocional).
2. Em "Google Auth Platform" (ou "Tela de consentimento OAuth"): tipo Externo, nome do app e
   seu e-mail. Em "Público-alvo", adicione seu e-mail como usuário de teste.
3. Credenciais > Criar credenciais > ID do cliente OAuth > **Android**:
   pacote `br.edu.ifg.smarthomeemocional` e a impressão digital SHA-1. Para ver a SHA-1,
   no terminal do Android Studio (pasta `app`): `.\gradlew signingReport` (variante debug).
4. Crie outro ID do cliente OAuth do tipo **Aplicativo da Web**. Copie o ID dele
   (termina em `.apps.googleusercontent.com`).
5. No `.env` do servidor: `GOOGLE_CLIENT_ID=<o ID Web>` e reinicie o servidor.

## Conexão fácil, troca de rede e modo offline (etapa 10) — exige o servidor da etapa 10
Nenhuma dependência nova no Gradle.

**Primeira configuração**
1. O app procura o servidor no Wi-Fi sozinho (sem digitar IP). Toque no computador achado.
2. Digite o código de 6 dígitos que aparece na página do computador ("Ligar Smart Home").
   Não achou? Aparecem as dicas e as opções antigas (ler QR ou digitar o endereço).
3. O servidor procura o Home Assistant na rede. "Entrar com o Home Assistant" abre a página de
   login do próprio Home Assistant no navegador; depois de entrar, toque em "Voltar ao app".
   Colar o token continua em "Avançado".

**Trocar de rede** (ex.: roteamento do celular na banca)
- App e servidor se reencontram sozinhos (o app guarda a identidade do servidor, não o IP).
- Ajustes > Rede e acesso: situação do servidor, do Home Assistant e de cada aparelho;
  "Vou trocar de rede" (roteiro) e "Testar a casa agora".
- Luminária, ar e Alexa guardam o nome e a senha do Wi-Fi: o roteamento deve repetir os da
  rede de casa, em 2,4 GHz, com o roteador de casa desligado.
- A testar no seu aparelho: quando o próprio celular é o roteamento, alguns Android não
  deixam o app procurar na rede. Nesse caso, use "Digitar endereço" uma vez.

**Sem servidor (modo offline)**
- O app guarda as regras e a sua calibração a cada contato com o servidor.
- Sem servidor, avalia no celular com as mesmas regras (testadas lado a lado com as do
  servidor), avisa com Respirar / Tocar áudio / Estou bem, e a faixa "Sem conexão com a casa"
  aparece no Início. Toque nela para ver o que está "Aguardando envio".
- "Estou bem" e "Estou estressado" ficam guardados e vão para o servidor quando reconectar.
- Luz e ar só voltam a agir com o servidor; momentos que já passaram vão só para o histórico.
- Limite do Android: em segundo plano a verificação roda no máximo a cada 15 minutos.

## Assistente de primeira configuração (etapa 8)
Abre sozinho na primeira vez (sem servidor configurado). Para abrir de novo:
Ajustes > Área do desenvolvedor > "Abrir o assistente de configuração".
No computador do servidor, a página http://localhost:8000/pareamento mostra o código QR.

## Funcionalidades novas (etapa 7) — exigem o servidor atualizado
1. **"A casa ajudou?"**: no Início, depois que um momento de atenção termina e a casa volta ao normal.
2. **Respiração guiada**: Início > "Respirar com calma", tela de Áudio e botão "Respirar" da notificação.
3. **Aviso de coleta parada**: no Início, quando nenhuma medição chega há mais de 1 h.
4. **Resumo da semana**: Histórico > "Resumo da semana".
5. **Exportar meus dados**: Ajustes > Privacidade (arquivo .json; você escolhe onde salvar).
6. **Horário de silêncio**: Ajustes > Bem-estar e casa (sem luz nem fala da Alexa; ar e aviso continuam).

## Onde ficou cada coisa
- Início: estado em linguagem simples, "Como você está agora?", ambiente e áudio.
- Histórico: gráfico com seu padrão e faixa de atenção, % de tempo em cada estado, momentos de atenção.
- Áudio: play/pausa, ruído marrom ou música, volume, temporizador.
- Ajustes: tema (automático/claro/escuro), calibração, ajustes da casa, som relaxante,
  pausar automações, privacidade, excluir dados e **Área do desenvolvedor**.
- Área do desenvolvedor: servidor e token, permissões, consentimento, sincronização,
  dados brutos, regras, modo demonstração e diagnóstico.

Fontes: Inter © The Inter Project Authors, licença SIL OFL 1.1 (ver `licencas_fontes_Inter_OFL.txt`).
