package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

/**
 * Política de privacidade mostrada quando o usuário toca no link da tela de permissões
 * do Health Connect. O Android 14+ exige esta tela para conceder permissões de saúde.
 */
public class PoliticaPrivacidadeActivity extends AppCompatActivity {

    private static final String TEXTO =
            "Política de privacidade — Smart Home Emocional (protótipo de TCC, IFG Jataí)\n\n"
            + "Quais dados são lidos: somente frequência cardíaca e passos registrados pelo "
            + "seu relógio no Health Connect. Nenhum outro dado de saúde é acessado.\n\n"
            + "Para que servem: estimar, por regras simples, se sua frequência cardíaca está "
            + "acima do seu padrão pessoal e, se você permitir, ajustar luz, ar-condicionado "
            + "e avisos na sua casa.\n\n"
            + "Onde ficam: em um servidor na sua rede local. Os dados não são enviados para "
            + "a internet nem compartilhados com terceiros. As amostras brutas são apagadas "
            + "após 30 dias, e você pode apagar todos os seus dados no aplicativo.\n\n"
            + "Uso não clínico: o sistema não faz diagnóstico nem detecta emoções. Ele só "
            + "compara sua frequência cardíaca com o seu próprio padrão.\n\n"
            + "Você pode revogar as permissões a qualquer momento nas configurações do "
            + "Health Connect.";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView texto = new TextView(this);
        texto.setText(TEXTO);
        texto.setTextSize(16);
        int m = (int) (24 * getResources().getDisplayMetrics().density);
        texto.setPadding(m, m * 2, m, m);
        ScrollView rolagem = new ScrollView(this);
        rolagem.addView(texto);
        setContentView(rolagem);
        setTitle("Política de privacidade");
    }
}
