# App Android — etapa 6 (interface)

Extraia em `C:\Users\yasmi\smart-home-emocional\app` e substitua tudo.

## Telas
| Tela | Arquivos | Função |
|---|---|---|
| Painel (inicial) | `MainActivity`, `activity_main.xml` | Estado, última FC, "Estou bem"/"Estou estressado", pausar, "Desfazer", sincronizar, navegação, modo demonstração |
| Configurações | `ConfiguracoesActivity`, `activity_configuracoes.xml` | Servidor, permissões, consentimento, diagnóstico (T01), sincronização automática, regras (z_leve e máx. de passos), excluir dados |
| Calibração | `CalibracaoActivity`, `activity_calibracao.xml` | Linha de base atual; calibrar com as últimas N horas ou a última noite |
| Preferências | `PreferenciasActivity`, `activity_preferencias.xml` | Luz, ar, voz, tipo de som, rotina da Alexa, temperaturas |
| Histórico | `HistoricoActivity`, `GraficoFcView`, `activity_historico.xml` | Gráfico de FC por estado, ajustes do ambiente com tempos, autorrelatos |
| Áudio relaxante | `PlayerActivity`, `AudioService`, `activity_player.xml` | Ruído marrom gerado no app, música do celular, volume, temporizador |
| Privacidade | `PoliticaPrivacidadeActivity` | Texto exigido pelo Health Connect |

## Outras classes
- `TelaBase` — base das telas (margens, tarefas em segundo plano, mensagens de erro).
- `Notificador` — canais e notificação devolvida pelo servidor, com os botões.
- `AcaoNotificacaoReceiver` — botão "Estou bem" da notificação (sem abrir o app).
- `ClienteServidor` — agora com todos os endpoints da API.
- `res/drawable/ic_notificacao.xml` — ícone das notificações.
