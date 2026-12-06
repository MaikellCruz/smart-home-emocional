package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.view.View;
import android.widget.Toast;

import androidx.activity.EdgeToEdge;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Base de todas as telas.
 * - Ajusta as margens para não ficar embaixo da barra de status (Android 15).
 * - rodar(...): executa rede/Health Connect em segundo plano e devolve o resultado
 *   na thread da tela; erros viram uma mensagem curta (Toast).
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

    protected ClienteServidor cliente() {
        return ClienteServidor.de(config);
    }

    protected <T> void rodar(Trabalho<T> trabalho, AoTerminar<T> aoTerminar) {
        executor.execute(() -> {
            try {
                T r = trabalho.fazer();
                runOnUiThread(() -> {
                    if (!isFinishing()) {
                        aoTerminar.ok(r);
                    }
                });
            } catch (ErroServidor e) {
                runOnUiThread(() -> avisar(e.paraUsuario()));
            } catch (Exception e) {
                runOnUiThread(() -> avisar("Falha: " + e.getMessage()));
            }
        });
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
