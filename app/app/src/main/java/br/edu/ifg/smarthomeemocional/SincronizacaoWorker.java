package br.edu.ifg.smarthomeemocional;

import android.content.Context;

import androidx.annotation.NonNull;
import androidx.work.Constraints;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;

import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.TimeUnit;

/**
 * Sincronização automática a cada 15 minutos (o menor intervalo do WorkManager).
 * O Android pode atrasar a execução para economizar bateria.
 */
public class SincronizacaoWorker extends Worker {

    private static final String NOME = "sincronizacao_periodica";

    public SincronizacaoWorker(@NonNull Context contexto, @NonNull WorkerParameters params) {
        super(contexto, params);
    }

    @NonNull
    @Override
    public Result doWork() {
        Config config = new Config(getApplicationContext());
        try {
            // o Sincronizador também mostra a notificação devolvida pelo servidor
            new Sincronizador(getApplicationContext()).executar();
        } catch (ErroServidor e) {
            config.setUltimoResumo(agora() + " (automático) " + e.paraUsuario());
        } catch (Exception e) {
            config.setUltimoResumo(agora() + " (automático) Falha: " + e.getMessage());
        }
        // Sempre "sucesso": a tarefa periódica continua; a falha fica registrada e o
        // próximo ciclo relê desde o último envio bem-sucedido.
        return Result.success();
    }

    private static String agora() {
        return LocalTime.now().format(DateTimeFormatter.ofPattern("HH:mm:ss"));
    }

    public static void agendar(Context contexto) {
        PeriodicWorkRequest pedido = new PeriodicWorkRequest.Builder(
                SincronizacaoWorker.class, 15, TimeUnit.MINUTES)
                .setConstraints(new Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build())
                .build();
        WorkManager.getInstance(contexto)
                .enqueueUniquePeriodicWork(NOME, ExistingPeriodicWorkPolicy.UPDATE, pedido);
    }

    public static void cancelar(Context contexto) {
        WorkManager.getInstance(contexto).cancelUniqueWork(NOME);
    }
}
