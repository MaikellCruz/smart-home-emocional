package br.edu.ifg.smarthomeemocional;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Resumo da semana, calculado no app a partir de GET /v1/historico (7 dias).
 * Java puro (sem Android), para poder ser testado isoladamente.
 *
 * Contas:
 * - porcentagens de estado: só janelas NÃO descartadas (as descartadas por movimento não
 *   têm estado avaliado de verdade);
 * - "atenção" = janela LEVE ou ELEVADO;
 * - tempo até voltar ao normal: MEDIANA de (fim − início) dos episódios já encerrados.
 */
public final class ResumoSemana {

    public static final String[] PERIODOS = {"de madrugada", "de manhã", "à tarde", "à noite"};

    /** Uma janela de 10 min avaliada. */
    public static final class Janela {
        final Instant inicio;
        final String estado;
        final boolean descartada;

        public Janela(Instant inicio, String estado, boolean descartada) {
            this.inicio = inicio;
            this.estado = estado;
            this.descartada = descartada;
        }
    }

    /** Um episódio (momento em que a casa foi ajustada). fim == null: em andamento. */
    public static final class Episodio {
        final Instant inicio;
        final Instant fim;
        final boolean comAjuste;
        final Boolean ajudou;

        public Episodio(Instant inicio, Instant fim, boolean comAjuste, Boolean ajudou) {
            this.inicio = inicio;
            this.fim = fim;
            this.comAjuste = comAjuste;
            this.ajudou = ajudou;
        }
    }

    /** Um dia da semana no gráfico de barras. */
    public static final class Dia {
        public final LocalDate data;
        public final int janelas;
        public final int atencao;

        Dia(LocalDate data, int janelas, int atencao) {
            this.data = data;
            this.janelas = janelas;
            this.atencao = atencao;
        }

        /** Fração do dia (medido) em atenção, de 0 a 1; -1 se não houve medição. */
        public double fracaoAtencao() {
            return janelas == 0 ? -1 : atencao / (double) janelas;
        }
    }

    public int janelasValidas;
    public int normal;
    public int leve;
    public int elevado;
    public final List<Dia> dias = new ArrayList<>();
    /** Índice em PERIODOS com mais janelas de atenção; -1 se não houve nenhuma. */
    public int periodoMaisAtencao = -1;
    public int episodios;
    public int episodiosComAjuste;
    /** Mediana em minutos; -1 se nenhum episódio encerrado. */
    public long medianaMinutosAteNormal = -1;
    public int ajudouSim;
    public int ajudouNao;
    public int relatosBem;
    public int relatosEstressado;

    private ResumoSemana() {
    }

    public static ResumoSemana calcular(List<Janela> janelas, List<Episodio> eps,
                                        List<String> tiposRelato, LocalDate hoje, ZoneId fuso) {
        ResumoSemana r = new ResumoSemana();
        int[] porPeriodo = new int[4];
        int[] diaJanelas = new int[7];
        int[] diaAtencao = new int[7];
        LocalDate primeiro = hoje.minusDays(6);
        for (Janela j : janelas) {
            if (j.descartada) {
                continue;
            }
            r.janelasValidas++;
            boolean atencao = "LEVE".equals(j.estado) || "ELEVADO".equals(j.estado);
            if ("LEVE".equals(j.estado)) {
                r.leve++;
            } else if ("ELEVADO".equals(j.estado)) {
                r.elevado++;
            } else {
                r.normal++;
            }
            java.time.ZonedDateTime local = j.inicio.atZone(fuso);
            int dia = (int) (local.toLocalDate().toEpochDay() - primeiro.toEpochDay());
            if (dia >= 0 && dia < 7) {
                diaJanelas[dia]++;
                if (atencao) {
                    diaAtencao[dia]++;
                }
            }
            if (atencao) {
                porPeriodo[local.getHour() / 6]++;
            }
        }
        for (int i = 0; i < 7; i++) {
            r.dias.add(new Dia(primeiro.plusDays(i), diaJanelas[i], diaAtencao[i]));
        }
        int maior = 0;
        for (int p = 0; p < 4; p++) {
            if (porPeriodo[p] > maior) {
                maior = porPeriodo[p];
                r.periodoMaisAtencao = p;
            }
        }

        List<Long> duracoes = new ArrayList<>();
        for (Episodio e : eps) {
            r.episodios++;
            if (e.comAjuste) {
                r.episodiosComAjuste++;
            }
            if (e.fim != null) {
                duracoes.add(Duration.between(e.inicio, e.fim).toMinutes());
            }
            if (Boolean.TRUE.equals(e.ajudou)) {
                r.ajudouSim++;
            } else if (Boolean.FALSE.equals(e.ajudou)) {
                r.ajudouNao++;
            }
        }
        r.medianaMinutosAteNormal = mediana(duracoes);

        for (String t : tiposRelato) {
            if ("BEM".equals(t)) {
                r.relatosBem++;
            } else if ("ESTRESSADO".equals(t)) {
                r.relatosEstressado++;
            }
        }
        return r;
    }

    static long mediana(List<Long> valores) {
        if (valores.isEmpty()) {
            return -1;
        }
        List<Long> v = new ArrayList<>(valores);
        Collections.sort(v);
        int n = v.size();
        return n % 2 == 1 ? v.get(n / 2) : Math.round((v.get(n / 2 - 1) + v.get(n / 2)) / 2.0);
    }

    /** Porcentagem inteira de parte/total ("—" se total = 0). */
    public static String pct(int parte, int total) {
        return total == 0 ? "—" : Math.round(100.0 * parte / total) + "%";
    }

    /** Horas medidas (janelas válidas × 10 min). */
    public double horasMedidas() {
        return janelasValidas * 10 / 60.0;
    }
}
