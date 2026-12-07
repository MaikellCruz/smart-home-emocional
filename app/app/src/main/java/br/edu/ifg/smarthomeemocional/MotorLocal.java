package br.edu.ifg.smarthomeemocional;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * As mesmas regras do servidor (app/inferencia/regras.py), para o celular avaliar sozinho
 * quando está sem servidor (etapa 10). Java puro: testado fora do Android com os mesmos
 * casos dos testes do servidor.
 *
 * Escore z = (FC média da janela − mu) / max(sigma, sigma_min). Sobe um nível por vez com
 * seq_subida janelas seguidas acima do limiar; desce com seq_descida janelas abaixo do limiar
 * de saída (histerese); entre duas mudanças, pelo menos tempo_min_mudanca_min minutos.
 * Janela com passos demais (esforço físico) é descartada sem mexer nos contadores.
 */
public final class MotorLocal {

    public static final String NORMAL = "NORMAL";
    public static final String LEVE = "LEVE";
    public static final String ELEVADO = "ELEVADO";

    /** Parâmetros (tabela REGRAS_CONFIG do servidor). */
    public static class Regras {
        public int janelaMin = 10;
        public int minAmostras = 1;
        public int maxPassos = 80;
        public double sigmaMin = 3.0;
        public double zLeve = 1.5;
        public double zElevado = 3.0;
        public double zSaidaLeve = 1.0;
        public double zSaidaElevado = 2.5;
        public int seqSubida = 2;
        public int seqDescida = 3;
        public int tempoMinMudancaMin = 20;
        public int cooldownNotifMin = 30;
    }

    /** Estado da máquina (o mesmo de ESTADO_ATUAL no servidor). */
    public static class Estado {
        public String estado = NORMAL;
        public int seqSubida;
        public int seqDescida;
        public Instant ultimaMudanca;
        public Instant ultimaNotificacao;
        /** Início da última janela avaliada (a próxima avaliada é sempre posterior). */
        public Instant ultimaJanela;
    }

    public static class Janela {
        public final Instant inicio;
        public final Instant fim;
        public final double fcMedia;
        public final int passos;
        public final int qtdAmostras;

        public Janela(Instant inicio, Instant fim, double fcMedia, int passos, int qtdAmostras) {
            this.inicio = inicio;
            this.fim = fim;
            this.fcMedia = fcMedia;
            this.passos = passos;
            this.qtdAmostras = qtdAmostras;
        }
    }

    /** Uma mudança de estado detectada numa janela. */
    public static class Mudanca {
        public final Instant instante;
        public final String de;
        public final String para;
        public final double z;
        public final double fc;

        Mudanca(Instant instante, String de, String para, double z, double fc) {
            this.instante = instante;
            this.de = de;
            this.para = para;
            this.z = z;
            this.fc = fc;
        }

        public boolean subiu() {
            return nivel(para) > nivel(de);
        }
    }

    private MotorLocal() {
    }

    static int nivel(String estado) {
        return ELEVADO.equals(estado) ? 2 : LEVE.equals(estado) ? 1 : 0;
    }

    public static Instant inicioDaJanela(Instant t, int janelaMin) {
        long seg = janelaMin * 60L;
        long epoca = t.getEpochSecond();
        return Instant.ofEpochSecond(epoca - Math.floorMod(epoca, seg));
    }

    /**
     * Agrupa medições em janelas fechadas (fim ≤ agora), em ordem de tempo.
     * passosPorJanela: passos de cada janela (chave = início da janela), pode faltar.
     */
    public static List<Janela> montarJanelas(List<Instant> momentos, List<Integer> fcs,
                                             Map<Instant, Integer> passosPorJanela,
                                             int janelaMin, Instant agora) {
        TreeMap<Instant, double[]> grupos = new TreeMap<>(); // soma, quantidade
        for (int i = 0; i < momentos.size(); i++) {
            Instant ini = inicioDaJanela(momentos.get(i), janelaMin);
            double[] g = grupos.computeIfAbsent(ini, k -> new double[2]);
            g[0] += fcs.get(i);
            g[1] += 1;
        }
        Duration dur = Duration.ofMinutes(janelaMin);
        List<Janela> janelas = new ArrayList<>();
        for (Map.Entry<Instant, double[]> e : grupos.entrySet()) {
            Instant fim = e.getKey().plus(dur);
            if (fim.isAfter(agora)) {
                continue; // janela ainda aberta
            }
            Integer p = passosPorJanela == null ? null : passosPorJanela.get(e.getKey());
            janelas.add(new Janela(e.getKey(), fim, e.getValue()[0] / e.getValue()[1],
                    p == null ? 0 : p, (int) e.getValue()[1]));
        }
        return janelas;
    }

    private static boolean tempoOk(Estado e, Instant instante, Regras r) {
        return e.ultimaMudanca == null
                || Duration.between(e.ultimaMudanca, instante).toMinutes() >= r.tempoMinMudancaMin;
    }

    /** Uma janela válida (igual a MaquinaDeEstados.processar). Devolve o novo estado ou null. */
    static String passo(Estado e, Instant instante, double z, Regras r) {
        String novo = null;
        if (NORMAL.equals(e.estado)) {
            e.seqSubida = z >= r.zLeve ? e.seqSubida + 1 : 0;
            if (e.seqSubida >= r.seqSubida && tempoOk(e, instante, r)) {
                novo = LEVE;
            }
        } else if (LEVE.equals(e.estado)) {
            e.seqSubida = z >= r.zElevado ? e.seqSubida + 1 : 0;
            e.seqDescida = z < r.zSaidaLeve ? e.seqDescida + 1 : 0;
            if (e.seqSubida >= r.seqSubida && tempoOk(e, instante, r)) {
                novo = ELEVADO;
            } else if (e.seqDescida >= r.seqDescida && tempoOk(e, instante, r)) {
                novo = NORMAL;
            }
        } else {
            e.seqDescida = z < r.zSaidaElevado ? e.seqDescida + 1 : 0;
            if (e.seqDescida >= r.seqDescida && tempoOk(e, instante, r)) {
                novo = LEVE;
            }
        }
        if (novo != null) {
            e.estado = novo;
            e.seqSubida = 0;
            e.seqDescida = 0;
            e.ultimaMudanca = instante;
        }
        return novo;
    }

    /**
     * Avalia, em ordem, as janelas posteriores a e.ultimaJanela. Janelas com poucas amostras
     * ou passos demais são descartadas (contadores mantidos). Atualiza `e`.
     */
    public static List<Mudanca> processar(Estado e, Regras r, double mu, double sigma,
                                          List<Janela> janelas) {
        List<Mudanca> mudancas = new ArrayList<>();
        double divisor = Math.max(sigma, r.sigmaMin);
        for (Janela j : janelas) {
            if (e.ultimaJanela != null && !j.inicio.isAfter(e.ultimaJanela)) {
                continue; // já avaliada (aqui ou no servidor)
            }
            e.ultimaJanela = j.inicio;
            if (j.qtdAmostras < r.minAmostras || j.passos > r.maxPassos) {
                continue;
            }
            double z = (j.fcMedia - mu) / divisor;
            String antes = e.estado;
            String novo = passo(e, j.inicio, z, r);
            if (novo != null) {
                mudancas.add(new Mudanca(j.inicio, antes, novo, z, j.fcMedia));
            }
        }
        return mudancas;
    }

    /** Pode avisar agora? (intervalo mínimo entre avisos e "Estou bem" recente). */
    public static boolean podeAvisar(Estado e, Regras r, Instant agora, Instant suspensoAte) {
        if (suspensoAte != null && agora.isBefore(suspensoAte)) {
            return false;
        }
        return e.ultimaNotificacao == null
                || Duration.between(e.ultimaNotificacao, agora).toMinutes() >= r.cooldownNotifMin;
    }
}
