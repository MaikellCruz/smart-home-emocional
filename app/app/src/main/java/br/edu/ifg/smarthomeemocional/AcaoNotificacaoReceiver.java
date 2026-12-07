package br.edu.ifg.smarthomeemocional;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import org.json.JSONObject;

/** Recebe o toque no botão "Estou bem" da notificação e envia o autorrelato ao servidor. */
public class AcaoNotificacaoReceiver extends BroadcastReceiver {

    public static final String ACAO_ESTOU_BEM = "br.edu.ifg.smarthomeemocional.ESTOU_BEM";

    @Override
    public void onReceive(Context contexto, Intent intent) {
        if (!ACAO_ESTOU_BEM.equals(intent.getAction())) {
            return;
        }
        Context app = contexto.getApplicationContext();
        app.getSystemService(NotificationManager.class).cancel(Notificador.ID_ALERTA);
        // rede não pode rodar na thread principal: goAsync mantém o receptor vivo até terminar
        PendingResult pendente = goAsync();
        new Thread(() -> {
            try {
                JSONObject r = ClienteServidor.de(new Config(app)).autorrelato("BEM");
                Notificador.confirmar(app, "Registrado. Avisos e ajustes pausados por 30 min. "
                        + "Estado: " + r.optString("estado"));
            } catch (ErroServidor e) {
                if (e.semConexao()) { // etapa 10: guarda no celular e envia depois
                    ModoOffline.registrarRelato(app, "BEM");
                    Notificador.confirmar(app, "Guardado no celular. Avisos pausados por 30 min.");
                } else {
                    Notificador.confirmar(app, "Não foi possível registrar: " + e.paraUsuario());
                }
            } finally {
                pendente.finish();
            }
        }).start();
    }
}
