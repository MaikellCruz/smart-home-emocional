package br.edu.ifg.smarthomeemocional;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;

/**
 * Cliente da API do servidor (contrato da seção 8 da especificação).
 * Usa só bibliotecas do Android (HttpURLConnection e org.json). Chame fora da thread principal.
 */
public class ClienteServidor {

    private String base;
    private final String token;

    public ClienteServidor(String urlBase, String token) {
        this.base = urlBase;
        this.token = token;
    }

    public static ClienteServidor de(Config config) {
        return new ClienteServidor(config.getUrlServidor(), config.getToken());
    }

    /** Data e hora com o fuso do celular, ex.: 2026-12-04T14:02:00-03:00. */
    public static String iso(Instant instante) {
        return OffsetDateTime.ofInstant(instante.truncatedTo(ChronoUnit.SECONDS),
                ZoneId.systemDefault()).toString();
    }

    // ---------- endpoints ----------

    /** GET /v1/saude (sem token): testa se o endereço está certo. */
    public JSONObject saude() throws ErroServidor {
        return requisitar("GET", "/v1/saude", null, false);
    }

    /** POST /v1/consentimento. */
    public JSONObject consentimento(boolean aceito) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/consentimento",
                    new JSONObject().put("aceito", aceito), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** POST /v1/amostras: envia até 500 amostras e devolve a resposta completa. */
    public JSONObject enviarAmostras(List<Amostra> amostras) throws ErroServidor {
        try {
            JSONArray lista = new JSONArray();
            for (Amostra a : amostras) {
                lista.put(new JSONObject()
                        .put("momento", iso(a.momento))
                        .put("fc_bpm", a.fcBpm)
                        .put("passos", a.passos));
            }
            JSONObject corpo = new JSONObject()
                    .put("lote_id", UUID.randomUUID().toString())
                    .put("enviado_em", iso(Instant.now()))
                    .put("amostras", lista);
            return requisitar("POST", "/v1/amostras", corpo, true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** GET /v1/estado: dados do painel. */
    public JSONObject estado() throws ErroServidor {
        return requisitar("GET", "/v1/estado", null, true);
    }

    /** POST /v1/autorrelato com tipo BEM ou ESTRESSADO, no instante atual. */
    public JSONObject autorrelato(String tipo) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/autorrelato", new JSONObject()
                    .put("tipo", tipo).put("momento", iso(Instant.now())), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    public JSONObject lerPreferencias() throws ErroServidor {
        return requisitar("GET", "/v1/preferencias", null, true);
    }

    public JSONObject gravarPreferencias(JSONObject prefs) throws ErroServidor {
        return requisitar("PUT", "/v1/preferencias", prefs, true);
    }

    public JSONObject lerRegras() throws ErroServidor {
        return requisitar("GET", "/v1/regras", null, true);
    }

    public JSONObject gravarRegras(JSONObject regras) throws ErroServidor {
        return requisitar("PUT", "/v1/regras", regras, true);
    }

    /** GET /v1/calibracao: linha de base vigente. */
    public JSONObject linhaDeBase() throws ErroServidor {
        return requisitar("GET", "/v1/calibracao", null, true);
    }

    /** POST /v1/calibracao: calcula a linha de base com o período de repouso informado. */
    public JSONObject calibrar(Instant inicio, Instant fim) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/calibracao", new JSONObject()
                    .put("inicio", iso(inicio)).put("fim", iso(fim)), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    public JSONObject historico(Instant inicio, Instant fim) throws ErroServidor {
        try {
            String q = "?inicio=" + URLEncoder.encode(iso(inicio), "UTF-8")
                    + "&fim=" + URLEncoder.encode(iso(fim), "UTF-8") + "&limite=2000";
            return requisitar("GET", "/v1/historico" + q, null, true);
        } catch (java.io.UnsupportedEncodingException e) {
            throw new ErroServidor(0, "URL", e.getMessage());
        }
    }

    /** POST /v1/episodios/atual/restaurar ("Desfazer ambiente"). */
    public JSONObject desfazerAmbiente() throws ErroServidor {
        return requisitar("POST", "/v1/episodios/atual/restaurar", null, true);
    }

    /** DELETE /v1/dados (LGPD). */
    public JSONObject excluirDados() throws ErroServidor {
        return requisitar("DELETE", "/v1/dados", null, true);
    }

    /** POST /v1/demo/estado (só funciona com MODO_DEMONSTRACAO=true no servidor). */
    public JSONObject demoEstado(String estado) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/demo/estado",
                    new JSONObject().put("estado", estado), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** POST /v1/episodios/{id}/feedback: resposta a "A casa ajudou?". */
    public JSONObject responderFeedback(long episodioId, boolean ajudou) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/episodios/" + episodioId + "/feedback",
                    new JSONObject().put("ajudou", ajudou), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** GET /v1/silencio: {ativo, inicio "HH:MM", fim "HH:MM"}. */
    public JSONObject lerSilencio() throws ErroServidor {
        return requisitar("GET", "/v1/silencio", null, true);
    }

    public JSONObject gravarSilencio(boolean ativo, String inicio, String fim) throws ErroServidor {
        try {
            return requisitar("PUT", "/v1/silencio", new JSONObject()
                    .put("ativo", ativo).put("inicio", inicio).put("fim", fim), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** GET /v1/dados/exportar (LGPD, portabilidade): tudo o que o servidor guarda. */
    public JSONObject exportarDados() throws ErroServidor {
        return requisitar("GET", "/v1/dados/exportar", null, true);
    }

    // ---------- assistente de primeira configuração ----------

    /** GET /v1/casa/ha: {configurado, url, origem}. Também serve para testar o código de acesso. */
    public JSONObject lerHa() throws ErroServidor {
        return requisitar("GET", "/v1/casa/ha", null, true);
    }

    /** PUT /v1/casa/ha: o servidor testa o endereço e a chave antes de guardar. */
    public JSONObject gravarHa(String url, String chave) throws ErroServidor {
        try {
            return requisitar("PUT", "/v1/casa/ha",
                    new JSONObject().put("url", url).put("token", chave), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** GET /v1/casa/aparelhos: {aparelhos:[{entity_id,nome,tipo,disponivel}], escolhidos}. */
    public JSONObject aparelhos() throws ErroServidor {
        return requisitar("GET", "/v1/casa/aparelhos", null, true);
    }

    /** PUT /v1/casa/aparelhos: LUZ/AR/VOZ → entity_id ou null. */
    public JSONObject escolherAparelhos(JSONObject escolha) throws ErroServidor {
        return requisitar("PUT", "/v1/casa/aparelhos", escolha, true);
    }

    /** POST /v1/casa/aparelhos/testar: pisca a luz, faz a Alexa falar ou lê o ar. */
    public JSONObject testarAparelho(String tipo, String entityId) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/casa/aparelhos/testar",
                    new JSONObject().put("tipo", tipo).put("entity_id", entityId), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    // ---------- conta e login (etapa 9) ----------

    static String nomeDoAparelho() {
        String m = android.os.Build.MODEL;
        String f = android.os.Build.MANUFACTURER;
        return (m.toLowerCase().startsWith(f.toLowerCase()) ? m : f + " " + m).trim();
    }

    private static JSONObject json(Object... pares) throws ErroServidor {
        try {
            JSONObject j = new JSONObject();
            for (int i = 0; i < pares.length; i += 2) {
                j.put((String) pares[i], pares[i + 1]);
            }
            return j;
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    /** GET /v1/conta/estado (público): {existe, google_disponivel, google_client_id}. */
    public JSONObject contaEstado() throws ErroServidor {
        return requisitar("GET", "/v1/conta/estado", null, false);
    }

    /** Cria a primeira conta; exige o código de acesso do servidor como token atual. */
    public JSONObject criarConta(String nome, String email, String senha) throws ErroServidor {
        return requisitar("POST", "/v1/conta/criar", json("nome", nome, "email", email,
                "senha", senha, "aparelho", nomeDoAparelho()), true);
    }

    public JSONObject entrar(String email, String senha) throws ErroServidor {
        return requisitar("POST", "/v1/conta/entrar", json("email", email, "senha", senha,
                "aparelho", nomeDoAparelho()), false);
    }

    public JSONObject recuperarComCodigo(String email, String codigo, String nova) throws ErroServidor {
        return requisitar("POST", "/v1/conta/recuperar/codigo", json("email", email, "codigo", codigo,
                "nova_senha", nova, "aparelho", nomeDoAparelho()), false);
    }

    public JSONObject recuperarComGoogle(String idToken, String nova) throws ErroServidor {
        return requisitar("POST", "/v1/conta/recuperar/google", json("id_token", idToken,
                "nova_senha", nova, "aparelho", nomeDoAparelho()), false);
    }

    public JSONObject lerConta() throws ErroServidor {
        return requisitar("GET", "/v1/conta", null, true);
    }

    public JSONObject trocarSenha(String atual, String nova) throws ErroServidor {
        return requisitar("POST", "/v1/conta/senha", json("senha_atual", atual, "nova_senha", nova), true);
    }

    public JSONObject novosCodigos(String senha) throws ErroServidor {
        return requisitar("POST", "/v1/conta/codigos", json("senha", senha), true);
    }

    public JSONObject vincularGoogle(String idToken) throws ErroServidor {
        return requisitar("POST", "/v1/conta/google", json("id_token", idToken), true);
    }

    public JSONObject desvincularGoogle() throws ErroServidor {
        return requisitar("DELETE", "/v1/conta/google", null, true);
    }

    public JSONObject encerrarSessao(long id) throws ErroServidor {
        return requisitar("DELETE", "/v1/conta/sessoes/" + id, null, true);
    }

    public JSONObject sair() throws ErroServidor {
        return requisitar("POST", "/v1/conta/sair", null, true);
    }

    // ---------- etapa 10: rede, Home Assistant e modo offline ----------

    /** GET /v1/servidor (sem token): identidade e nome do servidor. */
    public JSONObject servidor() throws ErroServidor {
        return requisitar("GET", "/v1/servidor", null, false);
    }

    /** POST /v1/pareamento/codigo (sem token): troca o código de 6 dígitos pelo acesso. */
    public JSONObject parear(String codigo, String aparelho) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/pareamento/codigo", new JSONObject()
                    .put("codigo", codigo).put("aparelho", aparelho), false);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    public JSONObject procurarHa() throws ErroServidor {
        return requisitar("GET", "/v1/casa/ha/procurar", null, true);
    }

    /** Devolve {"endereco": página de login do Home Assistant}. */
    public JSONObject entrarHa(String url) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/casa/ha/entrar", new JSONObject().put("url", url), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    public JSONObject reencontrarHa() throws ErroServidor {
        return requisitar("POST", "/v1/casa/ha/reencontrar", null, true);
    }

    public JSONObject situacaoCasa() throws ErroServidor {
        return requisitar("GET", "/v1/casa/situacao", null, true);
    }

    public JSONObject pacoteOffline() throws ErroServidor {
        return requisitar("GET", "/v1/offline/pacote", null, true);
    }

    public JSONObject enviarItensOffline(JSONArray itens) throws ErroServidor {
        try {
            return requisitar("POST", "/v1/offline/itens", new JSONObject().put("itens", itens), true);
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", e.getMessage());
        }
    }

    public String getBase() {
        return base;
    }

    // ---------- HTTP ----------

    private JSONObject requisitar(String metodo, String caminho, JSONObject corpo,
                                  boolean autenticar) throws ErroServidor {
        try {
            return tentar(metodo, caminho, corpo, autenticar);
        } catch (SemConexao e) {
            // Etapa 10: nem abriu a conexão. O IP do servidor pode ter mudado (outra rede):
            // procura o mesmo servidor na rede e repete UMA vez no endereço novo.
            String nova = Reconexao.reencontrar(base);
            if (nova != null) {
                base = nova;
                try {
                    return tentar(metodo, caminho, corpo, autenticar);
                } catch (SemConexao e2) {
                    throw e2.erro;
                }
            }
            throw e.erro;
        }
    }

    /** Falha antes de conectar: seguro repetir (o servidor não recebeu nada). */
    private static class SemConexao extends Exception {
        final ErroServidor erro;

        SemConexao(ErroServidor erro) {
            this.erro = erro;
        }
    }

    private JSONObject tentar(String metodo, String caminho, JSONObject corpo,
                              boolean autenticar) throws ErroServidor, SemConexao {
        if (base == null || base.isEmpty()) {
            throw new ErroServidor(0, "SEM_ENDERECO", "configure o endereço do servidor");
        }
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(base + caminho).openConnection();
            con.setRequestMethod(metodo);
            con.setConnectTimeout(6_000);
            con.setReadTimeout(40_000); // o servidor pode acionar aparelhos antes de responder
            con.setRequestProperty("Accept", "application/json");
            if (autenticar) {
                con.setRequestProperty("Authorization", "Bearer " + token);
            }
            if (corpo == null && ("POST".equals(metodo) || "PUT".equals(metodo))) {
                corpo = new JSONObject(); // POST sem corpo: envia {} (Content-Length explícito)
            }
            byte[] bytes = null;
            if (corpo != null) {
                bytes = corpo.toString().getBytes(StandardCharsets.UTF_8);
                con.setDoOutput(true);
                con.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            }
            try {
                con.connect();
            } catch (IOException e) {
                throw new SemConexao(new ErroServidor(0, "REDE",
                        e.getClass().getSimpleName() + ": " + e.getMessage()));
            }
            if (bytes != null) {
                try (OutputStream out = con.getOutputStream()) {
                    out.write(bytes);
                }
            }
            int status = con.getResponseCode();
            InputStream in = status >= 400 ? con.getErrorStream() : con.getInputStream();
            String texto = in == null ? "" : ler(in);
            Reconexao.contatou();
            if (status >= 400) {
                throw erroDaApi(status, texto);
            }
            return texto.isEmpty() ? new JSONObject() : new JSONObject(texto);
        } catch (IOException e) {
            throw new ErroServidor(0, "REDE", e.getClass().getSimpleName() + ": " + e.getMessage());
        } catch (JSONException e) {
            throw new ErroServidor(0, "JSON", "resposta inválida do servidor");
        } finally {
            if (con != null) {
                con.disconnect();
            }
        }
    }

    private static ErroServidor erroDaApi(int status, String texto) {
        try {
            JSONObject erro = new JSONObject(texto).getJSONObject("erro");
            return new ErroServidor(status, erro.optString("codigo", "ERRO"),
                    erro.optString("mensagem", texto));
        } catch (JSONException e) {
            return new ErroServidor(status, "ERRO", texto);
        }
    }

    private static String ler(InputStream in) throws IOException {
        try (InputStream entrada = in; ByteArrayOutputStream buf = new ByteArrayOutputStream()) {
            byte[] bloco = new byte[4096];
            int n;
            while ((n = entrada.read(bloco)) != -1) {
                buf.write(bloco, 0, n);
            }
            return buf.toString(StandardCharsets.UTF_8.name());
        }
    }
}
