package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.graphics.drawable.Animatable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.ImageView;

import androidx.appcompat.app.AppCompatActivity;

/**
 * Tela de abertura (~1,5 s): a casa é desenhada e, em seguida, o batimento calmo.
 * Depois abre o Início. Não faz rede nem lê dados: só apresentação da marca.
 */
public class AberturaActivity extends AppCompatActivity {

    private static final long DURACAO_MS = 1500;
    private final Handler handler = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_abertura);

        ImageView logo = findViewById(R.id.logo);
        if (logo.getDrawable() instanceof Animatable) {
            ((Animatable) logo.getDrawable()).start();
        }
        findViewById(R.id.nome).animate().alpha(1f).setStartDelay(650).setDuration(500).start();
        findViewById(R.id.slogan).animate().alpha(1f).setStartDelay(850).setDuration(500).start();

        handler.postDelayed(() -> {
            Config config = new Config(this);
            // primeira vez (nada configurado): abre o assistente de configuração
            boolean novo = !config.isAssistenteConcluido() && config.getUrlServidor().isEmpty();
            // dados de saúde: sem login neste aparelho, abre a tela de entrar (ou criar conta)
            Class<?> destino = novo ? AssistenteActivity.class
                    : !config.isContaAtiva() ? EntrarActivity.class : MainActivity.class;
            startActivity(new Intent(this, destino));
            overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
            finish();
        }, DURACAO_MS);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        handler.removeCallbacksAndMessages(null);
    }
}
