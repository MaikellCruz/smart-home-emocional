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

    /** Momento da última medição de FC enviada com sucesso (null = nenhuma). */
    public Instant getUltimaAmostraEnviada() {
        long ms = prefs.getLong("ultima_amostra", -1);
        return ms < 0 ? null : Instant.ofEpochMilli(ms);
    }

    /** Último total de passos visto por bloco de 1 h (ver CalculadoraPassos). */
    public java.util.Map<Long, Long> getBasePassos() {
        return CalculadoraPassos.baseDeTexto(prefs.getString("base_passos", ""));
    }

    /**
     * Grava, juntos, o marco de leitura, a última medição enviada e a base de passos.
     * Só é chamado depois que o servidor confirmou o recebimento.
     */
    public void confirmarEnvio(Instant leitura, Instant ultimaAmostra,
                               java.util.Map<Long, Long> basePassos) {
        SharedPreferences.Editor e = prefs.edit()
                .putLong("ultimo_envio", leitura.toEpochMilli())
                .putString("base_passos", CalculadoraPassos.baseParaTexto(basePassos));
        if (ultimaAmostra != null) {
            e.putLong("ultima_amostra", ultimaAmostra.toEpochMilli());
        }
        e.apply();
    }

    public String getUltimoResumo() {
        return prefs.getString("ultimo_resumo", "Nenhuma sincronização ainda.");
    }

    public void setUltimoResumo(String texto) {
        prefs.edit().putString("ultimo_resumo", texto).apply();
    }

    /** Música escolhida pelo usuário para o player (URI do arquivo), ou "" se nenhuma. */
    public String getMusica() {
        return prefs.getString("musica", "");
    }

    public void setMusica(String uri) {
        prefs.edit().putString("musica", uri).apply();
    }

    /** Áudio tocado pelo botão da notificação: "RUIDO" (padrão) ou "MUSICA". */
    public String getAudioPadrao() {
        return prefs.getString("audio_padrao", "RUIDO");
    }

    public void setAudioPadrao(String tipo) {
        prefs.edit().putString("audio_padrao", tipo).apply();
    }

    public boolean isAutomatico() {
        return prefs.getBoolean("automatico", false);
    }

    public void setAutomatico(boolean ligado) {
        prefs.edit().putBoolean("automatico", ligado).apply();
    }

    /** Aparência do app: "AUTO" (segue o sistema), "CLARO" ou "ESCURO". */
    public String getTema() {
        return prefs.getString("tema", "AUTO");
    }

    public void setTema(String tema) {
        prefs.edit().putString("tema", tema).apply();
    }

    /** Episódio cuja pergunta "A casa ajudou?" o usuário dispensou ("Agora não"). */
    public long getFeedbackDispensado() {
        return prefs.getLong("feedback_dispensado", -1);
    }

    public void setFeedbackDispensado(long episodioId) {
        prefs.edit().putLong("feedback_dispensado", episodioId).apply();
    }

    /** O assistente de primeira configuração já foi concluído (ou dispensado). */
    public boolean isAssistenteConcluido() {
        return prefs.getBoolean("assistente_concluido", false);
    }

    public void setAssistenteConcluido(boolean concluido) {
        prefs.edit().putBoolean("assistente_concluido", concluido).apply();
    }

    // ---------- conta (etapa 9) ----------

    /** Troca o token guardado (código do servidor → token de sessão do login). */
    public void setToken(String token) {
        prefs.edit().putString("token", token == null ? "" : token.trim()).apply();
    }

    /** Já entrou com e-mail e senha neste aparelho (o token guardado é de sessão). */
    public boolean isContaAtiva() {
        return prefs.getBoolean("conta_ativa", false);
    }

    public void entrouNaConta(String token, String nome, String email) {
        prefs.edit().putString("token", token).putBoolean("conta_ativa", true)
                .putString("conta_nome", nome).putString("conta_email", email).apply();
    }

    public void saiuDaConta() {
        prefs.edit().putString("token", "").putBoolean("conta_ativa", false).apply();
    }

    public String getNomeConta() {
        return prefs.getString("conta_nome", "");
    }

    public String getEmailConta() {
        return prefs.getString("conta_email", "");
    }

    /**
     * Pedir digital (ou bloqueio de tela) ao abrir o app. LIGADO por padrão: dados de saúde.
     * Quem quiser desliga em Ajustes › Conta. Sem digital nem bloqueio de tela no celular,
     * a tela de bloqueio se abre e fecha sozinha (não dá para pedir).
     */
    public boolean isBloqueioDigital() {
        return prefs.getBoolean("bloqueio_digital", true);
    }

    /** Volta ao padrão (ligado), ex.: ao sair da conta. */
    public void restaurarBloqueioDigital() {
        prefs.edit().remove("bloqueio_digital").apply();
    }

    public void setBloqueioDigital(boolean ligado) {
        prefs.edit().putBoolean("bloqueio_digital", ligado).apply();
    }

    // ---------- rede (etapa 10) ----------

    /** Identidade fixa do servidor (o app reencontra o servidor por ela quando o IP muda). */
    public String getServidorId() {
        return prefs.getString("servidor_id", "");
    }

    public String getNomeServidor() {
        return prefs.getString("servidor_nome", "");
    }

    public void setServidor(String id, String nome) {
        prefs.edit().putString("servidor_id", id == null ? "" : id)
                .putString("servidor_nome", nome == null ? "" : nome).apply();
    }

    /** Só o endereço (achado de novo na rede); o token continua o mesmo. */
    public void atualizarUrl(String url) {
        String limpa = url.trim();
        while (limpa.endsWith("/")) {
            limpa = limpa.substring(0, limpa.length() - 1);
        }
        prefs.edit().putString("url", limpa).apply();
    }

    /** Instante da última resposta do servidor (para mostrar "sem conexão desde"). */
    public Instant getUltimoContato() {
        long ms = prefs.getLong("ultimo_contato", -1);
        return ms < 0 ? null : Instant.ofEpochMilli(ms);
    }

    public void setUltimoContato(Instant t) {
        prefs.edit().putLong("ultimo_contato", t.toEpochMilli()).apply();
    }
}
