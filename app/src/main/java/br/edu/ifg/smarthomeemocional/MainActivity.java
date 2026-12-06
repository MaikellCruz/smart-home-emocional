package br.edu.ifg.smarthomeemocional;

import android.Manifest;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.view.View;
import android.widget.Switch;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;

/**
 * Painel inicial: estado atual, última FC, autorrelato, pausa, "Desfazer" e navegação.
 * Na primeira abertura sem servidor configurado, leva direto às Configurações.
 */
public class MainActivity extends TelaBase {

    private static final DateTimeFormatter HORA = DateTimeFormatter.ofPattern("HH:mm");

    private TextView textoEstado;
    private TextView textoExplicacao;
    private TextView textoUltimaFc;
    private TextView textoAvisos;
    private TextView textoSincronizacao;
    private View cartaoEstado;
    private View botaoDesfazer;
    private View painelDemo;
    private Switch chavePausar;
    private boolean atualizandoChave;

    private ActivityResultLauncher<String> pedirNotificacoes;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_main);
        Notificador.criarCanais(this);

        textoEstado = findViewById(R.id.textoEstado);
        textoExplicacao = findViewById(R.id.textoExplicacao);
        textoUltimaFc = findViewById(R.id.textoUltimaFc);
        textoAvisos = findViewById(R.id.textoAvisos);
        textoSincronizacao = findViewById(R.id.textoSincronizacao);
        cartaoEstado = findViewById(R.id.cartaoEstado);
        botaoDesfazer = findViewById(R.id.botaoDesfazer);
        painelDemo = findViewById(R.id.painelDemo);
        chavePausar = findViewById(R.id.chavePausar);

        pedirNotificacoes = registerForActivityResult(
                new ActivityResultContracts.RequestPermission(), concedida -> {
                    if (!concedida) {
                        avisar("Sem permissão de notificação, os avisos não aparecem.");
                    }
                });
        if (!Notificador.podeNotificar(this)) {
            pedirNotificacoes.launch(Manifest.permission.POST_NOTIFICATIONS);
        }

        findViewById(R.id.botaoBem).setOnClickListener(v -> autorrelato("BEM"));
        findViewById(R.id.botaoEstressado).setOnClickListener(v -> autorrelato("ESTRESSADO"));
        botaoDesfazer.setOnClickListener(v -> desfazer());
        findViewById(R.id.botaoSincronizar).setOnClickListener(v -> sincronizar());
        chavePausar.setOnCheckedChangeListener((b, ligado) -> {
            if (!atualizandoChave) {
                pausar(ligado);
            }
        });

        findViewById(R.id.botaoPlayer).setOnClickListener(v -> abrir(PlayerActivity.class));
        findViewById(R.id.botaoHistorico).setOnClickListener(v -> abrir(HistoricoActivity.class));
        findViewById(R.id.botaoCalibracao).setOnClickListener(v -> abrir(CalibracaoActivity.class));
        findViewById(R.id.botaoPreferencias).setOnClickListener(v -> abrir(PreferenciasActivity.class));
        findViewById(R.id.botaoConfiguracoes).setOnClickListener(v -> abrir(ConfiguracoesActivity.class));

        findViewById(R.id.botaoDemoNormal).setOnClickListener(v -> demo("NORMAL"));
        findViewById(R.id.botaoDemoLeve).setOnClickListener(v -> demo("LEVE"));
        findViewById(R.id.botaoDemoElevado).setOnClickListener(v -> demo("ELEVADO"));

        if (config.getUrlServidor().isEmpty()) {
            abrir(ConfiguracoesActivity.class);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        textoSincronizacao.setText(config.getUltimoResumo());
        atualizar();
    }

    private void abrir(Class<?> tela) {
        startActivity(new Intent(this, tela));
    }

    // ---------- painel ----------

    private void atualizar() {
        if (config.getUrlServidor().isEmpty()) {
            textoEstado.setText("Configure o servidor");
            textoExplicacao.setText("Toque em \"Configurações e diagnóstico\".");
            return;
        }
        rodar(() -> cliente().estado(), this::mostrarEstado);
    }

    private void mostrarEstado(JSONObject e) {
        String estado = e.optString("estado", "NORMAL");
        switch (estado) {
            case "LEVE":
                textoEstado.setText("Atenção leve");
                textoExplicacao.setText("Sua frequência cardíaca está acima do seu padrão.");
                cartaoEstado.setBackgroundColor(Color.parseColor("#55FFB300"));
                break;
            case "ELEVADO":
                textoEstado.setText("Atenção elevada");
                textoExplicacao.setText("Sua frequência cardíaca está bem acima do seu padrão. "
                        + "Que tal uma pausa?");
                cartaoEstado.setBackgroundColor(Color.parseColor("#55E53935"));
                break;
            default:
                textoEstado.setText("Normal");
                textoExplicacao.setText("Sua frequência cardíaca está dentro do seu padrão.");
                cartaoEstado.setBackgroundColor(Color.parseColor("#3343A047"));
        }

        JSONObject ultima = e.optJSONObject("ultima_amostra");
        if (ultima != null) {
            textoUltimaFc.setText("Última medição: " + ultima.optInt("fc_bpm") + " bpm às "
                    + hora(ultima.optString("momento")) + " (recebida às "
                    + hora(ultima.optString("recebido_em")) + ")");
        } else {
            textoUltimaFc.setText("Nenhuma medição recebida ainda.");
        }

        StringBuilder avisos = new StringBuilder();
        if (!e.optBoolean("consentimento")) {
            avisos.append("• Consentimento pendente (Configurações).\n");
        }
        if (!e.optBoolean("calibrado")) {
            avisos.append("• Calibração pendente: o estado não é avaliado até calibrar.\n");
        }
        if (!e.isNull("acoes_suspensas_ate")) {
            avisos.append("• Avisos e ajustes pausados até ")
                    .append(hora(e.optString("acoes_suspensas_ate"))).append(" (\"Estou bem\").\n");
        }
        if (e.optBoolean("episodio_em_andamento")) {
            avisos.append("• O ambiente foi ajustado pelo sistema.\n");
        }
        textoAvisos.setText(avisos.toString().trim());
        textoAvisos.setVisibility(avisos.length() == 0 ? View.GONE : View.VISIBLE);

        botaoDesfazer.setVisibility(e.optBoolean("episodio_em_andamento") ? View.VISIBLE : View.GONE);
        painelDemo.setVisibility(e.optBoolean("modo_demonstracao") ? View.VISIBLE : View.GONE);
        atualizandoChave = true;
        chavePausar.setChecked(e.optBoolean("pausado"));
        atualizandoChave = false;
    }

    // ---------- ações ----------

    private void autorrelato(String tipo) {
        rodar(() -> cliente().autorrelato(tipo), r -> {
            avisar("BEM".equals(tipo)
                    ? "Registrado. Avisos e ajustes pausados por 30 min."
                    : "Registrado. Estado: " + r.optString("estado") + resumoAcoes(r.optJSONArray("acoes")));
            atualizar();
        });
    }

    private void desfazer() {
        rodar(() -> cliente().desfazerAmbiente(), r -> {
            avisar(r.optBoolean("restaurado") ? "Ambiente restaurado."
                    : "Restauração parcial:" + resumoAcoes(r.optJSONArray("resultados")));
            atualizar();
        });
    }

    private void pausar(boolean pausado) {
        rodar(() -> {
            JSONObject prefs = cliente().lerPreferencias();
            prefs.put("pausado", pausado);
            return cliente().gravarPreferencias(prefs);
        }, r -> avisar(pausado ? "Automações pausadas." : "Automações retomadas."));
    }

    private void sincronizar() {
        textoSincronizacao.setText("Sincronizando...");
        rodar(() -> new Sincronizador(this).executar(), r -> {
            textoSincronizacao.setText(r.resumo);
            atualizar();
        });
    }

    private void demo(String estado) {
        rodar(() -> cliente().demoEstado(estado), r -> {
            Notificador.mostrarSeHouver(this, r);
            avisar("Demonstração: " + r.optString("estado") + resumoAcoes(r.optJSONArray("acoes")));
            atualizar();
        });
    }

    // ---------- textos ----------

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
