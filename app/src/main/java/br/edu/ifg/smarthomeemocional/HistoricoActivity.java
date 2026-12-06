package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.widget.RadioGroup;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Histórico (GET /v1/historico): gráfico, resumo, episódios com ações e autorrelatos. */
public class HistoricoActivity extends TelaBase {

    private static final DateTimeFormatter DATA_HORA = DateTimeFormatter.ofPattern("dd/MM HH:mm");

    private GraficoFcView grafico;
    private TextView textoResumo;
    private TextView textoEpisodios;
    private TextView textoAutorrelatos;
    private RadioGroup grupoPeriodo;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_historico);
        grafico = findViewById(R.id.grafico);
        textoResumo = findViewById(R.id.textoResumo);
        textoEpisodios = findViewById(R.id.textoEpisodios);
        textoAutorrelatos = findViewById(R.id.textoAutorrelatos);
        grupoPeriodo = findViewById(R.id.grupoPeriodo);
        grupoPeriodo.setOnCheckedChangeListener((g, id) -> carregar());
        carregar();
    }

    private Duration periodo() {
        int id = grupoPeriodo.getCheckedRadioButtonId();
        if (id == R.id.periodo6h) {
            return Duration.ofHours(6);
        }
        if (id == R.id.periodo7d) {
            return Duration.ofDays(7);
        }
        return Duration.ofHours(24);
    }

    private void carregar() {
        Instant fim = Instant.now();
        Instant inicio = fim.minus(periodo());
        textoResumo.setText("Carregando...");
        rodar(() -> cliente().historico(inicio, fim), this::mostrar);
    }

    private void mostrar(JSONObject h) {
        JSONArray avaliacoes = h.optJSONArray("avaliacoes");
        List<GraficoFcView.Ponto> pontos = new ArrayList<>();
        int normal = 0;
        int leve = 0;
        int elevado = 0;
        int descartadas = 0;
        if (avaliacoes != null) {
            for (int i = 0; i < avaliacoes.length(); i++) {
                JSONObject a = avaliacoes.optJSONObject(i);
                String estado = a.optString("estado");
                boolean desc = a.optBoolean("descartada");
                pontos.add(new GraficoFcView.Ponto(instante(a.optString("janela_inicio")),
                        a.optDouble("fc_media"), estado, desc));
                if (desc) {
                    descartadas++;
                } else if ("LEVE".equals(estado)) {
                    leve++;
                } else if ("ELEVADO".equals(estado)) {
                    elevado++;
                } else {
                    normal++;
                }
            }
        }
        grafico.definirPontos(pontos);
        textoResumo.setText(String.format(Locale.ROOT,
                "%d janelas: %d normal, %d leve, %d elevado, %d descartadas",
                pontos.size(), normal, leve, elevado, descartadas));

        StringBuilder eps = new StringBuilder();
        JSONArray episodios = h.optJSONArray("episodios");
        if (episodios == null || episodios.length() == 0) {
            eps.append("Nenhum ajuste no período.");
        } else {
            for (int i = 0; i < episodios.length(); i++) {
                JSONObject e = episodios.optJSONObject(i);
                eps.append(dataHora(e.optString("inicio"))).append(" → ")
                        .append(e.isNull("fim") ? "em andamento" : dataHora(e.optString("fim")))
                        .append("  (máx.: ").append(e.optString("estado_max")).append(")\n");
                JSONArray acoes = e.optJSONArray("acoes");
                for (int k = 0; acoes != null && k < acoes.length(); k++) {
                    JSONObject a = acoes.optJSONObject(k);
                    eps.append("   ").append(a.optBoolean("restauracao") ? "restaurar " : "")
                            .append(a.optString("tipo")).append(": ")
                            .append(a.optBoolean("sucesso") ? "ok" : "falhou")
                            .append(String.format(Locale.ROOT, " (%.1f s)", a.optDouble("duracao_s")));
                    if (!a.isNull("erro")) {
                        eps.append(" — ").append(a.optString("erro"));
                    }
                    eps.append('\n');
                }
            }
        }
        textoEpisodios.setText(eps.toString().trim());

        StringBuilder rel = new StringBuilder();
        JSONArray relatos = h.optJSONArray("autorrelatos");
        if (relatos == null || relatos.length() == 0) {
            rel.append("Nenhum autorrelato no período.");
        } else {
            for (int i = 0; i < relatos.length(); i++) {
                JSONObject r = relatos.optJSONObject(i);
                rel.append(dataHora(r.optString("momento"))).append("  ")
                        .append("BEM".equals(r.optString("tipo")) ? "Estou bem" : "Estou estressado")
                        .append('\n');
            }
        }
        textoAutorrelatos.setText(rel.toString().trim());
    }

    private static Instant instante(String iso) {
        return OffsetDateTime.parse(iso).toInstant();
    }

    private static String dataHora(String iso) {
        try {
            return OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault())
                    .format(DATA_HORA);
        } catch (Exception e) {
            return "?";
        }
    }
}
