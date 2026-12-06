package br.edu.ifg.smarthomeemocional;

import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import java.util.Random;

/**
 * Áudio relaxante no celular (RF10), num serviço em primeiro plano do tipo "mediaPlayback".
 *
 * - Ruído marrom: GERADO no próprio app (não é um arquivo), por isso não há licença nem
 *   streaming. É ruído branco integrado ("passeio aleatório" com perda), que concentra a
 *   energia nas frequências graves.
 * - Música: um arquivo de áudio escolhido pelo usuário no aparelho, tocado em repetição.
 * - Temporizador: para o áudio sozinho depois de N minutos.
 * - Entrada gradual: o volume sobe de zero até o escolhido em 15 s, para não assustar.
 *
 * O serviço só é iniciado a partir de uma tela aberta (toque do usuário), como o Android exige.
 */
public class AudioService extends Service {

    public static final String ACAO_RUIDO = "RUIDO";
    public static final String ACAO_MUSICA = "MUSICA";
    public static final String ACAO_PAUSAR = "PAUSAR";
    public static final String ACAO_CONTINUAR = "CONTINUAR";
    public static final String ACAO_PARAR = "PARAR";
    public static final String ACAO_VOLUME = "VOLUME";
    public static final String ACAO_TEMPORIZADOR = "TEMPORIZADOR";
    public static final String EXTRA_URI = "uri";
    public static final String EXTRA_VOLUME = "volume";
    public static final String EXTRA_MINUTOS = "minutos";

    /** Estado lido pela tela do player. */
    public static volatile String situacao = "Parado";
    public static volatile long fimTemporizadorMs = 0;

    private static final int TAXA = 44100;

    private AudioTrack trilha;
    private Thread gerador;
    private volatile boolean gerando;
    private volatile boolean pausado;
    private MediaPlayer player;
    private float volume = 0.4f;      // volume escolhido pelo usuário
    private float fator = 1f;         // 0 → 1 durante a entrada gradual
    private static final long ENTRADA_MS = 15_000;
    private static final long PASSO_MS = 100;
    private long inicioEntrada;
    private final Runnable subirVolume = new Runnable() {
        @Override
        public void run() {
            long passado = System.currentTimeMillis() - inicioEntrada;
            float x = Math.min(1f, passado / (float) ENTRADA_MS);
            fator = x * x; // curva suave: sobe devagar no começo
            aplicarVolume();
            if (x < 1f) {
                handler.postDelayed(this, PASSO_MS);
            }
        }
    };
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable pararPorTempo = this::pararTudo;

    public static void enviar(Context contexto, String acao, Intent extras) {
        Intent i = new Intent(contexto, AudioService.class).setAction(acao);
        if (extras != null) {
            i.putExtras(extras);
        }
        if (ACAO_RUIDO.equals(acao) || ACAO_MUSICA.equals(acao)) {
            contexto.startForegroundService(i);
        } else {
            contexto.startService(i);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String acao = intent == null ? null : intent.getAction();
        if (ACAO_RUIDO.equals(acao)) {
            emPrimeiroPlano("Tocando ruído marrom");
            pararFontes();
            comecarEntradaGradual();
            iniciarRuido();
            situacao = "Tocando ruído marrom";
        } else if (ACAO_MUSICA.equals(acao)) {
            emPrimeiroPlano("Tocando música");
            pararFontes();
            comecarEntradaGradual();
            if (iniciarMusica(Uri.parse(intent.getStringExtra(EXTRA_URI)))) {
                situacao = "Tocando música escolhida";
            } else {
                situacao = "Não foi possível abrir a música";
                pararTudo();
            }
        } else if (ACAO_PAUSAR.equals(acao)) {
            pausado = true;
            if (trilha != null) {
                trilha.pause();
            }
            if (player != null && player.isPlaying()) {
                player.pause();
            }
            situacao = "Pausado";
        } else if (ACAO_CONTINUAR.equals(acao)) {
            pausado = false;
            if (trilha != null) {
                trilha.play();
                situacao = "Tocando ruído marrom";
            }
            if (player != null) {
                player.start();
                situacao = "Tocando música escolhida";
            }
        } else if (ACAO_VOLUME.equals(acao)) {
            volume = intent.getFloatExtra(EXTRA_VOLUME, volume);
            aplicarVolume();
        } else if (ACAO_TEMPORIZADOR.equals(acao)) {
            int minutos = intent.getIntExtra(EXTRA_MINUTOS, 0);
            handler.removeCallbacks(pararPorTempo);
            if (minutos > 0) {
                handler.postDelayed(pararPorTempo, minutos * 60_000L);
                fimTemporizadorMs = System.currentTimeMillis() + minutos * 60_000L;
            } else {
                fimTemporizadorMs = 0;
            }
        } else if (ACAO_PARAR.equals(acao)) {
            pararTudo();
        }
        return START_NOT_STICKY;
    }

    private void emPrimeiroPlano(String texto) {
        Notificador.criarCanais(this);
        Intent parar = new Intent(this, AudioService.class).setAction(ACAO_PARAR);
        Intent abrir = new Intent(this, PlayerActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        Notification n = new Notification.Builder(this, Notificador.CANAL_AUDIO)
                .setSmallIcon(R.drawable.ic_notificacao)
                .setContentTitle("Áudio relaxante")
                .setContentText(texto)
                .setOngoing(true)
                .setContentIntent(PendingIntent.getActivity(this, 3, abrir, Notificador.flags()))
                .addAction(new Notification.Action.Builder(
                        android.graphics.drawable.Icon.createWithResource(this, R.drawable.ic_notificacao),
                        "Parar",
                        PendingIntent.getService(this, 4, parar, Notificador.flags())).build())
                .build();
        startForeground(Notificador.ID_AUDIO, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
    }

    // ---------- ruído marrom ----------

    private void iniciarRuido() {
        int minimo = AudioTrack.getMinBufferSize(TAXA, AudioFormat.CHANNEL_OUT_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        trilha = new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                        .build())
                .setAudioFormat(new AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(TAXA)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .build())
                .setBufferSizeInBytes(minimo * 4)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build();
        aplicarVolume(); // fator = 0 aqui: começa em silêncio
        trilha.play();
        gerando = true;
        pausado = false;
        final AudioTrack t = trilha;
        gerador = new Thread(() -> {
            Random aleatorio = new Random();
            short[] bloco = new short[2048];
            double ultimo = 0;
            while (gerando) {
                if (pausado) {
                    try {
                        Thread.sleep(100);
                    } catch (InterruptedException e) {
                        return;
                    }
                    continue;
                }
                for (int i = 0; i < bloco.length; i++) {
                    double branco = aleatorio.nextDouble() * 2 - 1;
                    ultimo = (ultimo + 0.02 * branco) / 1.02; // integra com perda → ruído marrom
                    double amostra = Math.max(-1, Math.min(1, ultimo * 3.5));
                    bloco[i] = (short) (amostra * Short.MAX_VALUE * 0.8);
                }
                try {
                    t.write(bloco, 0, bloco.length);
                } catch (IllegalStateException e) {
                    return; // trilha já liberada ao parar
                }
            }
        }, "gerador-ruido-marrom");
        gerador.start();
    }

    // ---------- música do usuário ----------

    private boolean iniciarMusica(Uri uri) {
        try {
            player = new MediaPlayer();
            player.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build());
            player.setDataSource(this, uri);
            player.setLooping(true);
            player.prepare();
            aplicarVolume();
            player.start();
            pausado = false;
            return true;
        } catch (Exception e) {
            if (player != null) {
                player.release();
                player = null;
            }
            return false;
        }
    }

    private void comecarEntradaGradual() {
        handler.removeCallbacks(subirVolume);
        fator = 0f;
        inicioEntrada = System.currentTimeMillis();
        handler.post(subirVolume);
    }

    private void aplicarVolume() {
        float v = volume * fator;
        if (trilha != null) {
            trilha.setVolume(v);
        }
        if (player != null) {
            player.setVolume(v, v);
        }
    }

    private void pararFontes() {
        gerando = false;
        if (gerador != null) {
            gerador.interrupt();
            try {
                gerador.join(300); // espera o gerador parar antes de liberar a trilha
            } catch (InterruptedException ignorado) {
                Thread.currentThread().interrupt();
            }
            gerador = null;
        }
        if (trilha != null) {
            trilha.stop();
            trilha.release();
            trilha = null;
        }
        if (player != null) {
            player.release();
            player = null;
        }
    }

    private void pararTudo() {
        handler.removeCallbacks(pararPorTempo);
        handler.removeCallbacks(subirVolume);
        fimTemporizadorMs = 0;
        pararFontes();
        situacao = "Parado";
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        pararFontes();
        handler.removeCallbacks(pararPorTempo);
        handler.removeCallbacks(subirVolume);
        situacao = "Parado";
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
