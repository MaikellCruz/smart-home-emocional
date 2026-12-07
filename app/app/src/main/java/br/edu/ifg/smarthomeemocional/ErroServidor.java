package br.edu.ifg.smarthomeemocional;

/** Falha ao falar com o servidor: sem conexão (status 0) ou resposta de erro da API. */
public class ErroServidor extends Exception {
    public final int status;
    public final String codigo;

    public ErroServidor(int status, String codigo, String mensagem) {
        super(mensagem);
        this.status = status;
        this.codigo = codigo;
    }

    /** Não chegou a falar com o servidor (desligado, outra rede, sem Wi-Fi). */
    public boolean semConexao() {
        return status == 0 && "REDE".equals(codigo);
    }

    /** Texto curto para mostrar ao usuário. */
    public String paraUsuario() {
        if (semConexao()) {
            return "Sem conexão com o servidor da casa. Ele está ligado e na mesma rede?";
        }
        if (status == 0) {
            return "Servidor inacessível: " + getMessage();
        }
        if (status >= 400 && status < 500 && getMessage() != null && !getMessage().isEmpty()) {
            return getMessage(); // mensagens de regra já vêm escritas para a pessoa
        }
        return "Erro " + status + " (" + codigo + "): " + getMessage();
    }
}
