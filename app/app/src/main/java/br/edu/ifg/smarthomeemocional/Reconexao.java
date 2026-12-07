package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.os.SystemClock;

import java.util.List;

/**
 * Reencontra o servidor quando o IP dele muda (troca de Wi-Fi, roteamento do celular).
 *
 * O ClienteServidor chama reencontrar() quando nem consegue abrir a conexão. O app procura
 * na rede o servidor com a MESMA identidade, grava o endereço novo e repete o pedido uma vez.
 * Para não travar cada pedido quando o servidor está mesmo desligado, só procura de novo
 * depois de INTERVALO_MS.
 */
public final class Reconexao {

    static final long INTERVALO_MS = 20_000;
    static final long TEMPO_PROCURA_MS = 4_000;

    private static Context contexto;
    private static long ultimaTentativa = -INTERVALO_MS;

    private Reconexao() {
    }

    /** Chamado uma vez pelo App. */
    static void iniciar(Context c) {
        contexto = c.getApplicationContext();
    }

    /** Devolve a URL nova (já gravada) ou null se não achou outro endereço. Bloqueia ~4 s. */
    static synchronized String reencontrar(String urlAtual) {
        if (contexto == null) {
            return null;
        }
        long agora = SystemClock.elapsedRealtime();
        if (agora - ultimaTentativa < INTERVALO_MS) {
            return null;
        }
        ultimaTentativa = agora;
        Descoberta.Achado achado = procurarOMesmo(contexto, TEMPO_PROCURA_MS);
        if (achado == null || achado.url().equals(urlAtual)) {
            return null;
        }
        return achado.url();
    }

    /** Procura o servidor salvo; grava o endereço (e a identidade, se ainda não tinha). */
    static Descoberta.Achado procurarOMesmo(Context c, long tempoMs) {
        Config config = new Config(c);
        String id = config.getServidorId();
        List<Descoberta.Achado> achados = Descoberta.procurar(c, tempoMs);
        Descoberta.Achado escolhido = null;
        for (Descoberta.Achado a : achados) {
            if (!id.isEmpty() && id.equals(a.id)) {
                escolhido = a;
            }
        }
        if (escolhido == null && id.isEmpty() && achados.size() == 1) {
            escolhido = achados.get(0); // instalação antiga, sem identidade guardada
        }
        if (escolhido != null) {
            config.atualizarUrl(escolhido.url());
            if (id.isEmpty()) {
                config.setServidor(escolhido.id, escolhido.nome);
            }
        }
        return escolhido;
    }

    /** Chamado a cada resposta do servidor: guarda o último contato. */
    static void contatou() {
        if (contexto != null) {
            new Config(contexto).setUltimoContato(java.time.Instant.now());
        }
    }

    /** Permite procurar de novo já (botão "Testar agora"). */
    static synchronized void liberar() {
        ultimaTentativa = -INTERVALO_MS;
    }
}
