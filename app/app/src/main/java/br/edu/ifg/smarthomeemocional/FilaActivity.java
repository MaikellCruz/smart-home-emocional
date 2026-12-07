package br.edu.ifg.smarthomeemocional;

import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;

/**
 * "Aguardando envio" (etapa 10): o que o celular registrou sem servidor e que vai para o
 * servidor quando reconectar. "Tentar enviar agora" roda uma sincronização completa.
 */
public class FilaActivity extends TelaBase {

    private LinearLayout lista;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_fila);
        configurarBarra("Aguardando envio");
        lista = findViewById(R.id.listaFila);
        findViewById(R.id.botaoEnviarAgora).setOnClickListener(v -> enviar());
        mostrar();
    }

    private void mostrar() {
        JSONArray itens = FilaOffline.itens(this);
        lista.removeAllViews();
        LayoutInflater inflador = getLayoutInflater();
        if (itens.length() == 0) {
            View v = inflador.inflate(R.layout.item_momento, lista, false);
            ((TextView) v.findViewById(R.id.titulo)).setText("Nada guardado");
            ((TextView) v.findViewById(R.id.detalhe)).setText("Tudo o que aconteceu já está no servidor.");
            lista.addView(v);
        }
        for (int i = itens.length() - 1; i >= 0; i--) { // mais recentes primeiro
            JSONObject it = itens.optJSONObject(i);
            JSONObject d = it.optJSONObject("dados");
            String hora = MainActivity.hora(it.optString("momento"));
            String titulo;
            String detalhe;
            String cor = "NORMAL";
            switch (it.optString("tipo")) {
                case "EPISODIO":
                    cor = d == null ? "LEVE" : d.optString("estado", "LEVE");
                    titulo = ("ELEVADO".equals(cor) ? "Atenção" : "Atenção leve") + " às " + hora;
                    detalhe = "Avisado no celular" + (d != null && d.has("fc")
                            ? " · " + d.optInt("fc") + " bpm" : "");
                    break;
                case "AUTORRELATO":
                    boolean bem = d != null && "BEM".equals(d.optString("tipo"));
                    cor = bem ? "NORMAL" : "LEVE";
                    titulo = (bem ? "“Estou bem”" : "“Estou estressado”") + " às " + hora;
                    detalhe = "Seu relato";
                    break;
                default:
                    titulo = "Ação às " + hora;
                    detalhe = d == null ? "" : d.optString("acao");
            }
            View v = inflador.inflate(R.layout.item_momento, lista, false);
            v.findViewById(R.id.ponto).setBackgroundTintList(ColorStateList.valueOf(getColor(
                    "ELEVADO".equals(cor) ? R.color.elevado : "LEVE".equals(cor) ? R.color.leve
                            : R.color.normal)));
            ((TextView) v.findViewById(R.id.titulo)).setText(titulo);
            ((TextView) v.findViewById(R.id.detalhe)).setText(detalhe);
            ((TextView) v.findViewById(R.id.quando)).setText("guardado");
            lista.addView(v);
        }
        Instant desde = config.getUltimoEnvio();
        ((TextView) findViewById(R.id.textoFilaSaude)).setText(desde == null
                ? "Continuam no Health Connect e serão enviados quando o servidor responder."
                : "Continuam no Health Connect. As medições desde "
                + MainActivity.hora(ClienteServidor.iso(desde)) + " serão enviadas junto.");
        Instant contato = config.getUltimoContato();
        ((TextView) findViewById(R.id.textoFilaTentativa)).setText(contato == null ? ""
                : "Último contato com o servidor: " + MainActivity.hora(ClienteServidor.iso(contato)));
    }

    private void enviar() {
        int antes = FilaOffline.tamanho(this);
        findViewById(R.id.botaoEnviarAgora).setEnabled(false);
        Reconexao.liberar(); // procura o servidor na rede já, sem esperar
        rodar(() -> new Sincronizador(this).executar(), r -> {
            findViewById(R.id.botaoEnviarAgora).setEnabled(true);
            if (r.offline) {
                avisar("O servidor ainda não respondeu. Tudo continua guardado.");
                mostrar();
                return;
            }
            Linhas.caixa(findViewById(R.id.okFila), "Servidor reencontrado",
                    (antes == 0 ? "Nada a enviar" : antes == 1 ? "1 item enviado" : antes + " itens enviados")
                            + (r.recebidas > 0 ? " e " + r.recebidas + " medições" : ""), true);
            ((TextView) findViewById(R.id.textoFilaIntro)).setText(
                    "A casa não reage a momentos que já passaram: o servidor só registra. "
                            + "Se você ainda estiver em atenção agora, ele age normalmente.");
            mostrar();
        });
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        findViewById(R.id.botaoEnviarAgora).setEnabled(true);
    }
}
