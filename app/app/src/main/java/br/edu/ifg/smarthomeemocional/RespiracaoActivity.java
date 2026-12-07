package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.RadioGroup;
import android.widget.TextView;

import java.util.Locale;

/**
 * Respiração guiada: o círculo cresce ao inspirar (4 s) e diminui ao expirar (6 s),
 * cerca de 6 respirações por minuto. Funciona sem servidor e sem aparelhos da casa.
 * Aberta pelo Início, pelo Áudio ou pelo botão "Respirar" da notificação (EXTRA_INICIAR).
 */
public class RespiracaoActivity extends TelaBase {

    public static final String EXTRA_INICIAR = "iniciar";

    static final long INSPIRA_MS = 4000;
    static final long EXPIRA_MS = 6000;
    static final long CICLO_MS = INSPIRA_MS + EXPIRA_MS;
    private static final float MENOR = 0.6f;
    private static final float MAIOR = 1.0f;

    private View bolha;
    private TextView textoFase;
    private TextView textoTempo;
    private RadioGroup grupoDuracao;
    private Button botaoComecar;
    private View painelFim;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private long inicioMs;
    private long duracaoMs;
    private boolean rodando;

    private final Runnable quadro = new Runnable() {
        @Override
        public void run() {
            if (!rodando) {
                return;
            }
            long passado = SystemClock.elapsedRealtime() - inicioMs;
            if (passado >= duracaoMs) {
                terminar();
                return;
            }
            long noCiclo = passado % CICLO_MS;
            boolean inspirando = noCiclo < INSPIRA_MS;
            float escala = escala(noCiclo);
            bolha.setScaleX(escala);
            bolha.setScaleY(escala);
            textoFase.setText(inspirando ? "Inspire" : "Expire");
            long restante = (duracaoMs - passado + 999) / 1000;
            textoTempo.setText(String.format(Locale.ROOT, "%d:%02d", restante / 60, restante % 60));
            handler.postDelayed(this, 33);
        }
    };

    /** Escala do círculo em um ponto do ciclo, com aceleração suave (cosseno). */
    static float escala(long noCiclo) {
        double x;
        float de;
        float para;
        if (noCiclo < INSPIRA_MS) {
            x = noCiclo / (double) INSPIRA_MS;
            de = MENOR;
            para = MAIOR;
        } else {
            x = (noCiclo - INSPIRA_MS) / (double) EXPIRA_MS;
            de = MAIOR;
            para = MENOR;
        }
        double suave = (1 - Math.cos(Math.PI * x)) / 2;
        return (float) (de + (para - de) * suave);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_respiracao);
        configurarBarra("Respirar");
        bolha = findViewById(R.id.bolha);
        textoFase = findViewById(R.id.textoFase);
        textoTempo = findViewById(R.id.textoTempo);
        grupoDuracao = findViewById(R.id.grupoDuracao);
        botaoComecar = findViewById(R.id.botaoComecar);
        painelFim = findViewById(R.id.painelFim);

        grupoDuracao.setOnCheckedChangeListener((g, id) -> {
            if (!rodando) {
                mostrarDuracao();
            }
        });
        botaoComecar.setOnClickListener(v -> {
            if (rodando) {
                parar();
            } else {
                comecar();
            }
        });
        findViewById(R.id.botaoMais).setOnClickListener(v -> comecar());
        findViewById(R.id.botaoBem).setOnClickListener(v -> estouBem());
        mostrarDuracao();
        if (getIntent().getBooleanExtra(EXTRA_INICIAR, false)) {
            comecar();
        }
    }

    private long duracaoEscolhida() {
        int id = grupoDuracao.getCheckedRadioButtonId();
        return (id == R.id.duracao1 ? 1 : id == R.id.duracao5 ? 5 : 3) * 60_000L;
    }

    private void mostrarDuracao() {
        textoTempo.setText((duracaoEscolhida() / 60_000) + ":00");
    }

    private void comecar() {
        duracaoMs = duracaoEscolhida();
        inicioMs = SystemClock.elapsedRealtime();
        rodando = true;
        painelFim.setVisibility(View.GONE);
        grupoDuracao.setVisibility(View.GONE);
        botaoComecar.setText("Parar");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        handler.post(quadro);
    }

    private void parar() {
        rodando = false;
        handler.removeCallbacks(quadro);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        bolha.animate().scaleX(MENOR).scaleY(MENOR).setDuration(600).start();
        textoFase.setText("Pronto?");
        grupoDuracao.setVisibility(View.VISIBLE);
        botaoComecar.setText("Começar");
        mostrarDuracao();
    }

    private void terminar() {
        parar();
        textoFase.setText("Muito bem");
        textoTempo.setText("0:00");
        painelFim.setVisibility(View.VISIBLE);
    }

    private void estouBem() {
        if (config.getUrlServidor().isEmpty()) {
            finish();
            return;
        }
        rodar(() -> cliente().autorrelato("BEM"), r -> {
            avisar("Que bom! Avisos e ajustes pausados por 30 minutos.");
            finish();
        });
    }

    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        if (intent.getBooleanExtra(EXTRA_INICIAR, false) && !rodando) {
            comecar();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (rodando) {
            parar(); // não continua contando com a tela fechada
        }
    }
}
