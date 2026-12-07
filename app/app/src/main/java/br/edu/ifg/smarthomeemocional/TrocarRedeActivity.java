package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Roteiro para trocar de rede (etapa 10), ex.: usar o roteamento do celular na apresentação.
 * App e servidor se reencontram sozinhos; luminária, ar e Alexa guardam o nome e a senha do
 * Wi-Fi, por isso a rede nova deve repetir os da rede de casa.
 */
public class TrocarRedeActivity extends TelaBase {

    private static final String[][] PASSOS = {
            {"Use o mesmo nome e senha", "Dê ao roteamento do celular o mesmo nome e senha do "
                    + "Wi-Fi de casa. Assim os aparelhos entram sozinhos."},
            {"Banda de 2,4 GHz", "A luminária só conecta em 2,4 GHz. No roteamento, ative a "
                    + "opção de compatibilidade (ou 2,4 GHz)."},
            {"Desligue o roteador de casa", "Senão os aparelhos continuam nele."},
            {"Ligue o notebook e o Home Assistant", "Na rede nova. O servidor reencontra o "
                    + "Home Assistant sozinho em até 1 minuto."},
            {"Abra o app", "Ele reconecta e testa a casa."},
    };

    private TextView textoTeste;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_trocar_rede);
        configurarBarra("Trocar de rede");
        LinearLayout lista = findViewById(R.id.listaPassosRede);
        float d = getResources().getDisplayMetrics().density;
        for (int i = 0; i < PASSOS.length; i++) {
            TextView t = new TextView(this, null, 0, R.style.Texto_Item);
            t.setText((i + 1) + ". " + PASSOS[i][0]);
            t.setTextSize(14);
            TextView s = new TextView(this, null, 0, R.style.Texto_Legenda);
            s.setText(PASSOS[i][1]);
            s.setPadding((int) (18 * d), (int) (2 * d), 0, (int) (12 * d));
            lista.addView(t);
            lista.addView(s);
        }
        textoTeste = findViewById(R.id.textoTesteRede);
        findViewById(R.id.botaoTestarCasa).setOnClickListener(v -> testar());
    }

    private void testar() {
        textoTeste.setText("");
        textoTeste.setVisibility(View.VISIBLE);
        findViewById(R.id.botaoTestarCasa).setEnabled(false);
        rodar(() -> TesteRede.rodar(config, l -> runOnUiThread(() -> textoTeste.append(
                (textoTeste.length() > 0 ? "\n" : "") + l))), tudo -> {
            findViewById(R.id.botaoTestarCasa).setEnabled(true);
            avisar(tudo ? "Pronto! A casa toda respondeu na rede nova."
                    : "Algo não respondeu: veja a lista.");
        });
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        findViewById(R.id.botaoTestarCasa).setEnabled(true);
    }
}
