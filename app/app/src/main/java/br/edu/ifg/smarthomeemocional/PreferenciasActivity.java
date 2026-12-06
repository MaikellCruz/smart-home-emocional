package br.edu.ifg.smarthomeemocional;

import android.os.Bundle;
import android.widget.EditText;
import android.widget.RadioGroup;
import android.widget.Switch;

import org.json.JSONObject;

/** Preferências do usuário (GET/PUT /v1/preferencias). A pausa fica no painel. */
public class PreferenciasActivity extends TelaBase {

    private Switch chaveLuz;
    private Switch chaveAr;
    private Switch chaveVoz;
    private RadioGroup grupoSom;
    private EditText campoRotina;
    private EditText campoLimite;
    private EditText campoAlvo;
    private JSONObject atuais; // preferências lidas (mantém o campo "pausado")
    private RadioGroup grupoAudio;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_preferencias);
        chaveLuz = findViewById(R.id.chaveLuz);
        chaveAr = findViewById(R.id.chaveAr);
        chaveVoz = findViewById(R.id.chaveVoz);
        grupoSom = findViewById(R.id.grupoSom);
        campoRotina = findViewById(R.id.campoRotina);
        campoLimite = findViewById(R.id.campoLimite);
        campoAlvo = findViewById(R.id.campoAlvo);
        grupoAudio = findViewById(R.id.grupoAudio);
        grupoAudio.check("MUSICA".equals(config.getAudioPadrao()) ? R.id.audioMusica : R.id.audioRuido);
        // fica só no celular: o servidor não precisa saber qual áudio o app toca
        grupoAudio.setOnCheckedChangeListener((g, id) ->
                config.setAudioPadrao(id == R.id.audioMusica ? "MUSICA" : "RUIDO"));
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
        campoLimite.setText(String.valueOf(p.optDouble("limite_temp_externa")));
        campoAlvo.setText(String.valueOf(p.optDouble("temp_alvo_ar")));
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
                avisar("Preferências salvas.");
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
