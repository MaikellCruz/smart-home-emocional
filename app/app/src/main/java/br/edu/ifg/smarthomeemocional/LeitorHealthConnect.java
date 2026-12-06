package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.pm.PackageManager;
import android.health.connect.HealthConnectException;
import android.health.connect.HealthConnectManager;
import android.health.connect.ReadRecordsRequestUsingFilters;
import android.health.connect.ReadRecordsResponse;
import android.health.connect.TimeInstantRangeFilter;
import android.health.connect.datatypes.HeartRateRecord;
import android.health.connect.datatypes.Record;
import android.health.connect.datatypes.StepsRecord;
import android.os.OutcomeReceiver;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Lê frequência cardíaca e passos do Health Connect embutido no Android 14+ (API 34),
 * pela API do sistema (android.health.connect), que é chamada diretamente em Java.
 *
 * Os métodos de leitura BLOQUEIAM a thread até a resposta: chame fora da thread principal.
 */
public class LeitorHealthConnect {

    public static final String PERM_FC = "android.permission.health.READ_HEART_RATE";
    public static final String PERM_PASSOS = "android.permission.health.READ_STEPS";
    public static final String PERM_SEGUNDO_PLANO =
            "android.permission.health.READ_HEALTH_DATA_IN_BACKGROUND";

    /** Permissões pedidas ao usuário (somente leitura de FC e passos + segundo plano). */
    public static final String[] PERMISSOES = {PERM_FC, PERM_PASSOS, PERM_SEGUNDO_PLANO};

    /** Janela usada para associar passos a cada amostra (igual à do servidor). */
    public static final Duration JANELA = Duration.ofMinutes(10);

    private final Context contexto;
    private final HealthConnectManager hc;
    private final Executor executor = Executors.newSingleThreadExecutor();

    public LeitorHealthConnect(Context contexto) {
        this.contexto = contexto.getApplicationContext();
        this.hc = this.contexto.getSystemService(HealthConnectManager.class);
    }

    public boolean disponivel() {
        return hc != null;
    }

    public boolean temPermissao(String permissao) {
        return contexto.checkSelfPermission(permissao) == PackageManager.PERMISSION_GRANTED;
    }

    /** FC e passos (o mínimo para ler). Segundo plano é verificado à parte. */
    public boolean temPermissoesDeLeitura() {
        return temPermissao(PERM_FC) && temPermissao(PERM_PASSOS);
    }

    /** Lê todas as páginas de registros de um tipo no intervalo [inicio, fim). */
    private <T extends Record> List<T> lerTodos(Class<T> tipo, Instant inicio, Instant fim)
            throws Exception {
        List<T> todos = new ArrayList<>();
        long token = -1;
        do {
            ReadRecordsRequestUsingFilters.Builder<T> pedido =
                    new ReadRecordsRequestUsingFilters.Builder<>(tipo)
                            .setTimeRangeFilter(new TimeInstantRangeFilter.Builder()
                                    .setStartTime(inicio)
                                    .setEndTime(fim)
                                    .build())
                            .setPageSize(1000);
            if (token != -1) {
                pedido.setPageToken(token);
            }
            CompletableFuture<ReadRecordsResponse<T>> futuro = new CompletableFuture<>();
            hc.readRecords(pedido.build(), executor,
                    new OutcomeReceiver<ReadRecordsResponse<T>, HealthConnectException>() {
                        @Override
                        public void onResult(ReadRecordsResponse<T> resposta) {
                            futuro.complete(resposta);
                        }

                        @Override
                        public void onError(HealthConnectException erro) {
                            futuro.completeExceptionally(erro);
                        }
                    });
            ReadRecordsResponse<T> resposta;
            try {
                resposta = futuro.get(30, TimeUnit.SECONDS);
            } catch (ExecutionException e) {
                throw (e.getCause() instanceof Exception) ? (Exception) e.getCause() : e;
            }
            todos.addAll(resposta.getRecords());
            token = resposta.getNextPageToken(); // -1 quando não há mais páginas
        } while (token != -1);
        return todos;
    }

    public List<HeartRateRecord> lerFrequencia(Instant inicio, Instant fim) throws Exception {
        return lerTodos(HeartRateRecord.class, inicio, fim);
    }

    public List<StepsRecord> lerPassos(Instant inicio, Instant fim) throws Exception {
        return lerTodos(StepsRecord.class, inicio, fim);
    }

    /**
     * Monta as amostras enviadas ao servidor: cada medição de FC recebe os passos da
     * janela de 10 min (alinhada ao relógio, como no servidor) que a contém.
     */
    public List<Amostra> lerAmostras(Instant inicio, Instant fim) throws Exception {
        List<HeartRateRecord> registrosFc = lerFrequencia(inicio, fim);
        // passos: lê um pouco antes para cobrir a janela da primeira amostra
        List<StepsRecord> registrosPassos = lerPassos(inicio.minus(JANELA), fim);

        List<Amostra> amostras = new ArrayList<>();
        for (HeartRateRecord r : registrosFc) {
            for (HeartRateRecord.HeartRateSample s : r.getSamples()) {
                Instant t = s.getTime();
                if (t.isBefore(inicio) || !t.isBefore(fim)) {
                    continue;
                }
                Instant iniJanela = inicioDaJanela(t);
                int passos = passosNoIntervalo(registrosPassos, iniJanela, iniJanela.plus(JANELA));
                amostras.add(new Amostra(t, (int) s.getBeatsPerMinute(), passos));
            }
        }
        amostras.sort(Comparator.comparing(a -> a.momento));
        return amostras;
    }

    /** Início da janela de 10 min alinhada ao relógio (14:00, 14:10, ...). */
    public static Instant inicioDaJanela(Instant t) {
        long seg = JANELA.getSeconds();
        long epoca = t.getEpochSecond();
        return Instant.ofEpochSecond(epoca - Math.floorMod(epoca, seg));
    }

    /**
     * Soma os passos dos registros que se sobrepõem a [ini, fim), proporcionalmente à
     * sobreposição (um registro de 20 min com 100 passos que cobre metade da janela
     * contribui com 50). Registro sem duração conta inteiro se estiver dentro da janela.
     */
    public static int passosNoIntervalo(List<StepsRecord> registros, Instant ini, Instant fim) {
        double soma = 0;
        for (StepsRecord r : registros) {
            Instant a = r.getStartTime();
            Instant b = r.getEndTime();
            long duracao = Duration.between(a, b).toMillis();
            if (duracao <= 0) {
                if (!a.isBefore(ini) && a.isBefore(fim)) {
                    soma += r.getCount();
                }
                continue;
            }
            Instant comeco = a.isAfter(ini) ? a : ini;
            Instant termino = b.isBefore(fim) ? b : fim;
            long sobreposicao = Duration.between(comeco, termino).toMillis();
            if (sobreposicao > 0) {
                soma += r.getCount() * (double) sobreposicao / duracao;
            }
        }
        return (int) Math.round(soma);
    }
}
