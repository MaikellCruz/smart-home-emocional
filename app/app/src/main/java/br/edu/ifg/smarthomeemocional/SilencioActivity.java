package br.edu.ifg.smarthomeemocional;

import android.app.TimePickerDialog;
import android.os.Bundle;
import android.widget.CompoundButton;
import android.widget.TextView;

import java.util.Locale;

/**
 * Horário de silêncio (GET/PUT /v1/silencio): sem luz nem fala da Alexa nesse período;
 * a notificação e o ar-condicionado continuam. Os horários seguem o relógio do servidor,
 * que fica na mesma casa (mesmo fuso).
 */
public class SilencioActivity extends TelaBase {

    private CompoundButton chave;
    private int inicioMin = 23 * 60;
    private int fimMin = 7 * 60;
    private boolean carregado;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_silencio);
        configurarBarra("Horário de silêncio");
        chave = findViewById(R.id.chaveSilencio);
        chave.setOnCheckedChangeListener((b, ligado) -> mostrar());
        findViewById(R.id.linhaInicio).setOnClickListener(v -> escolher(true));
        findViewById(R.id.linhaFim).setOnClickListener(v -> escolher(false));
        findViewById(R.id.botaoSalvar).setOnClickListener(v -> salvar());
        mostrar();
        if (config.getUrlServidor().isEmpty()) {
            avisar("Configure a conexão primeiro.");
            return;
        }
        rodar(() -> cliente().lerSilencio(), s -> {
            inicioMin = minutos(s.optString("inicio", "23:00"));
            fimMin = minutos(s.optString("fim", "07:00"));
            chave.setChecked(s.optBoolean("ativo"));
            carregado = true;
            mostrar();
        });
    }

    private void escolher(boolean inicio) {
        int atual = inicio ? inicioMin : fimMin;
        new TimePickerDialog(this, (v, h, m) -> {
            if (inicio) {
                inicioMin = h * 60 + m;
            } else {
                fimMin = h * 60 + m;
            }
            mostrar();
        }, atual / 60, atual % 60, true).show();
    }

    private void mostrar() {
        ((TextView) findViewById(R.id.linhaInicioValor)).setText(hhmm(inicioMin));
        ((TextView) findViewById(R.id.linhaFimValor)).setText(hhmm(fimMin));
        String resumo;
        if (!chave.isChecked()) {
            resumo = "Desligado: a casa pode agir a qualquer hora.";
        } else if (inicioMin == fimMin) {
            resumo = "O início e o fim precisam ser diferentes.";
        } else {
            resumo = "Todos os dias, das " + hhmm(inicioMin) + " às " + hhmm(fimMin)
                    + (inicioMin > fimMin ? " do dia seguinte." : ".");
        }
        ((TextView) findViewById(R.id.textoResumo)).setText(resumo);
    }

    private void salvar() {
        if (!carregado) {
            avisar("Aguarde carregar.");
            return;
        }
        if (inicioMin == fimMin) {
            avisar("O início e o fim precisam ser diferentes.");
            return;
        }
        boolean ativo = chave.isChecked();
        rodar(() -> cliente().gravarSilencio(ativo, hhmm(inicioMin), hhmm(fimMin)), r -> {
            avisar(ativo ? "Horário de silêncio salvo." : "Horário de silêncio desligado.");
            finish();
        });
    }

    static String hhmm(int minutos) {
        return String.format(Locale.ROOT, "%02d:%02d", minutos / 60, minutos % 60);
    }

    static int minutos(String hhmm) {
        try {
            String[] p = hhmm.split(":");
            return Integer.parseInt(p[0]) * 60 + Integer.parseInt(p[1]);
        } catch (RuntimeException e) {
            return 0;
        }
    }
}
