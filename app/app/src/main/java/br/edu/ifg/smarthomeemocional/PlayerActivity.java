package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

/**
 * Player de áudio relaxante. Aberto também pelo botão "Tocar áudio relaxante" da notificação
 * (EXTRA_TOCAR_AUDIO), que toca o áudio padrão escolhido nas Preferências (ruído marrom ou
 * música). A reprodução sempre parte de um toque do usuário, como o Android exige.
 */
public class PlayerActivity extends TelaBase {

    public static final String EXTRA_TOCAR_AUDIO = "tocar_audio";

    private TextView textoSituacao;
    private TextView textoMusica;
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
        textoSituacao = findViewById(R.id.textoSituacao);
        textoMusica = findViewById(R.id.textoMusica);

        escolherMusica = registerForActivityResult(new ActivityResultContracts.OpenDocument(), uri -> {
            if (uri == null) {
                return;
            }
            // mantém o acesso ao arquivo mesmo depois de reiniciar o celular
            getContentResolver().takePersistableUriPermission(uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION);
            config.setMusica(uri.toString());
            mostrarMusica();
        });

        findViewById(R.id.botaoRuido).setOnClickListener(v -> tocarRuido());
        findViewById(R.id.botaoMusica).setOnClickListener(v -> tocarMusica());
        findViewById(R.id.botaoEscolher).setOnClickListener(v ->
                escolherMusica.launch(new String[]{"audio/*"}));
        findViewById(R.id.botaoPausar).setOnClickListener(v ->
                AudioService.enviar(this, AudioService.ACAO_PAUSAR, null));
        findViewById(R.id.botaoContinuar).setOnClickListener(v ->
                AudioService.enviar(this, AudioService.ACAO_CONTINUAR, null));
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

        RadioGroup tempo = findViewById(R.id.grupoTempo);
        tempo.setOnCheckedChangeListener((g, id) -> {
            int minutos = id == R.id.tempo15 ? 15 : id == R.id.tempo30 ? 30 : id == R.id.tempo60 ? 60 : 0;
            if (!"Parado".equals(AudioService.situacao)) {
                AudioService.enviar(this, AudioService.ACAO_TEMPORIZADOR,
                        new Intent().putExtra(AudioService.EXTRA_MINUTOS, minutos));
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
    }

    /** Áudio padrão das Preferências; sem música escolhida, usa o ruído marrom. */
    private void tocarPadrao() {
        if ("MUSICA".equals(config.getAudioPadrao()) && !config.getMusica().isEmpty()) {
            tocarMusica();
        } else {
            tocarRuido();
        }
    }

    private void tocarRuido() {
        AudioService.enviar(this, AudioService.ACAO_RUIDO, null);
        aplicarTemporizadorEscolhido();
    }

    private void tocarMusica() {
        if (config.getMusica().isEmpty()) {
            avisar("Escolha uma música primeiro.");
            return;
        }
        AudioService.enviar(this, AudioService.ACAO_MUSICA,
                new Intent().putExtra(AudioService.EXTRA_URI, config.getMusica()));
        aplicarTemporizadorEscolhido();
    }

    private void aplicarTemporizadorEscolhido() {
        int id = ((RadioGroup) findViewById(R.id.grupoTempo)).getCheckedRadioButtonId();
        int minutos = id == R.id.tempo15 ? 15 : id == R.id.tempo30 ? 30 : id == R.id.tempo60 ? 60 : 0;
        AudioService.enviar(this, AudioService.ACAO_TEMPORIZADOR,
                new Intent().putExtra(AudioService.EXTRA_MINUTOS, minutos));
    }

    private void mostrarSituacao() {
        String s = AudioService.situacao;
        long fim = AudioService.fimTemporizadorMs;
        if (fim > 0 && !"Parado".equals(s)) {
            long restante = Math.max(0, (fim - System.currentTimeMillis()) / 1000);
            s += String.format(java.util.Locale.ROOT, "\nDesliga em %d:%02d", restante / 60, restante % 60);
        }
        textoSituacao.setText(s);
    }

    private void mostrarMusica() {
        String m = config.getMusica();
        textoMusica.setText(m.isEmpty() ? "Nenhuma música escolhida."
                : "Música: " + Uri.parse(m).getLastPathSegment());
    }
}
