package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.TextView;

import org.json.JSONObject;

import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/**
 * Calibração (UC02): mostra a linha de base vigente e calcula uma nova a partir de um
 * período de repouso. Antes de calibrar, o app sincroniza para o servidor ter os dados.
 */
public class CalibracaoActivity extends TelaBase {

    private TextView textoAtual;
    private TextView textoResultado;
    private TextView textoHoras;
    private SeekBar barraHoras;
    private RadioGroup grupoPeriodo;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_calibracao);
        textoAtual = findViewById(R.id.textoAtual);
        textoResultado = findViewById(R.id.textoResultado);
        textoHoras = findViewById(R.id.textoHoras);
        barraHoras = findViewById(R.id.barraHoras);
        grupoPeriodo = findViewById(R.id.grupoPeriodo);

        barraHoras.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int progresso, boolean doUsuario) {
                textoHoras.setText("Últimas " + horas() + " horas");
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
            }
        });
        textoHoras.setText("Últimas " + horas() + " horas");
        findViewById(R.id.botaoCalibrar).setOnClickListener(v -> calibrar());
    }

    @Override
    protected void onResume() {
        super.onResume();
        carregar();
    }

    /** Barra de 0 a 10 → 2 a 12 horas. */
    private int horas() {
        return barraHoras.getProgress() + 2;
    }

    private void carregar() {
        rodar(() -> cliente().linhaDeBase(), r -> {
            if (!r.optBoolean("calibrado")) {
                textoAtual.setText("Ainda não calibrado. O estado só é avaliado depois da "
                        + "primeira calibração.");
                return;
            }
            textoAtual.setText(String.format(java.util.Locale.ROOT,
                    "Padrão atual: %.1f ± %.1f bpm\n%d janelas de repouso\nOrigem: %s\nDesde: %s",
                    r.optDouble("mu"), r.optDouble("sigma"), r.optInt("n_janelas"),
                    "CALIBRACAO".equals(r.optString("origem")) ? "calibração"
                            : "atualização automática",
                    MainActivity.hora(r.optString("vigente_desde"))));
        });
    }

    private void calibrar() {
        final Instant inicio;
        final Instant fim;
        if (grupoPeriodo.getCheckedRadioButtonId() == R.id.opcaoNoite) {
            ZoneId fuso = ZoneId.systemDefault();
            ZonedDateTime agora = ZonedDateTime.now(fuso);
            // a última noite já terminada: hoje 00h–06h se já passou das 6h; senão, a de ontem
            LocalDate dia = agora.toLocalTime().isBefore(LocalTime.of(6, 0))
                    ? agora.toLocalDate().minusDays(1) : agora.toLocalDate();
            ZonedDateTime ini = dia.atStartOfDay(fuso);
            inicio = ini.toInstant();
            fim = ini.plusHours(6).toInstant();
        } else {
            fim = Instant.now();
            inicio = fim.minus(Duration.ofHours(horas()));
        }
        textoResultado.setText("Sincronizando e calibrando...");
        rodar(() -> {
            new Sincronizador(this).executar(); // garante que o servidor tem os dados recentes
            return cliente().calibrar(inicio, fim);
        }, this::mostrarResultado);
    }

    private void mostrarResultado(JSONObject r) {
        textoResultado.setText(String.format(java.util.Locale.ROOT,
                "Calibrado: %.1f ± %.1f bpm com %d janelas.", r.optDouble("mu"),
                r.optDouble("sigma"), r.optInt("n_janelas")));
        carregar();
    }

    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        if (textoResultado != null) {
            textoResultado.setText(mensagem);
        }
    }
}
