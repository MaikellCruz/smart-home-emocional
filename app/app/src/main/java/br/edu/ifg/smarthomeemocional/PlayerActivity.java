package br.edu.ifg.smarthomeemocional;

import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.ImageButton;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Áudio relaxante. Aberto também pelo botão "Tocar áudio relaxante" da notificação
 * (EXTRA_TOCAR_AUDIO), que toca o som escolhido em Ajustes > Som relaxante.
 * A reprodução sempre parte de um toque do usuário, como o Android exige.
 */
public class PlayerActivity extends TelaBase {

    public static final String EXTRA_TOCAR_AUDIO = "tocar_audio";

    private TextView textoSituacao;
    private TextView textoTempo;
    private TextView textoMusica;
    private ImageButton botaoTocar;
    private RadioGroup grupoFonte;
    private RadioGroup grupoTempo;
    private View linhaMusica;
    private final List<ObjectAnimator> respiracao = new ArrayList<>();
    private boolean mudandoFonte;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable atualizador = new Runnable() {
        @Override
        public void run() {
            mostrarSituacao();
            handler.postDelayed(this, 1000);
        }
    };

    private ActivityResultLauncher<String[]> escolherMusica;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_player);
        configurarBarra("Áudio relaxante");
        configurarNavegacao(R.id.nav_audio);

        textoSituacao = findViewById(R.id.textoSituacao);
        textoTempo = findViewById(R.id.textoTempo);
        textoMusica = findViewById(R.id.textoMusica);
        botaoTocar = findViewById(R.id.botaoTocar);
        grupoFonte = findViewById(R.id.grupoFonte);
        grupoTempo = findViewById(R.id.grupoTempo);
        linhaMusica = findViewById(R.id.linhaMusica);

        criarRespiracao(findViewById(R.id.halo1), 1.07f);
        criarRespiracao(findViewById(R.id.halo2), 1.10f);

        escolherMusica = registerForActivityResult(new ActivityResultContracts.OpenDocument(), uri -> {
            if (uri == null) {
                if (config.getMusica().isEmpty()) {
                    selecionarFonte(false); // desistiu: volta para o ruído
                }
                return;
            }
            // mantém o acesso ao arquivo mesmo depois de reiniciar o celular
            getContentResolver().takePersistableUriPermission(uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION);
            config.setMusica(uri.toString());
            mostrarMusica();
            if (tocando()) {
                tocarMusica();
            }
        });

        selecionarFonte("MUSICA".equals(config.getAudioPadrao()) && !config.getMusica().isEmpty());
        grupoFonte.setOnCheckedChangeListener((g, id) -> {
            if (mudandoFonte) {
                return;
            }
            boolean musica = id == R.id.fonteMusica;
            mostrarMusica();
            if (musica && config.getMusica().isEmpty()) {
                escolherMusica.launch(new String[]{"audio/*"});
            } else if (tocando()) {
                tocarFonteEscolhida(); // troca o som sem parar
            }
        });

        botaoTocar.setOnClickListener(v -> alternar());
        findViewById(R.id.botaoEscolher).setOnClickListener(v ->
                escolherMusica.launch(new String[]{"audio/*"}));
        findViewById(R.id.botaoRespirar).setOnClickListener(v -> abrir(RespiracaoActivity.class));
        findViewById(R.id.botaoParar).setOnClickListener(v ->
                AudioService.enviar(this, AudioService.ACAO_PARAR, null));

        SeekBar volume = findViewById(R.id.barraVolume);
        volume.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int progresso, boolean doUsuario) {
                if (doUsuario) {
                    AudioService.enviar(PlayerActivity.this, AudioService.ACAO_VOLUME,
                            new Intent().putExtra(AudioService.EXTRA_VOLUME, progresso / 100f));
                }
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
            }
        });

        grupoTempo.setOnCheckedChangeListener((g, id) -> {
            if (!parado()) {
                aplicarTemporizadorEscolhido();
            }
        });

        mostrarMusica();
        if (getIntent().getBooleanExtra(EXTRA_TOCAR_AUDIO, false)) {
            tocarPadrao();
            getIntent().removeExtra(EXTRA_TOCAR_AUDIO);
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent.getBooleanExtra(EXTRA_TOCAR_AUDIO, false)) {
            tocarPadrao();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.post(atualizador);
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(atualizador);
        pararRespiracao();
    }

    // ---------- controles ----------

    private static boolean parado() {
        return "Parado".equals(AudioService.situacao)
                || AudioService.situacao.startsWith("Não foi");
    }

    private static boolean tocando() {
        return AudioService.situacao.startsWith("Tocando");
    }

    private void alternar() {
        if (tocando()) {
            AudioService.enviar(this, AudioService.ACAO_PAUSAR, null);
        } else if ("Pausado".equals(AudioService.situacao)) {
            AudioService.enviar(this, AudioService.ACAO_CONTINUAR, null);
        } else {
            tocarFonteEscolhida();
        }
    }

    /** Som escolhido em Ajustes; sem música escolhida, usa o ruído marrom. */
    private void tocarPadrao() {
        boolean musica = "MUSICA".equals(config.getAudioPadrao()) && !config.getMusica().isEmpty();
        selecionarFonte(musica);
        tocarFonteEscolhida();
    }

    private void tocarFonteEscolhida() {
        if (grupoFonte.getCheckedRadioButtonId() == R.id.fonteMusica) {
            tocarMusica();
        } else {
            AudioService.enviar(this, AudioService.ACAO_RUIDO, null);
            aplicarTemporizadorEscolhido();
        }
    }

    private void tocarMusica() {
        if (config.getMusica().isEmpty()) {
            escolherMusica.launch(new String[]{"audio/*"});
            return;
        }
        AudioService.enviar(this, AudioService.ACAO_MUSICA,
                new Intent().putExtra(AudioService.EXTRA_URI, config.getMusica()));
        aplicarTemporizadorEscolhido();
    }

    private void aplicarTemporizadorEscolhido() {
        int id = grupoTempo.getCheckedRadioButtonId();
        int minutos = id == R.id.tempo15 ? 15 : id == R.id.tempo30 ? 30 : id == R.id.tempo60 ? 60 : 0;
        AudioService.enviar(this, AudioService.ACAO_TEMPORIZADOR,
                new Intent().putExtra(AudioService.EXTRA_MINUTOS, minutos));
    }

    private void selecionarFonte(boolean musica) {
        mudandoFonte = true;
        grupoFonte.check(musica ? R.id.fonteMusica : R.id.fonteRuido);
        mudandoFonte = false;
        mostrarMusica();
    }

    // ---------- aparência ----------

    private void mostrarSituacao() {
        String s = AudioService.situacao;
        boolean tocando = tocando();
        textoSituacao.setText(tocando ? (s.contains("música") ? "Tocando sua música"
                : "Tocando ruído marrom")
                : "Pausado".equals(s) ? "Pausado"
                : s.startsWith("Não foi") ? "Não foi possível abrir a música"
                : "Pronto para tocar");
        botaoTocar.setImageResource(tocando ? R.drawable.ic_pause : R.drawable.ic_play);

        long fim = AudioService.fimTemporizadorMs;
        if (fim > 0 && !parado()) {
            long restante = Math.max(0, (fim - System.currentTimeMillis()) / 1000);
            textoTempo.setText(String.format(Locale.ROOT, "Desliga em %d:%02d",
                    restante / 60, restante % 60));
            textoTempo.setVisibility(View.VISIBLE);
        } else {
            textoTempo.setVisibility(View.GONE);
        }

        if (tocando) {
            iniciarRespiracao();
        } else {
            pararRespiracao();
        }
    }

    private void mostrarMusica() {
        boolean musica = grupoFonte.getCheckedRadioButtonId() == R.id.fonteMusica;
        linhaMusica.setVisibility(musica ? View.VISIBLE : View.GONE);
        String m = config.getMusica();
        textoMusica.setText(m.isEmpty() ? "Nenhuma música escolhida" : nomeMusica(Uri.parse(m)));
    }

    private static String nomeMusica(Uri uri) {
        String nome = uri.getLastPathSegment();
        if (nome == null) {
            return "Música escolhida";
        }
        int barra = nome.lastIndexOf('/');
        nome = barra >= 0 ? nome.substring(barra + 1) : nome;
        int dois = nome.lastIndexOf(':');
        return dois >= 0 ? nome.substring(dois + 1) : nome;
    }

    /** Os halos "respiram" devagar enquanto o som toca (ritmo de ~6 respirações/min). */
    private void criarRespiracao(View halo, float escala) {
        for (String prop : new String[]{"scaleX", "scaleY"}) {
            ObjectAnimator a = ObjectAnimator.ofFloat(halo, prop, 1f, escala);
            a.setDuration(5000);
            a.setRepeatCount(ValueAnimator.INFINITE);
            a.setRepeatMode(ValueAnimator.REVERSE);
            respiracao.add(a);
        }
    }

    private void iniciarRespiracao() {
        for (ObjectAnimator a : respiracao) {
            if (!a.isStarted()) {
                a.start();
            }
        }
    }

    private void pararRespiracao() {
        for (ObjectAnimator a : respiracao) {
            a.cancel();
            View alvo = (View) a.getTarget();
            if (alvo != null) {
                alvo.setScaleX(1f);
                alvo.setScaleY(1f);
            }
        }
    }
}
