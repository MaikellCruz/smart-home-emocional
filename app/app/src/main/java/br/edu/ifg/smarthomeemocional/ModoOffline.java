package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Modo sem servidor (etapa 10).
 *
 * A cada contato com o servidor, o app guarda o "pacote": regras, calibração (mu e sigma),
 * estado atual e a última janela avaliada. Sem servidor, as mesmas regras (MotorLocal) rodam
 * aqui sobre os dados do Health Connect: o celular avisa sozinho, com Respirar e Tocar áudio,
 * e guarda o episódio na FilaOffline. Luz e ar só voltam a agir com o servidor.
 */
public final class ModoOffline {

    /** Olha no máximo isso para trás ao avaliar sem servidor. */
    static final Duration HORIZONTE = Duration.ofHours(3);
    static final Duration PAUSA_ESTOU_BEM = Duration.ofMinutes(30);
    private static final Object TRAVA = new Object();

    private ModoOffline() {
    }

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences("offline", Context.MODE_PRIVATE);
    }

    // ---------- pacote vindo do servidor ----------

    /** Guarda o pacote e alinha o estado local ao do servidor. */
    public static void guardarPacote(Context c, JSONObject pacote) {
        synchronized (TRAVA) {
            MotorLocal.Estado e = new MotorLocal.Estado();
            e.estado = pacote.optString("estado", MotorLocal.NORMAL);
            e.seqSubida = pacote.optInt("seq_subida");
            e.seqDescida = pacote.optInt("seq_descida");
            e.ultimaMudanca = instante(pacote, "ultima_mudanca");
            e.ultimaNotificacao = instante(pacote, "ultima_notificacao");
            e.ultimaJanela = instante(pacote, "ultima_janela");
            prefs(c).edit().putString("pacote", pacote.toString())
                    .putString("estado", estadoParaTexto(e))
                    .remove("suspenso_ate").apply();
        }
    }

    static JSONObject pacote(Context c) {
        try {
            String t = prefs(c).getString("pacote", "");
            return t.isEmpty() ? null : new JSONObject(t);
        } catch (JSONException e) {
            return null;
        }
    }

    public static boolean calibrado(Context c) {
        JSONObject p = pacote(c);
        return p != null && p.optBoolean("calibrado");
    }

    static MotorLocal.Regras regras(JSONObject pacote) {
        MotorLocal.Regras r = new MotorLocal.Regras();
        JSONObject j = pacote.optJSONObject("regras");
        if (j == null) {
            return r;
        }
        r.janelaMin = j.optInt("janela_min", r.janelaMin);
        r.minAmostras = j.optInt("min_amostras", r.minAmostras);
        r.maxPassos = j.optInt("max_passos", r.maxPassos);
        r.sigmaMin = j.optDouble("sigma_min", r.sigmaMin);
        r.zLeve = j.optDouble("z_leve", r.zLeve);
        r.zElevado = j.optDouble("z_elevado", r.zElevado);
        r.zSaidaLeve = j.optDouble("z_saida_leve", r.zSaidaLeve);
        r.zSaidaElevado = j.optDouble("z_saida_elevado", r.zSaidaElevado);
        r.seqSubida = j.optInt("seq_subida", r.seqSubida);
        r.seqDescida = j.optInt("seq_descida", r.seqDescida);
        r.tempoMinMudancaMin = j.optInt("tempo_min_mudanca_min", r.tempoMinMudancaMin);
        r.cooldownNotifMin = j.optInt("cooldown_notif_min", r.cooldownNotifMin);
        return r;
    }

    // ---------- avaliação no celular ----------

    /** Resultado de uma avaliação local (para a tela e para o Sincronizador). */
    public static class Resultado {
        public String estado = MotorLocal.NORMAL;
        public boolean calibrado;
        public int fcUltima;
        public Instant momentoUltima;
        public double mu;
        public int mudancas;
        public boolean avisou;
    }

    /** Lê o Health Connect, aplica as regras e avisa se precisar. Bloqueia. */
    public static Resultado avaliarAgora(Context c) throws Exception {
        synchronized (TRAVA) {
            Resultado res = new Resultado();
            JSONObject p = pacote(c);
            MotorLocal.Estado e = lerEstado(c);
            res.estado = e.estado;
            if (p == null || !p.optBoolean("calibrado")) {
                return res;
            }
            res.calibrado = true;
            res.mu = p.optDouble("mu");
            MotorLocal.Regras r = regras(p);
            Instant agora = Instant.now();
            Instant inicio = agora.minus(HORIZONTE);
            if (e.ultimaJanela != null && e.ultimaJanela.isAfter(inicio)) {
                inicio = e.ultimaJanela;
            }

            LeitorHealthConnect leitor = new LeitorHealthConnect(c);
            if (!leitor.disponivel() || !leitor.temPermissoesDeLeitura()) {
                return res;
            }
            List<Amostra> medicoes = leitor.lerMedicoesFc(inicio, agora);
            List<CalculadoraPassos.Registro> registros = leitor.lerRegistrosPassos(inicio, agora);
            List<Instant> momentos = new ArrayList<>();
            List<Integer> fcs = new ArrayList<>();
            Map<Instant, Integer> passos = new HashMap<>();
            Duration dur = Duration.ofMinutes(r.janelaMin);
            for (Amostra a : medicoes) {
                momentos.add(a.momento);
                fcs.add(a.fcBpm);
                Instant ini = MotorLocal.inicioDaJanela(a.momento, r.janelaMin);
                if (!passos.containsKey(ini)) {
                    int soma = 0;
                    for (CalculadoraPassos.Registro reg : registros) {
                        soma += CalculadoraPassos.proporcional(reg, ini, ini.plus(dur), agora);
                    }
                    passos.put(ini, soma);
                }
            }
            if (!medicoes.isEmpty()) {
                Amostra u = medicoes.get(medicoes.size() - 1);
                res.fcUltima = u.fcBpm;
                res.momentoUltima = u.momento;
                prefs(c).edit().putInt("ultima_fc", u.fcBpm)
                        .putLong("ultima_fc_em", u.momento.toEpochMilli()).apply();
            }
            List<MotorLocal.Janela> janelas = MotorLocal.montarJanelas(momentos, fcs, passos,
                    r.janelaMin, agora);
            List<MotorLocal.Mudanca> mudancas = MotorLocal.processar(e, r, res.mu,
                    p.optDouble("sigma"), janelas);
            res.mudancas = mudancas.size();
            res.estado = e.estado;

            MotorLocal.Mudanca ultimaSubida = null;
            for (MotorLocal.Mudanca m : mudancas) {
                if (m.subiu()) {
                    ultimaSubida = m;
                    try {
                        FilaOffline.adicionar(c, "EPISODIO", m.instante, new JSONObject()
                                .put("estado", m.para).put("de", m.de)
                                .put("fc", Math.round(m.fc)).put("z", Math.round(m.z * 100) / 100.0)
                                .put("origem", "celular"));
                    } catch (JSONException ignorada) {
                        // não acontece com valores simples
                    }
                }
            }
            // avisa só se ainda está acima do normal e a subida é recente
            if (ultimaSubida != null && MotorLocal.nivel(e.estado) > 0
                    && Duration.between(ultimaSubida.instante, agora).toMinutes() <= 40
                    && MotorLocal.podeAvisar(e, r, agora, suspensoAte(c))) {
                Notificador.mostrarLocal(c, e.estado);
                e.ultimaNotificacao = agora;
                res.avisou = true;
            }
            prefs(c).edit().putString("estado", estadoParaTexto(e)).apply();
            return res;
        }
    }

    // ---------- "Estou bem" / "Estou estressado" sem servidor ----------

    public static void registrarRelato(Context c, String tipo) {
        Instant agora = Instant.now();
        try {
            FilaOffline.adicionar(c, "AUTORRELATO", agora, new JSONObject().put("tipo", tipo));
        } catch (JSONException ignorada) {
            // não acontece
        }
        synchronized (TRAVA) {
            MotorLocal.Estado e = lerEstado(c);
            SharedPreferences.Editor ed = prefs(c).edit();
            if ("BEM".equals(tipo)) {
                e.estado = MotorLocal.NORMAL;
                ed.putLong("suspenso_ate", agora.plus(PAUSA_ESTOU_BEM).toEpochMilli());
            } else if (MotorLocal.nivel(e.estado) == 0) {
                e.estado = MotorLocal.LEVE;
            }
            e.seqSubida = 0;
            e.seqDescida = 0;
            e.ultimaMudanca = agora;
            ed.putString("estado", estadoParaTexto(e)).apply();
        }
    }

    static Instant suspensoAte(Context c) {
        long ms = prefs(c).getLong("suspenso_ate", -1);
        return ms < 0 ? null : Instant.ofEpochMilli(ms);
    }

    // ---------- para a tela inicial ----------

    /** Mesmo formato de GET /v1/estado, com "offline": true. */
    public static JSONObject estadoParaTela(Context c) {
        JSONObject j = new JSONObject();
        try {
            JSONObject p = pacote(c);
            MotorLocal.Estado e = lerEstado(c);
            j.put("offline", true);
            j.put("estado", e.estado);
            j.put("calibrado", p != null && p.optBoolean("calibrado"));
            j.put("consentimento", true);
            j.put("episodio_em_andamento", false);
            j.put("ajustes_ativos", new JSONArray());
            if (p != null && p.optBoolean("calibrado")) {
                j.put("padrao_bpm", p.optDouble("mu"));
                j.put("linha_base_desde", p.optString("linha_base_desde", ""));
            }
            long em = prefs(c).getLong("ultima_fc_em", -1);
            if (em > 0) {
                j.put("ultima_amostra", new JSONObject()
                        .put("fc_bpm", prefs(c).getInt("ultima_fc", 0))
                        .put("momento", ClienteServidor.iso(Instant.ofEpochMilli(em))));
            }
        } catch (JSONException ignorada) {
            // valores simples
        }
        return j;
    }

    // ---------- estado guardado ----------

    static MotorLocal.Estado lerEstado(Context c) {
        MotorLocal.Estado e = new MotorLocal.Estado();
        try {
            JSONObject j = new JSONObject(prefs(c).getString("estado", "{}"));
            e.estado = j.optString("estado", MotorLocal.NORMAL);
            e.seqSubida = j.optInt("seq_subida");
            e.seqDescida = j.optInt("seq_descida");
            e.ultimaMudanca = instante(j, "ultima_mudanca");
            e.ultimaNotificacao = instante(j, "ultima_notificacao");
            e.ultimaJanela = instante(j, "ultima_janela");
        } catch (JSONException ignorada) {
            // estado vazio
        }
        return e;
    }

    private static String estadoParaTexto(MotorLocal.Estado e) {
        JSONObject j = new JSONObject();
        try {
            j.put("estado", e.estado).put("seq_subida", e.seqSubida).put("seq_descida", e.seqDescida);
            if (e.ultimaMudanca != null) {
                j.put("ultima_mudanca", e.ultimaMudanca.toString());
            }
            if (e.ultimaNotificacao != null) {
                j.put("ultima_notificacao", e.ultimaNotificacao.toString());
            }
            if (e.ultimaJanela != null) {
                j.put("ultima_janela", e.ultimaJanela.toString());
            }
        } catch (JSONException ignorada) {
            // valores simples
        }
        return j.toString();
    }

    /** Aceita "2026-12-06T14:00:00Z" e "2026-12-06T14:00:00-03:00"; null se vazio. */
    static Instant instante(JSONObject j, String chave) {
        if (j == null || j.isNull(chave)) {
            return null;
        }
        String t = j.optString(chave, "");
        if (t.isEmpty()) {
            return null;
        }
        try {
            return OffsetDateTime.parse(t).toInstant();
        } catch (Exception e) {
            try {
                return Instant.parse(t);
            } catch (Exception e2) {
                return null;
            }
        }
    }
}
