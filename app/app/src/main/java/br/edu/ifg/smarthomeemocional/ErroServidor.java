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

    /** Texto curto para mostrar ao usuário. */
    public String paraUsuario() {
        if (status == 0) {
            return "Servidor inacessível: " + getMessage();
        }
        return "Erro " + status + " (" + codigo + "): " + getMessage();
    }
}
