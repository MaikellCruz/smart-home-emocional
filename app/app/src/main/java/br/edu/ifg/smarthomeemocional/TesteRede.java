package br.edu.ifg.smarthomeemocional;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * "Testar a casa agora" (etapa 10): servidor (reencontra se o IP mudou), Home Assistant
 * (reencontra se o IP mudou) e cada aparelho. Bloqueia; vai contando o progresso.
 */
final class TesteRede {

    interface Progresso {
        void linha(String texto);
    }

    private TesteRede() {
    }

    /** Devolve true se a casa toda respondeu. */
    static boolean rodar(Config config, Progresso p) {
        String antes = config.getUrlServidor();
        Reconexao.liberar();
        ClienteServidor cliente = ClienteServidor.de(config);
        try {
            p.linha("✓ Procurei no endereço salvo (" + semHttp(antes) + ")");
            JSONObject info = cliente.servidor();
            if (!cliente.getBase().equals(antes)) {
                p.linha("✓ Achei o " + info.optString("nome") + " nesta rede (" + semHttp(cliente.getBase()) + ")");
            } else {
                p.linha("✓ Servidor " + info.optString("nome") + " respondendo");
            }
        } catch (ErroServidor e) {
            p.linha("✗ Não achei o servidor. O computador está ligado e no mesmo Wi-Fi?");
            return false;
        }
        boolean tudo = true;
        try {
            JSONObject ha = cliente.reencontrarHa();
            p.linha((ha.optBoolean("ok") ? "✓ " : "✗ ") + ha.optString("mensagem"));
            tudo = ha.optBoolean("ok");
            JSONArray aparelhos = cliente.situacaoCasa().optJSONArray("aparelhos");
            for (int i = 0; aparelhos != null && i < aparelhos.length(); i++) {
                JSONObject a = aparelhos.optJSONObject(i);
                boolean ok = a.optBoolean("ok");
                tudo &= ok;
                p.linha((ok ? "✓ " : "✗ ") + a.optString("nome") + (ok ? " respondendo"
                        : " sem resposta: confira se a rede nova tem o mesmo nome e senha, em 2,4 GHz"));
            }
        } catch (ErroServidor e) {
            p.linha("✗ " + e.paraUsuario());
            return false;
        }
        return tudo;
    }

    static String semHttp(String url) {
        return url == null ? "" : url.replace("http://", "");
    }
}
