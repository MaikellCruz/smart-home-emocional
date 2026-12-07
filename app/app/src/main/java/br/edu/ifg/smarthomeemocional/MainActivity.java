package br.edu.ifg.smarthomeemocional;

import android.Manifest;
import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;

/**
 * Início: o estado em linguagem simples, "Como você está agora?", o ambiente e o áudio.
 * Dados técnicos (z, janelas, sincronização) ficam só na Área do desenvolvedor.
 */
public class MainActivity extends TelaBase {

    private static final DateTimeFormatter HORA = DateTimeFormatter.ofPattern("HH:mm");
    /** Sem medição nova há mais que isso → aviso de coleta parada. */
    static final long LIMITE_COLETA_MIN = 60;

    private View cartaoEstado;
    private AnelEstadoView anel;
    private TextView textoFc;
    private TextView textoRotulo;
    private TextView textoTitulo;
    private TextView textoExplicacao;
    private TextView chipMedido;
    private TextView chipPadrao;
    private Button botaoDesfazer;
    private Button botaoCalibrar;
    private TextView textoAutomacoes;
    private TextView textoLuz;
    private TextView textoAr;
    private View cartaoColeta;
    private View cartaoFeedback;
    private View cartaoOffline;
    private long episodioFeedback = -1;
    /** Abriu o app do relógio: ao voltar, sincroniza sozinho. */
    private boolean voltandoDoRelogio;

    private ActivityResultLauncher<String> pedirNotificacoes;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_main);
        configurarNavegacao(R.id.nav_inicio);
        Notificador.criarCanais(this);

        cartaoEstado = findViewById(R.id.cartaoEstado);
        anel = findViewById(R.id.anel);
        textoFc = findViewById(R.id.textoFc);
        textoRotulo = findViewById(R.id.textoRotulo);
        textoTitulo = findViewById(R.id.textoTitulo);
        textoExplicacao = findViewById(R.id.textoExplicacao);
        chipMedido = findViewById(R.id.chipMedido);
        chipPadrao = findViewById(R.id.chipPadrao);
        botaoDesfazer = findViewById(R.id.botaoDesfazer);
        botaoCalibrar = findViewById(R.id.botaoCalibrar);
        textoAutomacoes = findViewById(R.id.textoAutomacoes);
        textoLuz = findViewById(R.id.textoLuz);
        textoAr = findViewById(R.id.textoAr);
        cartaoColeta = findViewById(R.id.cartaoColeta);
        cartaoFeedback = findViewById(R.id.cartaoFeedback);
        cartaoOffline = findViewById(R.id.cartaoOffline);
        cartaoOffline.setOnClickListener(v -> abrir(FilaActivity.class));

        pedirNotificacoes = registerForActivityResult(
                new ActivityResultContracts.RequestPermission(), concedida -> {
                    if (!concedida) {
                        avisar("Sem permissão de notificação, os avisos não aparecem.");
                    }
                });
        if (!Notificador.podeNotificar(this)) {
            pedirNotificacoes.launch(Manifest.permission.POST_NOTIFICATIONS);
        }

        findViewById(R.id.botaoAjustes).setOnClickListener(v -> abrir(AjustesActivity.class));
        findViewById(R.id.botaoBem).setOnClickListener(v -> autorrelato("BEM"));
        findViewById(R.id.botaoEstressado).setOnClickListener(v -> autorrelato("ESTRESSADO"));
        botaoDesfazer.setOnClickListener(v -> desfazer());
        findViewById(R.id.cartaoAudio).setOnClickListener(v -> abrir(PlayerActivity.class));
        findViewById(R.id.cartaoAmbiente).setOnClickListener(v -> abrir(PreferenciasActivity.class));
        findViewById(R.id.cartaoRespirar).setOnClickListener(v -> abrir(RespiracaoActivity.class));
        findViewById(R.id.botaoSincronizarColeta).setOnClickListener(v -> sincronizar());
        findViewById(R.id.botaoAbrirRelogio).setOnClickListener(v -> {
            if (AppRelogio.abrir(this)) {
                voltandoDoRelogio = true;
            } else {
                avisar("Não encontrei o app do relógio (Haylou Fun) neste celular.");
            }
        });
        findViewById(R.id.botaoAjudou).setOnClickListener(v -> responder(true));
        findViewById(R.id.botaoNaoAjudou).setOnClickListener(v -> responder(false));
        findViewById(R.id.botaoFeedbackFechar).setOnClickListener(v -> {
            config.setFeedbackDispensado(episodioFeedback);
            cartaoFeedback.setVisibility(View.GONE);
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        ((TextView) findViewById(R.id.textoSaudacao)).setText(saudacao());
        if (voltandoDoRelogio && !config.getUrlServidor().isEmpty()) {
            voltandoDoRelogio = false;
            sincronizar(); // já atualiza o painel no fim
        } else {
            atualizar();
        }
    }

    // ---------- painel ----------

    private void atualizar() {
        if (config.getUrlServidor().isEmpty()) {
            mostrarSemServidor();
            return;
        }
        rodar(() -> {
            JSONObject e = cliente().estado();
            // etapa 10: de volta ao servidor, entrega o que ficou no celular e guarda o pacote
            try {
                if (FilaOffline.tamanho(this) > 0) {
                    FilaOffline.enviar(this, cliente());
                }
                if (ModoOffline.pacote(this) == null) {
                    ModoOffline.guardarPacote(this, cliente().pacoteOffline());
                }
            } catch (ErroServidor ignorada) {
                // tenta de novo na próxima vez
            }
            return e;
        }, this::mostrarEstado, erro -> {
            if (erro.semConexao()) {
                mostrarOffline(); // etapa 10: o celular cuida sozinho
            } else {
                avisar(erro.paraUsuario());
            }
        });
    }

    /** Sem servidor: avalia no celular com a calibração guardada e mostra o resultado. */
    private void mostrarOffline() {
        rodar(() -> {
            try {
                ModoOffline.avaliarAgora(this);
            } catch (Exception ignorada) {
                // sem Health Connect: mostra o último estado guardado
            }
            return ModoOffline.estadoParaTela(this);
        }, this::mostrarEstado);
    }

    private void mostrarSemServidor() {
        pintar("NORMAL", 1f);
        textoFc.setText("—");
        textoRotulo.setText("Primeiros passos");
        textoTitulo.setText("Vamos começar");
        textoExplicacao.setText("Conecte o app ao servidor da sua casa para acompanhar "
                + "seus batimentos e ajustar o ambiente.");
        mostrarChips(null, null);
        botaoDesfazer.setVisibility(View.GONE);
        botaoCalibrar.setText("Configurar conexão");
        botaoCalibrar.setOnClickListener(v -> abrir(AssistenteActivity.class));
        botaoCalibrar.setVisibility(View.VISIBLE);
        textoAutomacoes.setText("");
        textoLuz.setText("Sem conexão");
        textoAr.setText("Sem conexão");
        cartaoColeta.setVisibility(View.GONE);
        cartaoFeedback.setVisibility(View.GONE);
    }

    private void mostrarEstado(JSONObject e) {
        boolean offline = e.optBoolean("offline");
        mostrarFaixaOffline(offline);
        String estado = e.optString("estado", "NORMAL");
        Double padrao = e.isNull("padrao_bpm") ? null : e.optDouble("padrao_bpm");
        JSONObject ultima = e.optJSONObject("ultima_amostra");
        int fc = ultima != null ? ultima.optInt("fc_bpm") : 0;
        textoFc.setText(fc > 0 ? String.valueOf(fc) : "—");

        boolean episodio = e.optBoolean("episodio_em_andamento");
        if (!e.optBoolean("calibrado")) {
            pintar("NORMAL", 1f);
            textoRotulo.setText("Calibração pendente");
            textoTitulo.setText("Vamos conhecer seu ritmo");
            textoExplicacao.setText("Para comparar seus batimentos com o seu próprio padrão, "
                    + "o app precisa de algumas horas de repouso, como uma noite de sono.");
            botaoCalibrar.setText("Calibrar meu padrão");
            botaoCalibrar.setOnClickListener(v -> abrir(CalibracaoActivity.class));
            botaoCalibrar.setVisibility(View.VISIBLE);
        } else {
            botaoCalibrar.setVisibility(View.GONE);
            pintar(estado, AnelEstadoView.fracao(fc, padrao));
            switch (estado) {
                case "LEVE":
                    textoRotulo.setText("Atenção leve");
                    textoTitulo.setText("Um pouco acima do habitual");
                    textoExplicacao.setText(offline
                            ? "Seus batimentos estão um pouco acima do seu padrão. Que tal uma pausa?"
                            : episodio
                            ? "Seus batimentos estão um pouco acima do seu padrão. "
                            + "A casa fez ajustes suaves para ajudar."
                            : "Seus batimentos estão um pouco acima do seu padrão.");
                    break;
                case "ELEVADO":
                    textoRotulo.setText("Atenção");
                    textoTitulo.setText("Bem acima do habitual");
                    textoExplicacao.setText("Que tal uma pausa? Respire fundo e devagar "
                            + "algumas vezes." + (offline ? "" : " A casa foi ajustada para ajudar."));
                    break;
                default:
                    textoRotulo.setText("Normal");
                    textoTitulo.setText("Tudo tranquilo");
                    textoExplicacao.setText("Seus batimentos estão dentro do seu padrão.");
            }
        }
        botaoDesfazer.setVisibility(episodio ? View.VISIBLE : View.GONE);
        mostrarChips(ultima, padrao);
        if (offline) {
            String desde = MainActivity.dataCurta(e.optString("linha_base_desde", ""));
            if (e.optBoolean("calibrado")) {
                textoExplicacao.append("\n\nCalculado no celular com a sua calibração"
                        + (desde.isEmpty() ? "" : " de " + desde) + ".");
            }
            textoAutomacoes.setText("Sem conexão com a casa");
            textoLuz.setText("Volta a agir quando reconectar");
            textoAr.setText("Volta a agir quando reconectar");
            cartaoColeta.setVisibility(View.GONE);
            cartaoFeedback.setVisibility(View.GONE);
            return;
        }

        // ambiente
        JSONArray ajustes = e.optJSONArray("ajustes_ativos");
        String suspenso = e.isNull("acoes_suspensas_ate") ? null : e.optString("acoes_suspensas_ate");
        if (e.optBoolean("pausado")) {
            textoAutomacoes.setText("Pausadas");
        } else if (e.optBoolean("em_silencio")) {
            textoAutomacoes.setText("Horário de silêncio");
        } else if (suspenso != null) {
            textoAutomacoes.setText("Pausadas até " + hora(suspenso));
        } else {
            textoAutomacoes.setText("Automações ativas");
        }
        textoLuz.setText(contem(ajustes, "LUZ") ? "Luz suave aplicada" : "Como você deixou");
        textoAr.setText(contem(ajustes, "AR") ? "Ajustado pelo sistema" : "Como você deixou");

        mostrarColeta(e.optBoolean("consentimento"), ultima);
        mostrarFeedback(e.optJSONObject("feedback_pendente"));
    }

    /** Aviso quando as medições pararam de chegar (relógio sem sincronizar, por exemplo). */
    private void mostrarColeta(boolean consentimento, JSONObject ultima) {
        String titulo = null;
        if (ultima == null) {
            if (consentimento) {
                titulo = "Ainda não chegou nenhuma medição do relógio";
            }
        } else {
            long min = minutosDesde(ultima.optString("momento"));
            if (min > LIMITE_COLETA_MIN) {
                titulo = "Seus batimentos não chegam há " + duracao(min);
            }
        }
        cartaoColeta.setVisibility(titulo == null ? View.GONE : View.VISIBLE);
        if (titulo != null) {
            ((TextView) findViewById(R.id.textoColetaTitulo)).setText(titulo);
        }
    }

    /** Pergunta "A casa ajudou?" sobre o último episódio encerrado (se ainda sem resposta). */
    private void mostrarFeedback(JSONObject pendente) {
        if (pendente == null || pendente.optLong("id") == config.getFeedbackDispensado()) {
            cartaoFeedback.setVisibility(View.GONE);
            episodioFeedback = -1;
            return;
        }
        episodioFeedback = pendente.optLong("id");
        ((TextView) findViewById(R.id.textoFeedback)).setText("Momento de atenção das "
                + hora(pendente.optString("inicio")) + " às " + hora(pendente.optString("fim")));
        cartaoFeedback.setVisibility(View.VISIBLE);
    }

    private void responder(boolean ajudou) {
        long id = episodioFeedback;
        if (id < 0) {
            return;
        }
        rodar(() -> cliente().responderFeedback(id, ajudou), r -> {
            cartaoFeedback.setVisibility(View.GONE);
            avisar(ajudou ? "Obrigado! Que bom que ajudou." : "Obrigado pela resposta.");
        });
    }

    private void sincronizar() {
        avisar("Sincronizando…");
        rodar(() -> new Sincronizador(this).executar(), r -> {
            if (r.offline) {
                avisar("Sem conexão com a casa: avaliado no celular.");
                mostrarEstado(ModoOffline.estadoParaTela(this));
                return;
            }
            avisar(r.recebidas > 0 ? r.recebidas + " medições novas enviadas."
                    : "Nenhuma medição nova no celular ainda. Abra o app do relógio para ele sincronizar.");
            atualizar();
        });
    }

    private void mostrarChips(JSONObject ultima, Double padrao) {
        if (ultima != null) {
            chipMedido.setText(medidoHa(ultima.optString("momento")));
            chipMedido.setVisibility(View.VISIBLE);
        } else {
            chipMedido.setVisibility(View.GONE);
        }
        if (padrao != null) {
            chipPadrao.setText("Seu padrão: " + Math.round(padrao) + " bpm");
            chipPadrao.setVisibility(View.VISIBLE);
        } else {
            chipPadrao.setVisibility(View.GONE);
        }
    }

    /** Cores do cartão e do anel conforme o estado. */
    private void pintar(String estado, float fracao) {
        int fundo;
        int trilha;
        int forte;
        int rotulo;
        switch (estado) {
            case "LEVE":
                fundo = R.color.leve_fundo;
                trilha = R.color.leve_anel;
                forte = R.color.leve;
                rotulo = R.color.leve_texto;
                break;
            case "ELEVADO":
                fundo = R.color.elevado_fundo;
                trilha = R.color.elevado_anel;
                forte = R.color.elevado;
                rotulo = R.color.elevado_texto;
                break;
            default:
                fundo = R.color.normal_fundo;
                trilha = R.color.normal_anel;
                forte = R.color.normal;
                rotulo = R.color.primaria_texto;
        }
        cartaoEstado.setBackgroundTintList(ColorStateList.valueOf(getColor(fundo)));
        textoRotulo.setTextColor(getColor(rotulo));
        anel.definir(getColor(trilha), getColor(forte), fracao);
    }

    // ---------- ações ----------

    private void autorrelato(String tipo) {
        if (config.getUrlServidor().isEmpty()) {
            avisar("Configure a conexão primeiro.");
            return;
        }
        rodar(() -> cliente().autorrelato(tipo), r -> {
            avisar("BEM".equals(tipo)
                    ? "Que bom! Avisos e ajustes pausados por 30 minutos."
                    : "Registrado. A casa vai ajudar você a relaxar.");
            atualizar();
        }, erro -> {
            if (!erro.semConexao()) {
                avisar(erro.paraUsuario());
                return;
            }
            // etapa 10: guarda no celular; vai para o servidor quando reconectar
            ModoOffline.registrarRelato(this, tipo);
            avisar("BEM".equals(tipo)
                    ? "Guardado no celular. Avisos pausados por 30 minutos."
                    : "Guardado no celular. Que tal respirar um pouco?");
            mostrarEstado(ModoOffline.estadoParaTela(this));
        });
    }

    private void desfazer() {
        rodar(() -> cliente().desfazerAmbiente(), r -> {
            avisar(r.optBoolean("restaurado") ? "Pronto, a casa voltou a como estava."
                    : "Não foi possível desfazer tudo. Veja a Área do desenvolvedor.");
            atualizar();
        });
    }

    /** Faixa "Sem conexão com a casa" (offline) ou "itens para enviar" (fila com itens). */
    private void mostrarFaixaOffline(boolean offline) {
        int fila = FilaOffline.tamanho(this);
        if (!offline && fila == 0) {
            cartaoOffline.setVisibility(View.GONE);
            return;
        }
        String itens = fila == 0 ? "nada para enviar" : fila == 1 ? "1 item para enviar"
                : fila + " itens para enviar";
        ((TextView) findViewById(R.id.textoOfflineTitulo)).setText(offline
                ? "Sem conexão com a casa" : "Conectado de novo");
        ((TextView) findViewById(R.id.textoOfflineSub)).setText(offline
                ? "O celular está cuidando sozinho · " + itens
                : "Enviando o que ficou guardado · " + itens);
        cartaoOffline.setVisibility(View.VISIBLE);
    }

    // ---------- textos ----------

    /** "2026-11-28T03:00:00Z" → "28/11" ("" se não der). */
    static String dataCurta(String iso) {
        try {
            return OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
                    .format(DateTimeFormatter.ofPattern("dd/MM"));
        } catch (Exception e) {
            return "";
        }
    }

    private static String saudacao() {
        int h = LocalTime.now().getHour();
        return h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    }

    private static long minutosDesde(String iso) {
        try {
            return Duration.between(OffsetDateTime.parse(iso).toInstant(), Instant.now()).toMinutes();
        } catch (Exception e) {
            return 0;
        }
    }

    /** 75 → "1 h 15 min"; 40 → "40 min"; 3000 → "2 dias". */
    static String duracao(long min) {
        if (min < 60) {
            return min + " min";
        }
        if (min < 24 * 60) {
            long h = min / 60;
            long m = min % 60;
            return m == 0 ? h + " h" : h + " h " + m + " min";
        }
        long d = min / (24 * 60);
        return d == 1 ? "1 dia" : d + " dias";
    }

    private static String medidoHa(String iso) {
        try {
            long min = Duration.between(OffsetDateTime.parse(iso).toInstant(), Instant.now())
                    .toMinutes();
            if (min < 1) {
                return "Medido agora";
            }
            if (min < 60) {
                return "Medido há " + min + " min";
            }
            if (min < 24 * 60) {
                return "Medido há " + (min / 60) + " h";
            }
            return "Medido em " + hora(iso);
        } catch (Exception e) {
            return "Medição recente";
        }
    }

    private static boolean contem(JSONArray lista, String valor) {
        for (int i = 0; lista != null && i < lista.length(); i++) {
            if (valor.equals(lista.optString(i))) {
                return true;
            }
        }
        return false;
    }

    static String resumoAcoes(JSONArray acoes) {
        if (acoes == null || acoes.length() == 0) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < acoes.length(); i++) {
            JSONObject a = acoes.optJSONObject(i);
            if (a != null) {
                sb.append("\n").append(a.optString("tipo")).append(": ").append(a.optString("status"));
            }
        }
        return sb.toString();
    }

    static String hora(String iso) {
        try {
            return OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
                    .format(HORA);
        } catch (Exception e) {
            return "?";
        }
    }
}
