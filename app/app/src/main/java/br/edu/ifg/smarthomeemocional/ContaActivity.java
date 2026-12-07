package br.edu.ifg.smarthomeemocional;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.appcompat.app.AlertDialog;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;

/** Ajustes > Conta e segurança: senha, digital, Google, códigos, aparelhos e sair. */
public class ContaActivity extends TelaBase {

    private JSONObject conta;
    private String googleClientId = "";
    private CompoundButton chaveDigital;
    private boolean atualizando;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_conta);
        configurarBarra("Conta e segurança");
        chaveDigital = findViewById(R.id.chaveDigital);
        chaveDigital.setChecked(config.isBloqueioDigital());
        chaveDigital.setOnCheckedChangeListener((b, ligado) -> {
            if (!atualizando) {
                mudarDigital(ligado);
            }
        });
        findViewById(R.id.linhaDigital).setOnClickListener(v -> chaveDigital.toggle());
        findViewById(R.id.linhaSenha).setOnClickListener(v -> trocarSenha());
        findViewById(R.id.linhaGoogle).setOnClickListener(v -> google());
        findViewById(R.id.linhaCodigos).setOnClickListener(v -> novosCodigos());
        findViewById(R.id.linhaAparelhos).setOnClickListener(v -> aparelhos());
        findViewById(R.id.linhaSair).setOnClickListener(v -> sair());
    }

    @Override
    protected void onResume() {
        super.onResume();
        carregar();
    }

    private void carregar() {
        rodar(() -> {
            JSONObject c = cliente().lerConta();
            googleClientId = cliente().contaEstado().optString("google_client_id", "");
            return c;
        }, this::mostrar);
    }

    private void mostrar(JSONObject c) {
        conta = c;
        String nome = c.optString("nome");
        ((TextView) findViewById(R.id.textoInicial)).setText(nome.isEmpty() ? "?" : nome.substring(0, 1).toUpperCase());
        ((TextView) findViewById(R.id.textoNome)).setText(nome);
        ((TextView) findViewById(R.id.textoEmail)).setText(c.optString("email"));
        ((TextView) findViewById(R.id.subGoogle)).setText(c.isNull("google_email")
                ? (googleClientId.isEmpty() ? "Indisponível neste servidor" : "Não vinculada · toque para vincular")
                : c.optString("google_email") + " · para recuperar a senha");
        ((TextView) findViewById(R.id.subCodigos)).setText(c.optInt("codigos_restantes") + " restantes · gerar novos");
        int n = c.optJSONArray("sessoes") == null ? 0 : c.optJSONArray("sessoes").length();
        ((TextView) findViewById(R.id.subAparelhos)).setText(n == 1 ? "1 aparelho · este"
                : n + " aparelhos · encerrar acessos");
    }

    // ---------- digital ----------

    private void mudarDigital(boolean ligar) {
        if (ligar && !Biometria.disponivel(this)) {
            avisar("Cadastre uma digital ou um bloqueio de tela no celular primeiro.");
            atualizando = true;
            chaveDigital.setChecked(false);
            atualizando = false;
            return;
        }
        if (!ligar) {
            config.setBloqueioDigital(false);
            return;
        }
        // confirma que funciona antes de ligar (evita ficar preso fora do app)
        Biometria.pedir(this, new Biometria.Resultado() {
            @Override
            public void ok() {
                App.desbloquear(); // acabou de confirmar a digital: não pede de novo agora
                config.setBloqueioDigital(true);
                avisar("Pronto: o app vai pedir a digital ao abrir.");
            }

            @Override
            public void falhou(String mensagem) {
                atualizando = true;
                chaveDigital.setChecked(false);
                atualizando = false;
            }
        });
    }

    // ---------- senha ----------

    private EditText campoSenha(String dica) {
        EditText e = new EditText(this);
        e.setHint(dica);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        return e;
    }

    private LinearLayout caixa(EditText... campos) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        int p = (int) (20 * getResources().getDisplayMetrics().density);
        l.setPadding(p, p / 2, p, 0);
        for (EditText c : campos) {
            l.addView(c);
        }
        return l;
    }

    private void trocarSenha() {
        EditText atual = campoSenha("Senha atual");
        EditText nova = campoSenha("Nova senha (8+ caracteres, letras e números)");
        EditText repetir = campoSenha("Repita a nova senha");
        new AlertDialog.Builder(this)
                .setTitle("Trocar senha")
                .setMessage("Os outros aparelhos vão sair da conta.")
                .setView(caixa(atual, nova, repetir))
                .setPositiveButton("Trocar", (d, w) -> {
                    String n = nova.getText().toString();
                    if (!n.equals(repetir.getText().toString())) {
                        avisar("As novas senhas não são iguais.");
                        return;
                    }
                    rodar(() -> cliente().trocarSenha(atual.getText().toString(), n), r -> {
                        avisar("Senha trocada.");
                        carregar();
                    });
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    // ---------- Google ----------

    private void google() {
        if (conta == null) {
            return;
        }
        if (!conta.isNull("google_email")) {
            new AlertDialog.Builder(this)
                    .setTitle("Desvincular a conta Google?")
                    .setMessage("Você continua podendo recuperar a senha com os códigos de recuperação.")
                    .setPositiveButton("Desvincular", (d, w) ->
                            rodar(() -> cliente().desvincularGoogle(), this::mostrar))
                    .setNegativeButton("Cancelar", null)
                    .show();
            return;
        }
        GoogleLogin.obterIdToken(this, googleClientId, new GoogleLogin.Resultado() {
            @Override
            public void ok(String idToken) {
                rodar(() -> cliente().vincularGoogle(idToken), c -> {
                    avisar("Conta Google vinculada.");
                    mostrar(c);
                });
            }

            @Override
            public void erro(String mensagem) {
                avisar(mensagem);
            }
        });
    }

    // ---------- códigos ----------

    private void novosCodigos() {
        EditText senha = campoSenha("Sua senha");
        new AlertDialog.Builder(this)
                .setTitle("Gerar novos códigos?")
                .setMessage("Os códigos antigos param de funcionar.")
                .setView(caixa(senha))
                .setPositiveButton("Gerar", (d, w) ->
                        rodar(() -> cliente().novosCodigos(senha.getText().toString()), r -> mostrarCodigos(r.optJSONArray("codigos"))))
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void mostrarCodigos(JSONArray codigos) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; codigos != null && i < codigos.length(); i++) {
            sb.append(codigos.optString(i)).append(i % 2 == 0 ? "     " : "\n");
        }
        String texto = sb.toString().trim();
        TextView t = new TextView(this);
        t.setText(texto);
        t.setTypeface(android.graphics.Typeface.MONOSPACE);
        t.setTextSize(16);
        t.setTextIsSelectable(true);
        int p = (int) (24 * getResources().getDisplayMetrics().density);
        t.setPadding(p, p / 2, p, 0);
        // segurança: sem prints enquanto os códigos estão na tela
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        new AlertDialog.Builder(this)
                .setOnDismissListener(d -> getWindow().clearFlags(
                        android.view.WindowManager.LayoutParams.FLAG_SECURE))
                .setTitle("Seus novos códigos")
                .setMessage("Guarde num lugar seguro. Eles não aparecem de novo.")
                .setView(t)
                .setPositiveButton("Copiar", (d, w) -> {
                    getSystemService(ClipboardManager.class).setPrimaryClip(
                            ClipData.newPlainText("Códigos de recuperação", texto));
                    avisar("Códigos copiados.");
                })
                .setNegativeButton("Fechar", null)
                .setCancelable(false)
                .show();
        carregar();
    }

    // ---------- aparelhos ----------

    private void aparelhos() {
        if (conta == null) {
            return;
        }
        JSONArray sessoes = conta.optJSONArray("sessoes");
        int n = sessoes == null ? 0 : sessoes.length();
        String[] nomes = new String[n];
        long[] ids = new long[n];
        boolean[] atual = new boolean[n];
        for (int i = 0; i < n; i++) {
            JSONObject s = sessoes.optJSONObject(i);
            ids[i] = s.optLong("id");
            atual[i] = s.optBoolean("atual");
            nomes[i] = s.optString("aparelho") + (atual[i] ? " (este)" : " · " + haQuanto(s.optString("ultimo_uso")));
        }
        new AlertDialog.Builder(this)
                .setTitle("Aparelhos conectados")
                .setItems(nomes, (d, qual) -> {
                    if (atual[qual]) {
                        avisar("Para sair deste aparelho, use \"Sair da conta\".");
                        return;
                    }
                    new AlertDialog.Builder(this)
                            .setTitle("Encerrar o acesso?")
                            .setMessage(nomes[qual] + " vai precisar entrar de novo com a senha.")
                            .setPositiveButton("Encerrar", (d2, w) -> rodar(() -> cliente().encerrarSessao(ids[qual]), r -> {
                                avisar("Acesso encerrado.");
                                carregar();
                            }))
                            .setNegativeButton("Cancelar", null)
                            .show();
                })
                .setNegativeButton("Fechar", null)
                .show();
    }

    private static String haQuanto(String iso) {
        try {
            long min = Duration.between(OffsetDateTime.parse(iso).toInstant(), Instant.now()).toMinutes();
            return min < 60 ? "usado há " + Math.max(min, 1) + " min"
                    : min < 48 * 60 ? "usado há " + (min / 60) + " h" : "usado há " + (min / 1440) + " dias";
        } catch (Exception e) {
            return "";
        }
    }

    // ---------- sair ----------

    private void sair() {
        new AlertDialog.Builder(this)
                .setTitle("Sair da conta?")
                .setMessage("Seus dados continuam no servidor. Para usar o app de novo, entre com e-mail e senha.")
                .setPositiveButton("Sair", (d, w) -> rodar(() -> cliente().sair(), r -> {
                    config.saiuDaConta();
                    config.restaurarBloqueioDigital();
                    startActivity(new Intent(this, EntrarActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
                    finish();
                }))
                .setNegativeButton("Cancelar", null)
                .show();
    }
}
