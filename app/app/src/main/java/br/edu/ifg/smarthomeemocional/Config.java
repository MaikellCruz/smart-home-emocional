package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.SharedPreferences;

import java.time.Instant;

/**
 * Configurações e estado do app, guardados no armazenamento privado do aplicativo.
 * LIMITAÇÃO: o token fica em SharedPreferences privadas (protegidas pelo sandbox do
 * Android, mas sem criptografia própria).
 */
public class Config {
    private static final String ARQUIVO = "config";
    private final SharedPreferences prefs;

    public Config(Context contexto) {
        prefs = contexto.getApplicationContext()
                .getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE);
    }

    public String getUrlServidor() {
        return prefs.getString("url", "");
    }

    public String getToken() {
        return prefs.getString("token", "");
    }

    public void salvarServidor(String url, String token) {
        String limpa = url.trim();
        while (limpa.endsWith("/")) {
            limpa = limpa.substring(0, limpa.length() - 1);
        }
        prefs.edit().putString("url", limpa).putString("token", token.trim()).apply();
    }

    /** Instante da última leitura enviada com sucesso (null = nunca enviou). */
    public Instant getUltimoEnvio() {
        long ms = prefs.getLong("ultimo_envio", -1);
        return ms < 0 ? null : Instant.ofEpochMilli(ms);
    }

    public void setUltimoEnvio(Instant instante) {
        prefs.edit().putLong("ultimo_envio", instante.toEpochMilli()).apply();
    }

    public String getUltimoResumo() {
        return prefs.getString("ultimo_resumo", "Nenhuma sincronização ainda.");
    }

    public void setUltimoResumo(String texto) {
        prefs.edit().putString("ultimo_resumo", texto).apply();
    }

    public boolean isAutomatico() {
        return prefs.getBoolean("automatico", false);
    }

    public void setAutomatico(boolean ligado) {
        prefs.edit().putBoolean("automatico", ligado).apply();
    }
}
