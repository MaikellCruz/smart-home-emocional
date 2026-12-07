package br.edu.ifg.smarthomeemocional;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;

/**
 * Um ciclo de sincronização: lê o Health Connect e envia ao servidor.
 *
 * Decisão de projeto: o próprio Health Connect funciona como fila. O app lê sempre
 * desde o último envio bem-sucedido, com uma sobreposição de 60 min (o relógio
 * sincroniza em lotes e grava amostras com horário passado). Se o envio falha, o marco
 * não avança e o próximo ciclo lê de novo. O servidor descarta repetidas (idempotência),
 * então nenhuma amostra se perde e nenhuma é contada duas vezes.
 *
 * Passos: calculados por diferença entre lotes (ver CalculadoraPassos). A base de passos
 * só é gravada junto com o marco, depois que o servidor confirmou o envio.
 */
public class Sincronizador {

    static final Duration SOBREPOSICAO = Duration.ofMinutes(60);
    static final Duration PRIMEIRA_LEITURA = Duration.ofHours(24);
    static final int MAX_POR_LOTE = 500;

    /** Resultado de um ciclo, para a tela e para a notificação (etapa 6). */
    public static class Resultado {
        public int lidas;
        public int recebidas;
        public int duplicadas;
        public JSONObject ultimaResposta; // resposta completa do último lote (ou null)
        public String resumo;
        /** Etapa 10: sem servidor, avaliado no celular. */
        public boolean offline;
        public ModoOffline.Resultado local;
        public int itensEnviados;
    }

    private final Context contexto;
    private final Config config;

    public Sincronizador(Context contexto) {
        this.contexto = contexto.getApplicationContext();
        this.config = new Config(contexto);
    }

    private static final Object TRAVA = new Object();

    /** Executa um ciclo. Bloqueia: chame fora da thread principal. */
    public Resultado executar() throws Exception {
        // botão e tarefa automática não podem rodar ao mesmo tempo (a base de passos é única)
        synchronized (TRAVA) {
            return executarSemTrava();
        }
    }

    private Resultado executarSemTrava() throws Exception {
        LeitorHealthConnect leitor = new LeitorHealthConnect(contexto);
        if (!leitor.disponivel()) {
            throw new IllegalStateException("Health Connect indisponível neste aparelho");
        }
        if (!leitor.temPermissoesDeLeitura()) {
            throw new IllegalStateException("Sem permissão para ler FC e passos");
        }

        Instant agora = Instant.now();
        Instant ultimo = config.getUltimoEnvio();
        Instant inicio = (ultimo == null) ? agora.minus(PRIMEIRA_LEITURA) : ultimo.minus(SOBREPOSICAO);

        LeitorHealthConnect.Leitura leitura = leitor.lerParaEnvio(
                inicio, agora, config.getUltimaAmostraEnviada(), config.getBasePassos());
        List<Amostra> amostras = leitura.amostras;
        ClienteServidor cliente = ClienteServidor.de(config);
        Resultado r = new Resultado();
        r.lidas = amostras.size();

        // Envia em lotes de até 500. Lista vazia também é enviada: devolve o estado atual.
        // Etapa 10: sem servidor (nem achado de novo na rede), avalia no celular. O marco não
        // avança: as mesmas medições vão para o servidor quando ele voltar.
        try {
            enviarLotes(cliente, amostras, r);
        } catch (ErroServidor e) {
            if (!e.semConexao()) {
                throw e;
            }
            r.offline = true;
            r.local = ModoOffline.avaliarAgora(contexto);
            r.resumo = "Sem conexão com o servidor às " + hora(Instant.now())
                    + ". Avaliado no celular: " + r.local.estado
                    + (r.local.avisou ? " (aviso mostrado)" : "")
                    + ". Itens guardados para enviar: " + FilaOffline.tamanho(contexto);
            config.setUltimoResumo(r.resumo);
            return r;
        }

        // só avança depois que todos os lotes deram certo
        config.confirmarEnvio(agora, leitura.ultimaNova, leitura.passos.novaBase);
        // Etapa 10: entrega o que ficou guardado no celular e atualiza o pacote do modo offline
        try {
            r.itensEnviados = FilaOffline.enviar(contexto, cliente);
            ModoOffline.guardarPacote(contexto, cliente.pacoteOffline());
        } catch (ErroServidor ignorada) {
            // tenta de novo no próximo ciclo
        }
        r.resumo = montarResumo(r, amostras)
                + (leitura.passos.usouProporcional
                ? "\n(passos: primeira leitura, estimativa proporcional)" : "")
                + (r.itensEnviados > 0 ? "\nItens do celular enviados: " + r.itensEnviados : "");
        config.setUltimoResumo(r.resumo);
        // RF05: mostra a notificação que o servidor mandou (se deve_notificar = true)
        Notificador.mostrarSeHouver(contexto, r.ultimaResposta);
        return r;
    }

    private void enviarLotes(ClienteServidor cliente, List<Amostra> amostras, Resultado r)
            throws ErroServidor {
        int i = 0;
        do {
            List<Amostra> lote = new ArrayList<>(
                    amostras.subList(i, Math.min(i + MAX_POR_LOTE, amostras.size())));
            JSONObject resposta = cliente.enviarAmostras(lote);
            r.recebidas += resposta.optInt("recebidas");
            r.duplicadas += resposta.optInt("duplicadas");
            r.ultimaResposta = resposta;
            i += MAX_POR_LOTE;
        } while (i < amostras.size());
    }

    private static String hora(Instant t) {
        return LocalTime.ofInstant(t, ZoneId.systemDefault())
                .format(DateTimeFormatter.ofPattern("HH:mm:ss"));
    }

    private static String montarResumo(Resultado r, List<Amostra> amostras) {
        StringBuilder sb = new StringBuilder();
        sb.append("Sincronizado às ").append(hora(Instant.now())).append('\n');
        sb.append("Lidas: ").append(r.lidas).append(" | novas no servidor: ")
                .append(r.recebidas).append(" | repetidas: ").append(r.duplicadas).append('\n');
        if (!amostras.isEmpty()) {
            Amostra u = amostras.get(amostras.size() - 1);
            sb.append("Última amostra: ").append(hora(u.momento)).append(" — ")
                    .append(u.fcBpm).append(" bpm, ").append(u.passos).append(" passos\n");
        }
        JSONObject resp = r.ultimaResposta;
        if (resp != null) {
            sb.append("Estado: ").append(resp.optString("estado"));
            if (resp.optBoolean("mudou")) {
                sb.append(" (antes: ").append(resp.optString("estado_anterior")).append(')');
            }
            if (!resp.isNull("z")) {
                sb.append(" | z = ").append(resp.optDouble("z"));
            }
            sb.append('\n');
            JSONArray acoes = resp.optJSONArray("acoes");
            if (acoes != null) {
                for (int k = 0; k < acoes.length(); k++) {
                    JSONObject a = acoes.optJSONObject(k);
                    sb.append("Ação ").append(a.optString("tipo")).append(": ")
                            .append(a.optString("status"));
                    String detalhe = a.isNull("erro") ? a.optString("motivo", "") : a.optString("erro");
                    if (!detalhe.isEmpty() && !"null".equals(detalhe)) {
                        sb.append(" — ").append(detalhe);
                    }
                    sb.append('\n');
                }
            }
        }
        return sb.toString().trim();
    }
}
