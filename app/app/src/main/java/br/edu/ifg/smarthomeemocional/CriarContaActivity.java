package br.edu.ifg.smarthomeemocional;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.GridLayout;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;

import org.json.JSONArray;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/**
 * Cria a primeira conta (POST /v1/conta/criar, com o código de acesso do servidor) e depois
 * mostra os 8 códigos de recuperação UMA vez, com opção de copiar, salvar em arquivo e
 * vincular a conta Google.
 */
public class CriarContaActivity extends TelaBase {

    private RegrasSenha regras;
    private String textoCodigos = "";
    private boolean mostrandoCodigos;
    private String googleClientId;
    private ActivityResultLauncher<String> salvarArquivo;

    @Override
    protected boolean exigeSessao() {
        return false;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // segurança: os códigos de recuperação não aparecem em prints, gravações de tela
        // nem na miniatura da tela de apps recentes
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        definirLayout(R.layout.activity_criar_conta);
        findViewById(R.id.botaoVoltar).setOnClickListener(v -> getOnBackPressedDispatcher().onBackPressed());
        regras = new RegrasSenha(this, findViewById(R.id.campoSenha), findViewById(R.id.campoRepetir),
                findViewById(R.id.regraContaTamanho), findViewById(R.id.regraContaLetrasNumeros),
                findViewById(R.id.regraContaIguais));
        findViewById(R.id.botaoPrincipal).setOnClickListener(v -> {
            if (mostrandoCodigos) {
                terminar();
            } else {
                criar();
            }
        });
        findViewById(R.id.botaoCopiar).setOnClickListener(v -> copiar());
        salvarArquivo = registerForActivityResult(
                new ActivityResultContracts.CreateDocument("text/plain"), this::salvar);
        findViewById(R.id.botaoSalvarArquivo).setOnClickListener(v ->
                salvarArquivo.launch("codigos-smart-home-emocional.txt"));
        findViewById(R.id.linhaGoogle).setOnClickListener(v -> vincularGoogle());
        // depois que a conta existe, voltar faria perder os códigos (eles não aparecem de novo)
        getOnBackPressedDispatcher().addCallback(this, new androidx.activity.OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (mostrandoCodigos) {
                    avisar("Guarde os códigos e toque em Continuar.");
                } else {
                    finish();
                }
            }
        });
    }

    private void criar() {
        String nome = texto(R.id.campoNome);
        String email = texto(R.id.campoEmail);
        if (nome.isEmpty() || !email.contains("@")) {
            avisar("Preencha seu nome e um e-mail válido.");
            return;
        }
        if (!regras.ok()) {
            avisar("A senha ainda não segue as regras abaixo.");
            return;
        }
        findViewById(R.id.botaoPrincipal).setEnabled(false);
        String senha = regras.senha();
        rodar(() -> {
            org.json.JSONObject r = cliente().criarConta(nome, email, senha);
            googleClientId = cliente().contaEstado().optString("google_client_id", "");
            return r;
        }, r -> {
            findViewById(R.id.botaoPrincipal).setEnabled(true);
            config.entrouNaConta(r.optString("token"), r.optString("nome"), r.optString("email"));
            mostrarCodigos(r.optJSONArray("codigos"));
        });
    }

    private void mostrarCodigos(JSONArray codigos) {
        mostrandoCodigos = true;
        findViewById(R.id.painelFormulario).setVisibility(View.GONE);
        findViewById(R.id.painelCodigos).setVisibility(View.VISIBLE);
        findViewById(R.id.botaoVoltar).setVisibility(View.INVISIBLE); // a conta já existe
        ((TextView) findViewById(R.id.botaoPrincipal)).setText("Continuar");
        GridLayout grade = findViewById(R.id.gradeCodigos);
        StringBuilder sb = new StringBuilder("Códigos de recuperação — Smart Home Emocional\n")
                .append("Cada código funciona uma vez só.\n\n");
        int largura = (getResources().getDisplayMetrics().widthPixels
                - (int) (88 * getResources().getDisplayMetrics().density)) / 2;
        for (int i = 0; codigos != null && i < codigos.length(); i++) {
            String c = codigos.optString(i);
            sb.append(c).append('\n');
            TextView t = new TextView(this);
            t.setText(c);
            t.setTypeface(android.graphics.Typeface.MONOSPACE);
            t.setTextSize(16);
            t.setTextColor(getColor(R.color.texto));
            t.setGravity(Gravity.CENTER);
            t.setBackgroundResource(R.drawable.bg_bloco);
            t.setPadding(0, 18, 0, 18);
            t.setTextIsSelectable(true);
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
            lp.width = largura;
            grade.addView(t, lp);
        }
        textoCodigos = sb.toString();
        if (googleClientId == null || googleClientId.isEmpty()) {
            findViewById(R.id.linhaGoogle).setVisibility(View.GONE);
        }
    }

    private void copiar() {
        ClipboardManager cm = getSystemService(ClipboardManager.class);
        cm.setPrimaryClip(ClipData.newPlainText("Códigos de recuperação", textoCodigos));
        avisar("Códigos copiados. Cole num lugar seguro e depois apague da área de transferência.");
    }

    private void salvar(Uri destino) {
        if (destino == null) {
            return;
        }
        try (OutputStream out = getContentResolver().openOutputStream(destino)) {
            out.write(textoCodigos.getBytes(StandardCharsets.UTF_8));
            avisar("Arquivo salvo. Guarde-o fora deste celular.");
        } catch (Exception e) {
            avisar("Não foi possível salvar o arquivo.");
        }
    }

    private void vincularGoogle() {
        GoogleLogin.obterIdToken(this, googleClientId, new GoogleLogin.Resultado() {
            @Override
            public void ok(String idToken) {
                rodar(() -> cliente().vincularGoogle(idToken), c -> {
                    ((TextView) findViewById(R.id.textoGoogleTitulo)).setText("Conta Google vinculada");
                    ((TextView) findViewById(R.id.textoGoogle)).setText(c.optString("google_email"));
                    findViewById(R.id.linhaGoogle).setOnClickListener(null);
                });
            }

            @Override
            public void erro(String mensagem) {
                avisar(mensagem);
            }
        });
    }

    private void terminar() {
        if (!((CheckBox) findViewById(R.id.caixaGuardei)).isChecked()) {
            avisar("Confirme que guardou os códigos. Eles não aparecem de novo.");
            return;
        }
        EntrarActivity.concluir(this);
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        findViewById(R.id.botaoPrincipal).setEnabled(true);
    }

    private String texto(int id) {
        return ((EditText) findViewById(id)).getText().toString().trim();
    }
}
