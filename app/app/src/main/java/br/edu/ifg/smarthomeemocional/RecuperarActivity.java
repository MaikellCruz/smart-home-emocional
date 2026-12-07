package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.view.View;
import android.widget.EditText;
import android.widget.TextView;

import org.json.JSONObject;

/**
 * Recuperar o acesso sem a senha:
 * 1. com a conta Google vinculada (o servidor confere o token com o Google);
 * 2. com um dos códigos de recuperação de uso único;
 * 3. pelo computador do servidor (python -m scripts.redefinir_senha), só instrução.
 * Depois escolhe a nova senha; o servidor encerra todas as sessões antigas.
 */
public class RecuperarActivity extends TelaBase {

    private static final int GOOGLE = 1;
    private static final int CODIGO = 2;
    private static final int COMPUTADOR = 3;

    private int forma = CODIGO;
    private boolean naNovaSenha;
    private String idTokenGoogle;
    private String googleClientId;
    private RegrasSenha regras;

    @Override
    protected boolean exigeSessao() {
        return false;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_recuperar);
        findViewById(R.id.botaoVoltar).setOnClickListener(v -> voltar());
        getOnBackPressedDispatcher().addCallback(this, new androidx.activity.OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                voltar();
            }
        });
        regras = new RegrasSenha(this, findViewById(R.id.campoNova), findViewById(R.id.campoRepetirNova),
                findViewById(R.id.regraNovaTamanho), findViewById(R.id.regraNovaLetrasNumeros),
                findViewById(R.id.regraNovaIguais));
        ((EditText) findViewById(R.id.campoEmail)).setText(config.getEmailConta());

        findViewById(R.id.opcaoGoogle).setOnClickListener(v -> escolher(GOOGLE));
        findViewById(R.id.opcaoCodigo).setOnClickListener(v -> escolher(CODIGO));
        findViewById(R.id.opcaoComputador).setOnClickListener(v -> escolher(COMPUTADOR));
        findViewById(R.id.botaoPrincipal).setOnClickListener(v -> continuar());

        findViewById(R.id.opcaoGoogle).setVisibility(View.GONE);
        escolher(CODIGO);
        rodar(() -> cliente().contaEstado(), e -> {
            googleClientId = e.optString("google_client_id", "");
            if (e.optBoolean("google_disponivel")) {
                findViewById(R.id.opcaoGoogle).setVisibility(View.VISIBLE);
                escolher(GOOGLE);
            }
        });
    }

    private void escolher(int nova) {
        forma = nova;
        marcar(R.id.opcaoGoogle, nova == GOOGLE);
        marcar(R.id.opcaoCodigo, nova == CODIGO);
        marcar(R.id.opcaoComputador, nova == COMPUTADOR);
        findViewById(R.id.camposCodigo).setVisibility(nova == CODIGO ? View.VISIBLE : View.GONE);
        TextView b = findViewById(R.id.botaoPrincipal);
        b.setText(nova == GOOGLE ? "Continuar com o Google" : nova == CODIGO ? "Continuar" : "Já redefini a senha");
    }

    /** bg_opcao usa o estado "checked"; num LinearLayout usamos "selected" + cor de fundo. */
    private void marcar(int id, boolean sim) {
        View v = findViewById(id);
        v.setSelected(sim);
        v.setBackgroundResource(sim ? R.drawable.bg_opcao_marcada : R.drawable.bg_opcao_livre);
    }

    private void continuar() {
        if (naNovaSenha) {
            salvar();
            return;
        }
        switch (forma) {
            case GOOGLE:
                GoogleLogin.obterIdToken(this, googleClientId, new GoogleLogin.Resultado() {
                    @Override
                    public void ok(String idToken) {
                        idTokenGoogle = idToken;
                        irParaNovaSenha("Conta Google confirmada.");
                    }

                    @Override
                    public void erro(String mensagem) {
                        avisar(mensagem);
                    }
                });
                break;
            case CODIGO:
                if (texto(R.id.campoEmail).isEmpty() || texto(R.id.campoCodigo).length() < 8) {
                    avisar("Preencha o e-mail e o código de recuperação.");
                    return;
                }
                irParaNovaSenha("O servidor confere o código quando você salvar a nova senha.");
                break;
            default:
                finish(); // senha redefinida no computador: volta para a tela de entrar
        }
    }

    private void irParaNovaSenha(String mensagem) {
        naNovaSenha = true;
        ((TextView) findViewById(R.id.textoConfirmado)).setText(mensagem);
        findViewById(R.id.painelEscolha).setVisibility(View.GONE);
        findViewById(R.id.painelNova).setVisibility(View.VISIBLE);
        ((TextView) findViewById(R.id.botaoPrincipal)).setText("Salvar e entrar");
    }

    private void voltar() {
        if (naNovaSenha) {
            naNovaSenha = false;
            findViewById(R.id.painelNova).setVisibility(View.GONE);
            findViewById(R.id.painelEscolha).setVisibility(View.VISIBLE);
            escolher(forma);
        } else {
            finish();
        }
    }

    private void salvar() {
        if (!regras.ok()) {
            avisar("A nova senha ainda não segue as regras.");
            return;
        }
        String nova = regras.senha();
        findViewById(R.id.botaoPrincipal).setEnabled(false);
        rodar(() -> forma == GOOGLE
                ? cliente().recuperarComGoogle(idTokenGoogle, nova)
                : cliente().recuperarComCodigo(texto(R.id.campoEmail), texto(R.id.campoCodigo), nova),
                this::entrou);
    }

    private void entrou(JSONObject r) {
        config.entrouNaConta(r.optString("token"), r.optString("nome"), r.optString("email"));
        int restantes = r.optInt("codigos_restantes", -1);
        avisar(forma == CODIGO && restantes >= 0
                ? "Senha redefinida. Restam " + restantes + " códigos de recuperação."
                : "Senha redefinida.");
        EntrarActivity.concluir(this);
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        findViewById(R.id.botaoPrincipal).setEnabled(true);
        if (naNovaSenha && forma == CODIGO && mensagem.contains("incorret")) {
            voltar(); // código errado: volta para corrigir
        }
    }

    private String texto(int id) {
        return ((EditText) findViewById(id)).getText().toString().trim();
    }
}
