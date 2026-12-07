package br.edu.ifg.smarthomeemocional;

import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.RadioGroup;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Histórico (GET /v1/historico): gráfico da FC com o padrão pessoal, tempo em cada estado e
 * "Momentos de atenção" (episódios e autorrelatos) em linguagem simples.
 * Durações e erros de cada ação ficam fora desta tela (são dados técnicos).
 */
public class HistoricoActivity extends TelaBase {

    private static final DateTimeFormatter HH_MM = DateTimeFormatter.ofPattern("HH:mm");
    private static final DateTimeFormatter DIA = DateTimeFormatter.ofPattern("dd/MM");

    private GraficoFcView grafico;
    private RadioGroup grupoPeriodo;
    private LinearLayout listaMomentos;

    /** Resultado de uma carga: histórico + padrão + regras (para a faixa de atenção). */
    private static class Dados {
        JSONObject historico;
        JSONObject base;
        JSONObject regras;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_historico);
        configurarBarra("Histórico");
        configurarNavegacao(R.id.nav_historico);
        grafico = findViewById(R.id.grafico);
        grupoPeriodo = findViewById(R.id.grupoPeriodo);
        listaMomentos = findViewById(R.id.listaMomentos);
        grupoPeriodo.setOnCheckedChangeListener((g, id) -> carregar());
        findViewById(R.id.cartaoResumo).setOnClickListener(v -> abrir(ResumoActivity.class));
    }

    @Override
    protected void onResume() {
        super.onResume();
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
        if (config.getUrlServidor().isEmpty()) {
            return;
        }
        Instant fim = Instant.now();
        Instant inicio = fim.minus(periodo());
        rodar(() -> {
            Dados d = new Dados();
            ClienteServidor c = cliente();
            d.historico = c.historico(inicio, fim);
            d.base = c.linhaDeBase();
            d.regras = c.lerRegras();
            return d;
        }, this::mostrar);
    }

    private void mostrar(Dados d) {
        JSONObject h = d.historico;
        // ----- gráfico -----
        List<GraficoFcView.Ponto> pontos = new ArrayList<>();
        int normal = 0;
        int leve = 0;
        int elevado = 0;
        JSONArray avaliacoes = h.optJSONArray("avaliacoes");
        for (int i = 0; avaliacoes != null && i < avaliacoes.length(); i++) {
            JSONObject a = avaliacoes.optJSONObject(i);
            String estado = a.optString("estado");
            boolean desc = a.optBoolean("descartada");
            pontos.add(new GraficoFcView.Ponto(instante(a.optString("janela_inicio")),
                    a.optDouble("fc_media"), estado, desc));
            if (!desc) {
                if ("LEVE".equals(estado)) {
                    leve++;
                } else if ("ELEVADO".equals(estado)) {
                    elevado++;
                } else {
                    normal++;
                }
            }
        }
        Double padrao = null;
        Double inicioAtencao = null;
        if (d.base != null && d.base.optBoolean("calibrado")) {
            padrao = d.base.optDouble("mu");
            // mesmo cálculo do servidor: z = (FC − μ) / max(σ, 3)
            double sigma = Math.max(d.base.optDouble("sigma"), 3.0);
            inicioAtencao = padrao + d.regras.optDouble("z_leve", 1.5) * sigma;
        }
        grafico.definir(pontos, padrao, inicioAtencao);

        int total = normal + leve + elevado;
        ((TextView) findViewById(R.id.pctNormal)).setText(pct(normal, total));
        ((TextView) findViewById(R.id.pctLeve)).setText(pct(leve, total));
        ((TextView) findViewById(R.id.pctElevado)).setText(pct(elevado, total));

        // ----- momentos -----
        List<Object[]> momentos = new ArrayList<>(); // {instante, estado, título, detalhe, quando}
        JSONArray episodios = h.optJSONArray("episodios");
        for (int i = 0; episodios != null && i < episodios.length(); i++) {
            JSONObject e = episodios.optJSONObject(i);
            String max = e.optString("estado_max");
            Instant ini = instante(e.optString("inicio"));
            String quando = e.isNull("fim") ? quando(ini) + "\nagora"
                    : quando(ini) + "\n" + hhmm(instante(e.optString("fim")));
            momentos.add(new Object[]{ini, max,
                    "ELEVADO".equals(max) ? "Batimentos bem acima do habitual"
                            : "Batimentos um pouco acima do habitual",
                    oQueACasaFez(e.optJSONArray("acoes")), quando});
        }
        JSONArray relatos = h.optJSONArray("autorrelatos");
        for (int i = 0; relatos != null && i < relatos.length(); i++) {
            JSONObject r = relatos.optJSONObject(i);
            Instant t = instante(r.optString("momento"));
            boolean bem = "BEM".equals(r.optString("tipo"));
            momentos.add(new Object[]{t, bem ? "NORMAL" : "LEVE",
                    bem ? "Você disse que estava bem" : "Você disse que estava estressado",
                    bem ? "Avisos e ajustes pausados por 30 min" : "A casa passou a ajudar",
                    quando(t)});
        }
        // etapa 10: o que o celular registrou sozinho, sem servidor
        JSONArray doCelular = h.optJSONArray("do_celular");
        for (int i = 0; doCelular != null && i < doCelular.length(); i++) {
            JSONObject it = doCelular.optJSONObject(i);
            if (!"EPISODIO".equals(it.optString("tipo"))) {
                continue;
            }
            JSONObject dados = it.optJSONObject("dados");
            String est = dados == null ? "LEVE" : dados.optString("estado", "LEVE");
            Instant t = instante(it.optString("momento"));
            momentos.add(new Object[]{t, est,
                    "ELEVADO".equals(est) ? "Batimentos bem acima do habitual"
                            : "Batimentos um pouco acima do habitual",
                    "Avisado no celular (sem conexão com a casa)", quando(t)});
        }
        momentos.sort((a, b) -> ((Instant) b[0]).compareTo((Instant) a[0]));

        listaMomentos.removeAllViews();
        LayoutInflater inflador = getLayoutInflater();
        if (momentos.isEmpty()) {
            View v = inflador.inflate(R.layout.item_momento, listaMomentos, false);
            ((TextView) v.findViewById(R.id.titulo)).setText("Nenhum momento de atenção");
            ((TextView) v.findViewById(R.id.detalhe)).setText("Tudo tranquilo neste período.");
            listaMomentos.addView(v);
            return;
        }
        for (Object[] m : momentos) {
            View v = inflador.inflate(R.layout.item_momento, listaMomentos, false);
            v.findViewById(R.id.ponto).setBackgroundTintList(
                    ColorStateList.valueOf(getColor(corDoEstado((String) m[1]))));
            ((TextView) v.findViewById(R.id.titulo)).setText((String) m[2]);
            ((TextView) v.findViewById(R.id.detalhe)).setText((String) m[3]);
            ((TextView) v.findViewById(R.id.quando)).setText((String) m[4]);
            listaMomentos.addView(v);
        }
    }

    /** Ex.: "Luz suavizada e ar ajustado". Só ações que deram certo; restaurações não contam. */
    private static String oQueACasaFez(JSONArray acoes) {
        Set<String> feitos = new LinkedHashSet<>();
        for (int k = 0; acoes != null && k < acoes.length(); k++) {
            JSONObject a = acoes.optJSONObject(k);
            if (a.optBoolean("restauracao") || !a.optBoolean("sucesso")) {
                continue;
            }
            switch (a.optString("tipo")) {
                case "LUZ":
                    feitos.add("luz suavizada");
                    break;
                case "AR":
                    feitos.add("ar ajustado");
                    break;
                case "VOZ":
                    feitos.add("mensagem da Alexa");
                    break;
                default:
                    break;
            }
        }
        if (feitos.isEmpty()) {
            return "Só aviso no celular";
        }
        String texto = String.join(", ", feitos);
        int ultima = texto.lastIndexOf(", ");
        if (ultima >= 0) {
            texto = texto.substring(0, ultima) + " e " + texto.substring(ultima + 2);
        }
        return Character.toUpperCase(texto.charAt(0)) + texto.substring(1);
    }

    private static int corDoEstado(String estado) {
        return "ELEVADO".equals(estado) ? R.color.elevado
                : "LEVE".equals(estado) ? R.color.leve : R.color.primaria;
    }

    private static String pct(int parte, int total) {
        return total == 0 ? "—" : String.format(Locale.ROOT, "%d%%", Math.round(100.0 * parte / total));
    }

    /** "14:20" se for hoje; "05/12" + hora se for outro dia. */
    private static String quando(Instant t) {
        ZonedDateTime z = t.atZone(ZoneId.systemDefault());
        return z.toLocalDate().equals(LocalDate.now()) ? z.format(HH_MM)
                : z.format(DIA) + " " + z.format(HH_MM);
    }

    private static String hhmm(Instant t) {
        return t.atZone(ZoneId.systemDefault()).format(HH_MM);
    }

    private static Instant instante(String iso) {
        return OffsetDateTime.parse(iso).toInstant();
    }
}
