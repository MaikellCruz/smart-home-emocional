package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.os.Bundle;
import android.widget.EditText;

import org.json.JSONObject;

/**
 * Entrar com e-mail e senha (POST /v1/conta/entrar). O token de sessão recebido passa a ser
 * usado em todas as chamadas (inclusive na sincronização em segundo plano).
 * Se o servidor ainda não tem conta, abre "Criar conta".
 * Com EXTRA_PARA_ASSISTENTE, devolve RESULT_OK ao assistente em vez de abrir o Início.
 */
public class EntrarActivity extends TelaBase {

    public static final String EXTRA_PARA_ASSISTENTE = "para_assistente";

    private JSONObject estado;

    @Override
    protected boolean exigeSessao() {
        return false;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_entrar);
        ((EditText) findViewById(R.id.campoEmail)).setText(config.getEmailConta());

        findViewById(R.id.botaoEntrar).setOnClickListener(v -> entrar());
        findViewById(R.id.botaoEsqueci).setOnClickListener(v -> abrir(RecuperarActivity.class));
        findViewById(R.id.botaoCriar).setOnClickListener(v -> criarConta());

        if (config.getUrlServidor().isEmpty()) {
            avisar("Configure primeiro a conexão com o servidor.");
            startActivity(new Intent(this, AssistenteActivity.class));
            finish();
            return;
        }
        rodar(() -> cliente().contaEstado(), e -> {
            estado = e;
            if (!e.optBoolean("existe")) {
                criarConta(); // servidor novo (ou atualizado): primeiro cria a conta
            }
        });
    }

    private void criarConta() {
        if (estado != null && estado.optBoolean("existe")) {
            avisar("Este servidor já tem uma conta. Entre com ela ou recupere a senha.");
            return;
        }
        Intent i = new Intent(this, CriarContaActivity.class);
        if (getIntent().getBooleanExtra(EXTRA_PARA_ASSISTENTE, false)) {
            i.putExtra(EXTRA_PARA_ASSISTENTE, true).addFlags(Intent.FLAG_ACTIVITY_FORWARD_RESULT);
        }
        startActivity(i);
        finish();
    }

    private void entrar() {
        String email = texto(R.id.campoEmail);
        String senha = ((EditText) findViewById(R.id.campoSenha)).getText().toString();
        if (email.isEmpty() || senha.isEmpty()) {
            avisar("Preencha o e-mail e a senha.");
            return;
        }
        findViewById(R.id.botaoEntrar).setEnabled(false);
        rodar(() -> cliente().entrar(email, senha), r -> {
            config.entrouNaConta(r.optString("token"), r.optString("nome"), r.optString("email"));
            concluir(this);
        });
    }

    /** Depois de entrar (ou criar a conta): volta ao assistente ou abre o Início. */
    static void concluir(TelaBase tela) {
        if (tela.getIntent().getBooleanExtra(EXTRA_PARA_ASSISTENTE, false)) {
            tela.setResult(RESULT_OK);
        } else {
            tela.startActivity(new Intent(tela, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
        }
        tela.finish();
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        findViewById(R.id.botaoEntrar).setEnabled(true);
    }

    private String texto(int id) {
        return ((EditText) findViewById(id)).getText().toString().trim();
    }
}
