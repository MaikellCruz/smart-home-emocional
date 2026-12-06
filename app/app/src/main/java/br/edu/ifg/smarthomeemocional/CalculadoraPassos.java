package br.edu.ifg.smarthomeemocional;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Calcula os passos de cada amostra de FC a partir dos registros de passos do Haylou Fun.
 *
 * Fato observado (T01): o Haylou Fun grava os passos em blocos de 1 hora (ex.: 01:00 → 02:00),
 * e o total do bloco cresce a cada sincronização do relógio (lotes de ~10 a 20 min).
 *
 * Método (por diferença): o app guarda o último total visto de cada bloco ("base").
 * Na sincronização seguinte, o aumento do total (total atual − base) corresponde aos passos
 * que chegaram junto com as medições de FC novas daquele bloco, e é dividido igualmente
 * entre elas. Assim a resolução cai de 1 hora para o intervalo entre lotes (~10 a 15 min).
 *
 * Sem base (primeiro uso), usa o método proporcional: o total do bloco é espalhado pelo
 * tempo já decorrido do bloco (não pela hora inteira, que ainda não terminou).
 *
 * Classe sem dependências do Android, para poder ser testada isoladamente.
 */
public class CalculadoraPassos {

    /** Registro de passos (início, fim, total acumulado). */
    public static class Registro {
        public final Instant inicio;
        public final Instant fim;
        public final long total;

        public Registro(Instant inicio, Instant fim, long total) {
            this.inicio = inicio;
            this.fim = fim;
            this.total = total;
        }
    }

    /** Resultado: passos por instante de amostra nova e a base a gravar se o envio der certo. */
    public static class Resultado {
        public final Map<Instant, Integer> passosPorAmostra = new HashMap<>();
        public final Map<Long, Long> novaBase = new HashMap<>();
        public boolean usouProporcional;
    }

    public static final Duration JANELA = Duration.ofMinutes(10);

    /**
     * @param novas    instantes das medições de FC ainda não enviadas
     * @param registros registros de passos lidos do Health Connect
     * @param base     último total visto por bloco (chave = início do bloco em ms); vazia = sem base
     * @param agora    instante da leitura (limita o "tempo decorrido" do bloco em andamento)
     */
    public static Resultado calcular(List<Instant> novas, List<Registro> registros,
                                     Map<Long, Long> base, Instant agora) {
        Resultado r = new Resultado();
        r.novaBase.putAll(base);
        boolean temBase = !base.isEmpty();
        r.usouProporcional = !temBase;

        for (Instant t : novas) {
            r.passosPorAmostra.put(t, 0);
        }

        for (Registro reg : registros) {
            long chave = reg.inicio.toEpochMilli();
            // medições novas que caem dentro deste bloco
            List<Instant> alvos = new ArrayList<>();
            for (Instant t : novas) {
                if (!t.isBefore(reg.inicio) && t.isBefore(reg.fim)) {
                    alvos.add(t);
                }
            }

            if (!temBase) {
                for (Instant t : novas) {
                    Instant ini = inicioDaJanela(t);
                    int p = proporcional(reg, ini, ini.plus(JANELA), agora);
                    r.passosPorAmostra.merge(t, p, Integer::sum);
                }
                r.novaBase.put(chave, reg.total);
                continue;
            }

            long anterior = base.getOrDefault(chave, 0L); // bloco novo: todos os passos são novos
            long delta = Math.max(0, reg.total - anterior);
            if (alvos.isEmpty()) {
                // passos chegaram sem FC nova no bloco: guarda para o próximo lote
                // (não atualiza a base deste bloco)
                continue;
            }
            // divide o aumento igualmente; o resto vai para as primeiras medições
            long cada = delta / alvos.size();
            long resto = delta % alvos.size();
            alvos.sort(null);
            for (int i = 0; i < alvos.size(); i++) {
                int p = (int) (cada + (i < resto ? 1 : 0));
                r.passosPorAmostra.merge(alvos.get(i), p, Integer::sum);
            }
            r.novaBase.put(chave, reg.total);
        }

        // mantém só blocos recentes na base (evita crescer para sempre)
        long limite = agora.minus(Duration.ofHours(6)).toEpochMilli();
        r.novaBase.keySet().removeIf(k -> k < limite);
        return r;
    }

    /** Início da janela de 10 min alinhada ao relógio (igual à do servidor). */
    public static Instant inicioDaJanela(Instant t) {
        long seg = JANELA.getSeconds();
        long epoca = t.getEpochSecond();
        return Instant.ofEpochSecond(epoca - Math.floorMod(epoca, seg));
    }

    /**
     * Parte proporcional dos passos de um bloco que cai em [ini, fim), considerando só o
     * tempo já decorrido do bloco (até `agora`).
     */
    static int proporcional(Registro reg, Instant ini, Instant fim, Instant agora) {
        Instant fimEfetivo = reg.fim.isBefore(agora) ? reg.fim : agora;
        long duracao = Duration.between(reg.inicio, fimEfetivo).toMillis();
        if (duracao <= 0) {
            return (!reg.inicio.isBefore(ini) && reg.inicio.isBefore(fim)) ? (int) reg.total : 0;
        }
        Instant comeco = reg.inicio.isAfter(ini) ? reg.inicio : ini;
        Instant termino = fimEfetivo.isBefore(fim) ? fimEfetivo : fim;
        long sobreposicao = Duration.between(comeco, termino).toMillis();
        return sobreposicao <= 0 ? 0 : (int) Math.round(reg.total * (double) sobreposicao / duracao);
    }

    /** Base em texto para guardar nas preferências: "inicio=total;inicio=total". */
    public static String baseParaTexto(Map<Long, Long> base) {
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<Long, Long> e : base.entrySet()) {
            if (sb.length() > 0) {
                sb.append(';');
            }
            sb.append(e.getKey()).append('=').append(e.getValue());
        }
        return sb.toString();
    }

    public static Map<Long, Long> baseDeTexto(String texto) {
        Map<Long, Long> base = new HashMap<>();
        if (texto == null || texto.isEmpty()) {
            return base;
        }
        for (String par : texto.split(";")) {
            String[] kv = par.split("=");
            if (kv.length == 2) {
                try {
                    base.put(Long.parseLong(kv[0]), Long.parseLong(kv[1]));
                } catch (NumberFormatException ignorado) {
                    // ignora entrada corrompida
                }
            }
        }
        return base;
    }
}
