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
import java.util.Map;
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
     * Quanto antes do início a consulta de FC começa. O Haylou Fun grava a FC como UM
     * registro longo com várias medições dentro; se o filtro de tempo considerar o início
     * do registro, uma consulta curta (ex.: última hora) não o encontraria. Por isso a
     * consulta pega registros desde 24 h antes e as medições são filtradas aqui.
     */
    static final Duration MARGEM_REGISTRO_FC = Duration.ofHours(24);

    /** Medições de FC (momento → bpm) no intervalo [inicio, fim), em ordem de tempo. */
    public List<Amostra> lerMedicoesFc(Instant inicio, Instant fim) throws Exception {
        List<Amostra> medicoes = new ArrayList<>();
        for (HeartRateRecord r : lerFrequencia(inicio.minus(MARGEM_REGISTRO_FC), fim)) {
            for (HeartRateRecord.HeartRateSample s : r.getSamples()) {
                Instant t = s.getTime();
                if (!t.isBefore(inicio) && t.isBefore(fim)) {
                    medicoes.add(new Amostra(t, (int) s.getBeatsPerMinute(), 0));
                }
            }
        }
        medicoes.sort(Comparator.comparing(a -> a.momento));
        return medicoes;
    }

    /** Registros de passos convertidos para a CalculadoraPassos. */
    public List<CalculadoraPassos.Registro> lerRegistrosPassos(Instant inicio, Instant fim)
            throws Exception {
        List<CalculadoraPassos.Registro> lista = new ArrayList<>();
        for (StepsRecord r : lerPassos(inicio, fim)) {
            lista.add(new CalculadoraPassos.Registro(r.getStartTime(), r.getEndTime(), r.getCount()));
        }
        return lista;
    }

    /** Pacote lido para um envio: amostras com passos e a base a gravar se der certo. */
    public static class Leitura {
        public List<Amostra> amostras;
        public CalculadoraPassos.Resultado passos;
        public Instant ultimaNova;
    }

    /**
     * Monta as amostras a enviar. Medições já enviadas (momento <= ultimaEnviada) seguem
     * de novo, por segurança, com 0 passos: o servidor as reconhece como repetidas.
     * As novas recebem os passos calculados pela CalculadoraPassos.
     */
    public Leitura lerParaEnvio(Instant inicio, Instant fim, Instant ultimaEnviada,
                                Map<Long, Long> basePassos) throws Exception {
        List<Amostra> medicoes = lerMedicoesFc(inicio, fim);
        // blocos de passos de 1 h: lê desde 1 h antes para pegar o bloco da primeira medição
        List<CalculadoraPassos.Registro> registros =
                lerRegistrosPassos(inicio.minus(Duration.ofHours(1)), fim);

        List<Instant> novas = new ArrayList<>();
        for (Amostra m : medicoes) {
            if (ultimaEnviada == null || m.momento.isAfter(ultimaEnviada)) {
                novas.add(m.momento);
            }
        }
        Leitura l = new Leitura();
        l.passos = CalculadoraPassos.calcular(novas, registros, basePassos, fim);
        l.amostras = new ArrayList<>();
        for (Amostra m : medicoes) {
            Integer p = l.passos.passosPorAmostra.get(m.momento);
            l.amostras.add(new Amostra(m.momento, m.fcBpm, p == null ? 0 : p));
        }
        l.ultimaNova = novas.isEmpty() ? null : novas.get(novas.size() - 1);
        return l;
    }
}
