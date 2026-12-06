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

    private final String base;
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
                    + "&fim=" + URLEncoder.encode(iso(fim), "UTF-8") + "&limite=1000";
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

    // ---------- HTTP ----------

    private JSONObject requisitar(String metodo, String caminho, JSONObject corpo,
                                  boolean autenticar) throws ErroServidor {
        if (base == null || base.isEmpty()) {
            throw new ErroServidor(0, "SEM_ENDERECO", "configure o endereço do servidor");
        }
        HttpURLConnection con = null;
        try {
            con = (HttpURLConnection) new URL(base + caminho).openConnection();
            con.setRequestMethod(metodo);
            con.setConnectTimeout(10_000);
            con.setReadTimeout(40_000); // o servidor pode acionar aparelhos antes de responder
            con.setRequestProperty("Accept", "application/json");
            if (autenticar) {
                con.setRequestProperty("Authorization", "Bearer " + token);
            }
            if (corpo == null && ("POST".equals(metodo) || "PUT".equals(metodo))) {
                corpo = new JSONObject(); // POST sem corpo: envia {} (Content-Length explícito)
            }
            if (corpo != null) {
                byte[] bytes = corpo.toString().getBytes(StandardCharsets.UTF_8);
                con.setDoOutput(true);
                con.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                try (OutputStream out = con.getOutputStream()) {
                    out.write(bytes);
                }
            }
            int status = con.getResponseCode();
            InputStream in = status >= 400 ? con.getErrorStream() : con.getInputStream();
            String texto = in == null ? "" : ler(in);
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
