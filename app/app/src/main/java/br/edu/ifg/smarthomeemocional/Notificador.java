package br.edu.ifg.smarthomeemocional;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.drawable.Icon;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Notificações do app. O CONTEÚDO vem pronto do servidor (campo "notificacao" da resposta);
 * o app só exibe, e só quando deve_notificar = true (RF05).
 *
 * Botões:
 * - TOCAR_AUDIO: abre o player e toca o áudio padrão (ruído marrom ou música). O áudio começa por toque do usuário,
 *   porque o Android restringe reprodução iniciada em segundo plano.
 * - RESPIRAR: abre a respiração guiada (funciona mesmo sem nenhum aparelho da casa).
 * - ESTOU_BEM: envia o autorrelato BEM sem abrir o app.
 */
public final class Notificador {

    public static final String CANAL_ALERTAS = "alertas";
    public static final String CANAL_AUDIO = "audio";
    public static final int ID_ALERTA = 1;
    public static final int ID_AUDIO = 2;
    public static final int ID_CONFIRMACAO = 3;

    private Notificador() {
    }

    public static void criarCanais(Context contexto) {
        NotificationManager nm = contexto.getSystemService(NotificationManager.class);
        NotificationChannel alertas = new NotificationChannel(CANAL_ALERTAS,
                "Avisos de frequência cardíaca", NotificationManager.IMPORTANCE_HIGH);
        alertas.setDescription("Avisos quando a frequência cardíaca fica acima do seu padrão");
        NotificationChannel audio = new NotificationChannel(CANAL_AUDIO,
                "Áudio relaxante", NotificationManager.IMPORTANCE_LOW);
        audio.setDescription("Controle do áudio em reprodução");
        nm.createNotificationChannel(alertas);
        nm.createNotificationChannel(audio);
    }

    public static boolean podeNotificar(Context contexto) {
        return contexto.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED;
    }

    /** Mostra a notificação devolvida pelo servidor, se houver (resposta de /v1/amostras). */
    public static void mostrarSeHouver(Context contexto, JSONObject resposta) {
        if (resposta == null) {
            return;
        }
        JSONObject n = resposta.optJSONObject("notificacao");
        if (n == null || !n.optBoolean("deve_notificar") || !podeNotificar(contexto)) {
            return;
        }
        criarCanais(contexto);

        Intent abrir = new Intent(contexto, MainActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        Notification.Builder b = new Notification.Builder(contexto, CANAL_ALERTAS)
                .setSmallIcon(R.drawable.ic_notificacao)
                .setContentTitle(n.optString("titulo"))
                .setContentText(n.optString("mensagem"))
                .setStyle(new Notification.BigTextStyle().bigText(n.optString("mensagem")))
                .setContentIntent(PendingIntent.getActivity(contexto, 0, abrir, flags()))
                .setAutoCancel(true);

        JSONArray botoes = n.optJSONArray("botoes");
        if (botoes != null) {
            for (int i = 0; i < botoes.length(); i++) {
                JSONObject botao = botoes.optJSONObject(i);
                if (botao == null) {
                    continue;
                }
                PendingIntent acao = acaoDoBotao(contexto, botao.optString("id"));
                if (acao != null) {
                    b.addAction(new Notification.Action.Builder(
                            Icon.createWithResource(contexto, R.drawable.ic_notificacao),
                            botao.optString("rotulo"), acao).build());
                }
            }
        }
        contexto.getSystemService(NotificationManager.class).notify(ID_ALERTA, b.build());
    }

    /**
     * Aviso montado no próprio celular (sem servidor, etapa 10). Mesmos botões; o texto diz
     * que a casa não vai mudar agora.
     */
    public static void mostrarLocal(Context contexto, String estado) {
        try {
            boolean elevado = "ELEVADO".equals(estado);
            JSONObject n = new JSONObject()
                    .put("deve_notificar", true)
                    .put("titulo", elevado ? "Seus batimentos estão bem acima do habitual"
                            : "Sua frequência subiu um pouco")
                    .put("mensagem", "Que tal uma pausa? Sem conexão com a casa agora, "
                            + "então as luzes não vão mudar.")
                    .put("botoes", new JSONArray()
                            .put(new JSONObject().put("id", "RESPIRAR").put("rotulo", "Respirar"))
                            .put(new JSONObject().put("id", "TOCAR_AUDIO").put("rotulo", "Tocar áudio"))
                            .put(new JSONObject().put("id", "ESTOU_BEM").put("rotulo", "Estou bem")));
            mostrarSeHouver(contexto, new JSONObject().put("notificacao", n));
        } catch (org.json.JSONException ignorada) {
            // valores simples
        }
    }

    private static PendingIntent acaoDoBotao(Context contexto, String id) {
        if ("TOCAR_AUDIO".equals(id)) {
            Intent i = new Intent(contexto, PlayerActivity.class)
                    .putExtra(PlayerActivity.EXTRA_TOCAR_AUDIO, true)
                    .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            return PendingIntent.getActivity(contexto, 1, i, flags());
        }
        if ("RESPIRAR".equals(id)) {
            Intent i = new Intent(contexto, RespiracaoActivity.class)
                    .putExtra(RespiracaoActivity.EXTRA_INICIAR, true)
                    .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            return PendingIntent.getActivity(contexto, 3, i, flags());
        }
        if ("ESTOU_BEM".equals(id)) {
            Intent i = new Intent(contexto, AcaoNotificacaoReceiver.class)
                    .setAction(AcaoNotificacaoReceiver.ACAO_ESTOU_BEM);
            return PendingIntent.getBroadcast(contexto, 2, i, flags());
        }
        return null;
    }

    /** Aviso curto depois de uma ação feita pela notificação (ex.: "Estou bem" registrado). */
    public static void confirmar(Context contexto, String texto) {
        if (!podeNotificar(contexto)) {
            return;
        }
        criarCanais(contexto);
        Notification n = new Notification.Builder(contexto, CANAL_ALERTAS)
                .setSmallIcon(R.drawable.ic_notificacao)
                .setContentTitle("Smart Home Emocional")
                .setContentText(texto)
                .setTimeoutAfter(10_000)
                .setAutoCancel(true)
                .build();
        contexto.getSystemService(NotificationManager.class).notify(ID_CONFIRMACAO, n);
    }

    static int flags() {
        return PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;
    }
}
