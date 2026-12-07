package br.edu.ifg.smarthomeemocional;

import android.health.connect.datatypes.HeartRateRecord;
import android.health.connect.datatypes.StepsRecord;
import android.os.Bundle;
import android.widget.Button;
import android.widget.EditText;
import android.view.View;
import android.widget.CompoundButton;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

/**
 * Área do desenvolvedor: servidor, permissões do Health Connect, consentimento, diagnóstico
 * da coleta (T01), sincronização automática, regras (z_leve e máximo de passos) e modo
 * demonstração. Concentra os dados técnicos para que as outras telas fiquem simples.
 * Rede e Health Connect rodam em segundo plano (executor da TelaBase).
 */
public class DesenvolvedorActivity extends TelaBase {

    private static final DateTimeFormatter HORA = DateTimeFormatter.ofPattern("HH:mm:ss");

    private LeitorHealthConnect leitor;
    private TextView textoStatus;
    private EditText campoUrl;
    private EditText campoToken;

    private ActivityResultLauncher<String[]> pedirPermissoes;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_desenvolvedor);
        configurarBarra("Área do desenvolvedor");

        leitor = new LeitorHealthConnect(this);
        textoStatus = findViewById(R.id.textoStatus);
        campoUrl = findViewById(R.id.campoUrl);
        campoToken = findViewById(R.id.campoToken);
        campoUrl.setText(config.getUrlServidor());
        campoToken.setText(config.getToken());

        // As permissões do Health Connect são permissões de execução comuns no Android 14+:
        // o pedido abre a tela de permissões do Health Connect.
        pedirPermissoes = registerForActivityResult(
                new ActivityResultContracts.RequestMultiplePermissions(),
                resultado -> mostrar(textoPermissoes(resultado)));

        Button botaoSalvar = findViewById(R.id.botaoSalvar);
        botaoSalvar.setOnClickListener(v -> salvarETestar());
        findViewById(R.id.botaoPermissoes).setOnClickListener(v -> {
            if (!leitor.disponivel()) {
                mostrar("Health Connect indisponível neste aparelho (exige Android 14+).");
                return;
            }
            boolean todas = true;
            for (String perm : LeitorHealthConnect.PERMISSOES) {
                todas &= leitor.temPermissao(perm);
            }
            if (todas) {
                // já concedidas: o pedido voltaria sem abrir nada; abre a tela do Health Connect
                mostrar("Todas as permissões já estão concedidas.\n\n" + estadoGeral());
                abrirPermissoesHealthConnect();
                return;
            }
            pedirPermissoes.launch(LeitorHealthConnect.PERMISSOES);
        });
        findViewById(R.id.botaoConsentimento).setOnClickListener(v -> darConsentimento());
        findViewById(R.id.botaoBrutos).setOnClickListener(v -> verDadosBrutos());
        findViewById(R.id.botaoJanelas).setOnClickListener(v -> verJanelas());
        findViewById(R.id.botaoSincronizar).setOnClickListener(v -> sincronizarAgora());
        findViewById(R.id.botaoAssistente).setOnClickListener(v -> abrir(AssistenteActivity.class));
        findViewById(R.id.botaoAbrirRelogio).setOnClickListener(v -> {
            if (!AppRelogio.abrir(this)) {
                mostrar("Não encontrei o app do relógio. Procurei um app com \"Haylou\" no nome.");
            }
        });

        findViewById(R.id.botaoSalvarRegras).setOnClickListener(v -> salvarRegras());
        findViewById(R.id.botaoDemoNormal).setOnClickListener(v -> demo("NORMAL"));
        findViewById(R.id.botaoDemoLeve).setOnClickListener(v -> demo("LEVE"));
        findViewById(R.id.botaoDemoElevado).setOnClickListener(v -> demo("ELEVADO"));

        CompoundButton chave = findViewById(R.id.chaveAutomatico);
        chave.setChecked(config.isAutomatico());
        chave.setOnCheckedChangeListener((b, ligado) -> {
            config.setAutomatico(ligado);
            if (ligado) {
                SincronizacaoWorker.agendar(this);
                mostrar("Sincronização automática ligada (a cada ~15 min).");
            } else {
                SincronizacaoWorker.cancelar(this);
                mostrar("Sincronização automática desligada.");
            }
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        mostrar(estadoGeral() + "\n\nÚltima sincronização:\n" + config.getUltimoResumo());
        if (!config.getUrlServidor().isEmpty()) {
            carregarRegras();
            carregarDemo();
        } else {
            mostrarDemo(false);
        }
    }

    // ---------- modo demonstração ----------

    private void carregarDemo() {
        rodar(() -> cliente().estado(), e -> mostrarDemo(e.optBoolean("modo_demonstracao")));
    }

    private void mostrarDemo(boolean ligado) {
        ((TextView) findViewById(R.id.textoDemo)).setText(ligado
                ? "Ligado no servidor. Toque em um estado para simular (aciona notificação e "
                + "ajustes da casa como se fosse real)."
                : "Desligado no servidor. Para usar na apresentação, defina "
                + "MODO_DEMONSTRACAO=true no .env e reinicie o servidor.");
        findViewById(R.id.botoesDemo).setVisibility(ligado ? View.VISIBLE : View.GONE);
    }

    private void demo(String estado) {
        rodar(() -> cliente().demoEstado(estado), r -> {
            Notificador.mostrarSeHouver(this, r);
            mostrar("Demonstração: " + r.optString("estado")
                    + MainActivity.resumoAcoes(r.optJSONArray("acoes")));
        });
    }

    // ---------- regras ----------

    private void carregarRegras() {
        rodar(() -> cliente().lerRegras(), r -> {
            ((EditText) findViewById(R.id.campoZLeve)).setText(String.valueOf(r.optDouble("z_leve")));
            ((EditText) findViewById(R.id.campoMaxPassos)).setText(String.valueOf(r.optInt("max_passos")));
            ((TextView) findViewById(R.id.textoRegras)).setText(
                    "Saída de leve: z < " + r.optDouble("z_saida_leve")
                    + " | elevado: z >= " + r.optDouble("z_elevado")
                    + "\nJanelas para subir: " + r.optInt("seq_subida")
                    + " | para descer: " + r.optInt("seq_descida")
                    + "\nTempo mínimo entre mudanças: " + r.optInt("tempo_min_mudanca_min") + " min"
                    + "\nIntervalo entre avisos: " + r.optInt("cooldown_notif_min") + " min");
        });
    }

    private void salvarRegras() {
        String zTexto = ((EditText) findViewById(R.id.campoZLeve)).getText().toString().replace(',', '.');
        String pTexto = ((EditText) findViewById(R.id.campoMaxPassos)).getText().toString();
        final double zLeve;
        final int maxPassos;
        try {
            zLeve = Double.parseDouble(zTexto);
            maxPassos = Integer.parseInt(pTexto.trim());
        } catch (NumberFormatException e) {
            avisar("Valores inválidos.");
            return;
        }
        rodar(() -> {
            JSONObject regras = cliente().lerRegras();
            regras.put("z_leve", zLeve);
            regras.put("max_passos", maxPassos);
            return cliente().gravarRegras(regras);
        }, r -> {
            avisar("Regras salvas.");
            carregarRegras();
        });
    }

    // ---------- ações dos botões ----------

    private void salvarETestar() {
        config.salvarServidor(campoUrl.getText().toString(), campoToken.getText().toString());
        mostrar("Testando " + config.getUrlServidor() + " ...");
        executor.execute(() -> {
            String msg;
            try {
                JSONObject r = ClienteServidor.de(config).saude();
                msg = "Conexão OK. Servidor: " + r.optString("status")
                        + ", banco: " + r.optString("banco");
            } catch (ErroServidor e) {
                msg = e.paraUsuario() + "\n\nConfira: celular e notebook na mesma rede, "
                        + "endereço com :8000, servidor ligado com --host 0.0.0.0 e "
                        + "firewall do Windows liberado.";
            }
            mostrarDeFundo(msg);
        });
    }

    private void darConsentimento() {
        mostrar("Enviando consentimento...");
        executor.execute(() -> {
            String msg;
            try {
                JSONObject r = ClienteServidor.de(config).consentimento(true);
                msg = "Consentimento registrado em " + r.optString("consentimento_em");
            } catch (ErroServidor e) {
                msg = e.paraUsuario();
            }
            mostrarDeFundo(msg);
        });
    }

    /**
     * Janelas de 10 min que o servidor avaliou nas últimas 6 h: FC média, passos, escore z,
     * estado e, quando foi o caso, o motivo do descarte (ex.: MOVIMENTO). Mais recente primeiro.
     */
    private void verJanelas() {
        mostrar("Lendo as janelas avaliadas no servidor...");
        executor.execute(() -> {
            StringBuilder sb = new StringBuilder();
            try {
                Instant fim = Instant.now();
                JSONObject h = ClienteServidor.de(config).historico(fim.minus(Duration.ofHours(6)), fim);
                JSONArray av = h.optJSONArray("avaliacoes");
                int n = av == null ? 0 : av.length();
                int descartadas = 0;
                sb.append("JANELAS DAS ÚLTIMAS 6 H (").append(n).append(", mais recente primeiro)\n");
                sb.append("hora   FC média  passos   z      estado\n");
                for (int i = n - 1; i >= 0; i--) {
                    JSONObject a = av.optJSONObject(i);
                    Instant ini = ModoOffline.instante(a, "janela_inicio");
                    sb.append(ini == null ? "--:--" : hora(ini)).append("  ")
                            .append(String.format(java.util.Locale.ROOT, "%5.1f", a.optDouble("fc_media")))
                            .append(" bpm  ")
                            .append(String.format(java.util.Locale.ROOT, "%4d", a.optInt("passos")))
                            .append("   ");
                    if (a.optBoolean("descartada")) {
                        descartadas++;
                        sb.append("DESCARTADA: ").append(a.isNull("motivo_descarte") ? "?"
                                : a.optString("motivo_descarte"));
                    } else {
                        sb.append(a.isNull("z") ? "  -  "
                                        : String.format(java.util.Locale.ROOT, "%5.2f", a.optDouble("z")))
                                .append("  ").append(a.optString("estado"))
                                .append(a.optBoolean("mudou") ? "  ← mudou" : "");
                    }
                    sb.append("\n");
                }
                sb.append("\nDescartadas: ").append(descartadas)
                        .append(". z = (FC média − sua média) ÷ variação; LEVE a partir de z ≥ limiar das regras.");
            } catch (ErroServidor e) {
                sb.append("Não foi possível ler: ").append(e.paraUsuario());
            }
            String texto = sb.toString();
            runOnUiThread(() -> mostrar(texto));
        });
    }

    private void verDadosBrutos() {
        if (!leitor.temPermissoesDeLeitura()) {
            mostrar("Primeiro permita a leitura no Health Connect (Permissões).");
            return;
        }
        mostrar("Lendo o Health Connect...");
        executor.execute(() -> {
            StringBuilder sb = new StringBuilder();
            Instant fim = Instant.now();
            Instant inicio = fim.minus(Duration.ofHours(3));
            try {
                List<HeartRateRecord> fc = leitor.lerFrequencia(inicio, fim);
                sb.append("FREQUÊNCIA CARDÍACA (").append(fc.size()).append(" registros)\n");
                for (HeartRateRecord r : fc) {
                    for (HeartRateRecord.HeartRateSample s : r.getSamples()) {
                        sb.append("  ").append(hora(s.getTime())).append("  ")
                                .append(s.getBeatsPerMinute()).append(" bpm\n");
                    }
                }
                List<StepsRecord> passos = leitor.lerPassos(inicio, fim);
                passos.sort(Comparator.comparing(StepsRecord::getStartTime));
                sb.append("\nPASSOS (").append(passos.size()).append(" registros)\n");
                for (StepsRecord p : passos) {
                    sb.append("  ").append(hora(p.getStartTime())).append(" → ")
                            .append(hora(p.getEndTime())).append("  ")
                            .append(p.getCount()).append(" passos\n");
                }
                // Prévia: mesmo cálculo do envio, sem gravar a base de passos
                LeitorHealthConnect.Leitura l = leitor.lerParaEnvio(
                        inicio, fim, config.getUltimaAmostraEnviada(), config.getBasePassos());
                sb.append("\nAMOSTRAS QUE SERIAM ENVIADAS (").append(l.amostras.size())
                        .append(l.passos.usouProporcional ? ", passos proporcionais" : ", passos por diferença")
                        .append(")\n");
                for (Amostra a : l.amostras) {
                    boolean nova = l.passos.passosPorAmostra.containsKey(a.momento);
                    sb.append("  ").append(hora(a.momento)).append("  ").append(a.fcBpm)
                            .append(" bpm  ").append(nova ? a.passos + " passos" : "já enviada")
                            .append('\n');
                }
            } catch (Exception e) {
                sb.append("Falha ao ler: ").append(e.getClass().getSimpleName())
                        .append(": ").append(e.getMessage());
            }
            mostrarDeFundo(sb.toString());
        });
    }

    private void sincronizarAgora() {
        mostrar("Sincronizando...");
        executor.execute(() -> {
            String msg;
            try {
                Sincronizador.Resultado r = new Sincronizador(this).executar();
                msg = r.resumo;
            } catch (ErroServidor e) {
                msg = e.paraUsuario();
                config.setUltimoResumo(msg);
            } catch (Exception e) {
                msg = "Falha: " + e.getMessage();
                config.setUltimoResumo(msg);
            }
            mostrarDeFundo(msg);
        });
    }

    // ---------- textos ----------

    private String estadoGeral() {
        if (!leitor.disponivel()) {
            return "Health Connect indisponível (exige Android 14+).";
        }
        return "Servidor: " + (config.getUrlServidor().isEmpty() ? "não configurado"
                : config.getUrlServidor()) + "\n"
                + "Permissão FC: " + simNao(leitor.temPermissao(LeitorHealthConnect.PERM_FC)) + "\n"
                + "Permissão passos: " + simNao(leitor.temPermissao(LeitorHealthConnect.PERM_PASSOS))
                + "\n"
                + "Leitura em segundo plano: "
                + simNao(leitor.temPermissao(LeitorHealthConnect.PERM_SEGUNDO_PLANO)) + "\n"
                + "Sincronização automática: " + (config.isAutomatico() ? "ligada" : "desligada");
    }

    private String textoPermissoes(Map<String, Boolean> resultado) {
        return "Permissões após o pedido:\n" + estadoGeral()
                + (leitor.temPermissao(LeitorHealthConnect.PERM_SEGUNDO_PLANO) ? ""
                : "\n\nSem a leitura em segundo plano, a sincronização automática não "
                + "consegue ler o Health Connect com o app fechado.");
    }

    private static String simNao(boolean v) {
        return v ? "sim" : "NÃO";
    }

    private static String hora(Instant t) {
        return LocalTime.ofInstant(t, ZoneId.systemDefault()).format(HORA);
    }

    /** Abre a tela do Health Connect com as permissões deste app (Android 14+). */
    private void abrirPermissoesHealthConnect() {
        try {
            startActivity(new android.content.Intent(
                    android.health.connect.HealthConnectManager.ACTION_MANAGE_HEALTH_PERMISSIONS)
                    .putExtra(android.content.Intent.EXTRA_PACKAGE_NAME, getPackageName()));
        } catch (android.content.ActivityNotFoundException e) {
            avisar("Abra o Health Connect nas configurações do Android.");
        }
    }

    /** Mostra o resultado no topo da tela e rola até ele (antes ficava no fim e passava despercebido). */
    private void mostrar(String texto) {
        textoStatus.setText(texto);
        android.widget.ScrollView rolagem = findViewById(R.id.rolagem);
        rolagem.post(() -> rolagem.smoothScrollTo(0, 0));
    }

    private void mostrarDeFundo(String texto) {
        runOnUiThread(() -> mostrar(texto));
    }
}
