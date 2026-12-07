package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.os.Bundle;
import android.view.MenuItem;
import android.view.View;
import android.widget.TextView;
import android.widget.Toast;

import androidx.activity.EdgeToEdge;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import com.google.android.material.bottomnavigation.BottomNavigationView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Base de todas as telas.
 * - Ajusta as margens para não ficar embaixo da barra de status (Android 15).
 * - rodar(...): executa rede/Health Connect em segundo plano e devolve o resultado
 *   na thread da tela; erros viram uma mensagem curta (Toast).
 * - configurarBarra(...): barra superior com botão de voltar (todas as telas internas).
 * - configurarNavegacao(...): navegação inferior entre Início, Histórico, Áudio e Ajustes.
 * Todo layout deve ter a view raiz com android:id="@+id/raiz".
 */
public abstract class TelaBase extends AppCompatActivity {

    /** Trabalho feito em segundo plano. */
    public interface Trabalho<T> {
        T fazer() throws Exception;
    }

    /** O que fazer com o resultado, na thread da tela. */
    public interface AoTerminar<T> {
        void ok(T resultado);
    }

    /** Falha do servidor tratada pela tela (ex.: sem conexão → modo offline). */
    public interface AoFalhar {
        void erro(ErroServidor e);
    }

    protected final ExecutorService executor = Executors.newSingleThreadExecutor();
    protected Config config;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        config = new Config(this);
    }

    /** setContentView + margens das barras do sistema. */
    protected void definirLayout(int idLayout) {
        setContentView(idLayout);
        View raiz = findViewById(R.id.raiz);
        ViewCompat.setOnApplyWindowInsetsListener(raiz, (v, insets) -> {
            Insets b = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            v.setPadding(b.left, b.top, b.right, b.bottom);
            return insets;
        });
    }

    /** Título da barra superior; o botão de voltar fecha a tela. */
    protected void configurarBarra(String titulo) {
        ((TextView) findViewById(R.id.tituloBarra)).setText(titulo);
        findViewById(R.id.botaoVoltar).setOnClickListener(v ->
                getOnBackPressedDispatcher().onBackPressed());
    }

    private int itemNavegacao;

    /** Liga a navegação inferior; itemId é a aba desta tela. */
    protected void configurarNavegacao(int itemId) {
        itemNavegacao = itemId;
        BottomNavigationView nav = findViewById(R.id.navegacao);
        nav.getMenu().findItem(itemId).setChecked(true);
        nav.setOnItemSelectedListener(this::irPara);
    }

    private boolean irPara(MenuItem item) {
        int id = item.getItemId();
        if (id == itemNavegacao) {
            return true;
        }
        Class<?> tela = id == R.id.nav_historico ? HistoricoActivity.class
                : id == R.id.nav_audio ? PlayerActivity.class
                : id == R.id.nav_ajustes ? AjustesActivity.class
                : MainActivity.class;
        // reaproveita a tela se já estiver aberta (não empilha várias cópias)
        startActivity(new Intent(this, tela).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT));
        overridePendingTransition(0, 0);
        return false; // a marcação é feita pela tela que abriu, no onResume
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (itemNavegacao != 0) {
            BottomNavigationView nav = findViewById(R.id.navegacao);
            nav.getMenu().findItem(itemNavegacao).setChecked(true);
        }
    }

    protected void abrir(Class<?> tela) {
        startActivity(new Intent(this, tela));
    }

    protected ClienteServidor cliente() {
        return ClienteServidor.de(config);
    }

    protected <T> void rodar(Trabalho<T> trabalho, AoTerminar<T> aoTerminar) {
        rodar(trabalho, aoTerminar, null);
    }

    /** Como rodar(...), mas quem trata a falha do servidor é `aoFalhar` (se não for null). */
    protected <T> void rodar(Trabalho<T> trabalho, AoTerminar<T> aoTerminar, AoFalhar aoFalhar) {
        executor.execute(() -> {
            try {
                T r = trabalho.fazer();
                runOnUiThread(() -> {
                    if (!isFinishing()) {
                        aoTerminar.ok(r);
                    }
                });
            } catch (ErroServidor e) {
                if (e.status == 401 && "SESSAO_INVALIDA".equals(e.codigo) && exigeSessao()) {
                    runOnUiThread(this::sessaoTerminou);
                    return;
                }
                if (aoFalhar != null) {
                    runOnUiThread(() -> {
                        if (!isFinishing()) {
                            aoFalhar.erro(e);
                        }
                    });
                    return;
                }
                runOnUiThread(() -> avisar(e.paraUsuario()));
            } catch (Exception e) {
                runOnUiThread(() -> avisar("Falha: " + e.getMessage()));
            }
        });
    }

    /** Telas de login e de configuração inicial devolvem false. */
    protected boolean exigeSessao() {
        return true;
    }

    /** A sessão expirou ou foi encerrada em outro aparelho: volta para a tela de entrar. */
    private void sessaoTerminou() {
        config.saiuDaConta();
        avisar("Sua sessão terminou. Entre de novo com seu e-mail e senha.");
        startActivity(new android.content.Intent(this, EntrarActivity.class)
                .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK
                        | android.content.Intent.FLAG_ACTIVITY_CLEAR_TASK));
        finish();
    }

    protected void avisar(String mensagem) {
        Toast.makeText(this, mensagem, Toast.LENGTH_LONG).show();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        executor.shutdown();
    }
}
