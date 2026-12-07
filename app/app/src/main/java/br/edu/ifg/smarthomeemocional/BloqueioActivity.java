package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.os.Bundle;

/**
 * Tela de bloqueio: pede a digital ou o bloqueio de tela do celular antes de mostrar os dados.
 * Aparece ao abrir o app e ao voltar dele depois de mais de 1 minuto (App.java), quando o
 * "Desbloqueio com digital" está ligado em Conta e segurança.
 */
public class BloqueioActivity extends TelaBase {

    @Override
    protected boolean exigeSessao() {
        return false;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_bloqueio);
        findViewById(R.id.botaoDesbloquear).setOnClickListener(v -> pedir());
        findViewById(R.id.botaoDigital).setOnClickListener(v -> pedir());
        findViewById(R.id.botaoUsarSenha).setOnClickListener(v -> {
            config.saiuDaConta(); // entrar com a senha cria uma sessão nova
            startActivity(new Intent(this, EntrarActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
            finish();
        });
        // voltar não pula o bloqueio: fecha o app
        getOnBackPressedDispatcher().addCallback(this, new androidx.activity.OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                finishAffinity();
            }
        });
        pedir();
    }

    private void pedir() {
        if (!Biometria.disponivel(this)) {
            // o celular não tem mais digital nem bloqueio de tela: não dá para pedir
            App.desbloquear();
            finish();
            return;
        }
        Biometria.pedir(this, new Biometria.Resultado() {
            @Override
            public void ok() {
                App.desbloquear();
                finish();
            }

            @Override
            public void falhou(String mensagem) {
                // a pessoa pode tentar de novo pelo botão
            }
        });
    }
}
