package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.TextStyle;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Resumo da semana: tempo tranquilo, dia a dia, padrões e como a casa ajudou. */
public class ResumoActivity extends TelaBase {

    private static final Locale PT = new Locale("pt", "BR");

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_resumo);
        configurarBarra("Resumo da semana");
        if (config.getUrlServidor().isEmpty()) {
            return;
        }
        ZoneId fuso = ZoneId.systemDefault();
        LocalDate hoje = LocalDate.now(fuso);
        Instant inicio = hoje.minusDays(6).atStartOfDay(fuso).toInstant();
        rodar(() -> cliente().historico(inicio, Instant.now()), h -> mostrar(h, hoje, fuso));
    }

    private void mostrar(JSONObject h, LocalDate hoje, ZoneId fuso) {
        List<ResumoSemana.Janela> janelas = new ArrayList<>();
        JSONArray av = h.optJSONArray("avaliacoes");
        for (int i = 0; av != null && i < av.length(); i++) {
            JSONObject a = av.optJSONObject(i);
            janelas.add(new ResumoSemana.Janela(instante(a.optString("janela_inicio")),
                    a.optString("estado"), a.optBoolean("descartada")));
        }
        List<ResumoSemana.Episodio> eps = new ArrayList<>();
        JSONArray ep = h.optJSONArray("episodios");
        for (int i = 0; ep != null && i < ep.length(); i++) {
            JSONObject e = ep.optJSONObject(i);
            boolean comAjuste = false;
            JSONArray acoes = e.optJSONArray("acoes");
            for (int k = 0; acoes != null && k < acoes.length(); k++) {
                JSONObject a = acoes.optJSONObject(k);
                comAjuste |= a.optBoolean("sucesso") && !a.optBoolean("restauracao");
            }
            eps.add(new ResumoSemana.Episodio(instante(e.optString("inicio")),
                    e.isNull("fim") ? null : instante(e.optString("fim")), comAjuste,
                    e.isNull("ajudou") ? null : e.optBoolean("ajudou")));
        }
        List<String> relatos = new ArrayList<>();
        JSONArray rel = h.optJSONArray("autorrelatos");
        for (int i = 0; rel != null && i < rel.length(); i++) {
            relatos.add(rel.optJSONObject(i).optString("tipo"));
        }
        ResumoSemana r = ResumoSemana.calcular(janelas, eps, relatos, hoje, fuso);

        // destaque
        ((TextView) findViewById(R.id.textoDestaque)).setText(
                ResumoSemana.pct(r.normal, r.janelasValidas));
        ((TextView) findViewById(R.id.textoDestaqueLegenda)).setText(r.janelasValidas == 0
                ? "Ainda não há medições avaliadas nesta semana."
                : String.format(PT, "do tempo dentro do seu padrão, em %.0f h medidas. "
                        + "Atenção leve: %s · atenção: %s.", r.horasMedidas(),
                ResumoSemana.pct(r.leve, r.janelasValidas),
                ResumoSemana.pct(r.elevado, r.janelasValidas)));

        // dia a dia
        LinearLayout dias = findViewById(R.id.listaDias);
        dias.removeAllViews();
        for (ResumoSemana.Dia d : r.dias) {
            View v = getLayoutInflater().inflate(R.layout.item_dia, dias, false);
            String nome = d.data.equals(hoje) ? "Hoje"
                    : d.data.getDayOfWeek().getDisplayName(TextStyle.SHORT, PT).replace(".", "");
            ((TextView) v.findViewById(R.id.dia)).setText(capitalizar(nome));
            double f = d.fracaoAtencao();
            pesar(v.findViewById(R.id.barra), (float) Math.max(0, f));
            pesar(v.findViewById(R.id.resto), (float) (1 - Math.max(0, f)));
            ((TextView) v.findViewById(R.id.valor)).setText(f < 0 ? "sem dados"
                    : ResumoSemana.pct(d.atencao, d.janelas));
            dias.addView(v);
        }
        TextView legenda = new TextView(this);
        legenda.setText("Barra: parte do tempo medido em atenção (leve ou não).");
        legenda.setTextColor(getColor(R.color.suave));
        legenda.setTextSize(12);
        dias.addView(legenda);

        // padrões
        LinearLayout padroes = findViewById(R.id.listaPadroes);
        padroes.removeAllViews();
        if (r.periodoMaisAtencao >= 0) {
            linha(padroes, "●", "Os momentos de atenção apareceram mais "
                    + ResumoSemana.PERIODOS[r.periodoMaisAtencao] + ".");
        } else {
            linha(padroes, "●", "Nenhum momento de atenção nesta semana.");
        }
        linha(padroes, String.valueOf(r.relatosEstressado),
                r.relatosEstressado == 1 ? "vez você disse que estava estressado."
                        : "vezes você disse que estava estressado.");
        linha(padroes, String.valueOf(r.relatosBem),
                r.relatosBem == 1 ? "vez você disse que estava bem."
                        : "vezes você disse que estava bem.");

        // a casa
        LinearLayout casa = findViewById(R.id.listaCasa);
        casa.removeAllViews();
        linha(casa, String.valueOf(r.episodiosComAjuste), r.episodiosComAjuste == 1
                ? "vez a casa ajustou o ambiente." : "vezes a casa ajustou o ambiente.");
        if (r.medianaMinutosAteNormal >= 0) {
            linha(casa, r.medianaMinutosAteNormal + " min",
                    "é o tempo típico (mediana) até seus batimentos voltarem ao padrão.");
        }
        int respostas = r.ajudouSim + r.ajudouNao;
        linha(casa, respostas == 0 ? "—" : r.ajudouSim + "/" + respostas, respostas == 0
                ? "Você ainda não respondeu se os ajustes ajudaram."
                : "das suas respostas disseram que os ajustes ajudaram.");
    }

    private void linha(LinearLayout lista, String numero, String texto) {
        View v = getLayoutInflater().inflate(R.layout.item_texto, lista, false);
        ((TextView) v.findViewById(R.id.numero)).setText(numero);
        ((TextView) v.findViewById(R.id.texto)).setText(texto);
        lista.addView(v);
    }

    private static void pesar(View v, float peso) {
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) v.getLayoutParams();
        lp.weight = peso;
        v.setLayoutParams(lp);
    }

    private static String capitalizar(String s) {
        return s.isEmpty() ? s : Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }

    private static Instant instante(String iso) {
        return OffsetDateTime.parse(iso).toInstant();
    }
}
