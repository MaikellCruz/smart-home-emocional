package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.view.View;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.RadioGroup;

import org.json.JSONObject;

/**
 * "Ajustes da casa": o que o sistema pode fazer no ambiente (GET/PUT /v1/preferencias).
 * A pausa e a escolha do som relaxante do celular ficam em Ajustes.
 */
public class PreferenciasActivity extends TelaBase {

    private CompoundButton chaveLuz;
    private CompoundButton chaveAr;
    private CompoundButton chaveVoz;
    private RadioGroup grupoSom;
    private EditText campoRotina;
    private EditText campoLimite;
    private EditText campoAlvo;
    private JSONObject atuais; // preferências lidas (mantém o campo "pausado")

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_preferencias);
        configurarBarra("Ajustes da casa");
        chaveLuz = findViewById(R.id.chaveLuz);
        chaveAr = findViewById(R.id.chaveAr);
        chaveVoz = findViewById(R.id.chaveVoz);
        grupoSom = findViewById(R.id.grupoSom);
        campoRotina = findViewById(R.id.campoRotina);
        campoLimite = findViewById(R.id.campoLimite);
        campoAlvo = findViewById(R.id.campoAlvo);
        grupoSom.setOnCheckedChangeListener((g, id) -> mostrarSom(id));
        findViewById(R.id.botaoSalvar).setOnClickListener(v -> salvar());
        rodar(() -> cliente().lerPreferencias(), this::mostrar);
    }

    private void mostrar(JSONObject p) {
        atuais = p;
        chaveLuz.setChecked(p.optBoolean("luz_ativa"));
        chaveAr.setChecked(p.optBoolean("ar_ativo"));
        chaveVoz.setChecked(p.optBoolean("voz_ativa"));
        switch (p.optString("tipo_som")) {
            case "ROTINA_ALEXA":
                grupoSom.check(R.id.somAlexa);
                break;
            case "NENHUM":
                grupoSom.check(R.id.somNenhum);
                break;
            default:
                grupoSom.check(R.id.somCelular);
        }
        campoRotina.setText(p.isNull("nome_rotina_alexa") ? "" : p.optString("nome_rotina_alexa"));
        campoLimite.setText(numeroCurto(p.optDouble("limite_temp_externa")));
        campoAlvo.setText(numeroCurto(p.optDouble("temp_alvo_ar")));
        mostrarSom(grupoSom.getCheckedRadioButtonId());
    }

    private void mostrarSom(int id) {
        campoRotina.setVisibility(id == R.id.somAlexa ? View.VISIBLE : View.GONE);
        ((android.widget.TextView) findViewById(R.id.textoSom)).setText(
                id == R.id.somAlexa ? "A Alexa executa a rotina com esse nome (som relaxante)."
                : id == R.id.somNenhum ? "Nenhum som é sugerido."
                : "O aviso no celular traz o botão \"Tocar áudio relaxante\".");
    }

    /** 28.0 → "28"; 23.5 → "23,5". */
    private static String numeroCurto(double v) {
        return v == Math.rint(v) ? String.valueOf((long) v) : String.valueOf(v).replace('.', ',');
    }

    private void salvar() {
        if (atuais == null) {
            avisar("Aguarde carregar as preferências.");
            return;
        }
        try {
            int som = grupoSom.getCheckedRadioButtonId();
            String rotina = campoRotina.getText().toString().trim();
            JSONObject p = new JSONObject()
                    .put("luz_ativa", chaveLuz.isChecked())
                    .put("ar_ativo", chaveAr.isChecked())
                    .put("voz_ativa", chaveVoz.isChecked())
                    .put("tipo_som", som == R.id.somAlexa ? "ROTINA_ALEXA"
                            : som == R.id.somNenhum ? "NENHUM" : "CELULAR")
                    .put("nome_rotina_alexa", rotina.isEmpty() ? JSONObject.NULL : rotina)
                    .put("limite_temp_externa", numero(campoLimite))
                    .put("temp_alvo_ar", numero(campoAlvo))
                    .put("pausado", atuais.optBoolean("pausado"));
            rodar(() -> cliente().gravarPreferencias(p), r -> {
                atuais = r;
                avisar("Ajustes salvos.");
                finish();
            });
        } catch (NumberFormatException e) {
            avisar("Temperaturas inválidas.");
        } catch (org.json.JSONException e) {
            avisar("Erro ao montar as preferências.");
        }
    }

    private static double numero(EditText campo) {
        return Double.parseDouble(campo.getText().toString().replace(',', '.').trim());
    }
}
