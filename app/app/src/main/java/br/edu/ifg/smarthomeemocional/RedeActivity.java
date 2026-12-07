package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.os.Bundle;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

/** Ajustes › Rede e acesso (etapa 10): como o app chega ao servidor e se a casa responde. */
public class RedeActivity extends TelaBase {

    private LinearLayout listaServidor;
    private LinearLayout listaCasa;
    private TextView textoTeste;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_rede);
        configurarBarra("Rede e acesso");
        listaServidor = findViewById(R.id.listaServidorRede);
        listaCasa = findViewById(R.id.listaCasaRede);
        textoTeste = findViewById(R.id.textoTesteRede);
        findViewById(R.id.botaoTrocarRede).setOnClickListener(v -> abrir(TrocarRedeActivity.class));
        findViewById(R.id.botaoTestarCasa).setOnClickListener(v -> testar());
        findViewById(R.id.botaoConectarOutro).setOnClickListener(v ->
                startActivity(new Intent(this, AssistenteActivity.class)));
    }

    @Override
    protected void onResume() {
        super.onResume();
        carregar();
    }

    private void carregar() {
        rodar(() -> cliente().situacaoCasa(), this::mostrar, erro -> {
            listaServidor.removeAllViews();
            listaCasa.removeAllViews();
            Linhas.caixa(findViewById(R.id.caixaRede), "Sem conexão com o servidor",
                    erro.semConexao() ? "O celular está cuidando sozinho até reconectar."
                            : erro.paraUsuario(), false);
            Linhas.status(listaServidor, R.drawable.ic_wifi, "Na mesma rede",
                    nomeServidor() + " · " + TesteRede.semHttp(config.getUrlServidor()),
                    "sem resposta", Linhas.Tom.RUIM);
        });
    }

    private String nomeServidor() {
        String n = config.getNomeServidor();
        return n.isEmpty() ? "Servidor" : n;
    }

    private void mostrar(JSONObject s) {
        String nome = s.optString("servidor_nome", nomeServidor());
        Linhas.caixa(findViewById(R.id.caixaRede), "Conectado ao servidor",
                "Pela rede local · " + nome, true);
        listaServidor.removeAllViews();
        Linhas.status(listaServidor, R.drawable.ic_wifi, "Na mesma rede",
                nome + " · " + TesteRede.semHttp(config.getUrlServidor()), "em uso", Linhas.Tom.OK);
        listaCasa.removeAllViews();
        boolean haOk = s.optBoolean("ha_ok");
        Linhas.status(listaCasa, R.drawable.ic_casa, "Home Assistant",
                s.optBoolean("ha_configurado") ? s.optString("ha_url").replace("http://", "")
                        : "Não configurado",
                haOk ? "ok" : "sem resposta", haOk ? Linhas.Tom.OK : Linhas.Tom.RUIM);
        JSONArray aparelhos = s.optJSONArray("aparelhos");
        for (int i = 0; aparelhos != null && i < aparelhos.length(); i++) {
            JSONObject a = aparelhos.optJSONObject(i);
            boolean ok = a.optBoolean("ok");
            Linhas.status(listaCasa, "AR".equals(a.optString("tipo")) ? R.drawable.ic_ar
                            : "LUZ".equals(a.optString("tipo")) ? R.drawable.ic_luz : R.drawable.ic_sino,
                    a.optString("nome"), ok ? "Respondendo pelo Home Assistant" : a.optString("detalhe"),
                    ok ? "ok" : "sem resposta", ok ? Linhas.Tom.OK : Linhas.Tom.RUIM);
        }
    }

    private void testar() {
        textoTeste.setText("");
        textoTeste.setVisibility(android.view.View.VISIBLE);
        rodar(() -> TesteRede.rodar(config, l -> runOnUiThread(() -> textoTeste.append(
                (textoTeste.length() > 0 ? "\n" : "") + l))), tudo -> {
            avisar(tudo ? "A casa toda respondeu." : "Algo não respondeu: veja a lista.");
            carregar();
        });
    }
}
