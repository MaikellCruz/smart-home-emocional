package br.edu.ifg.smarthomeemocional;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.CompoundButton;
import android.widget.RadioGroup;
import android.widget.TextView;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.appcompat.app.AlertDialog;

import org.json.JSONObject;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.Locale;

/**
 * Ajustes: aparência, calibração, ajustes da casa, horário de silêncio, som relaxante, pausa,
 * privacidade (política, exportar e excluir dados) e o
 * acesso à Área do desenvolvedor (onde ficam conexão, coleta, regras e demonstração).
 */
public class AjustesActivity extends TelaBase {

    private CompoundButton chavePausar;
    private boolean atualizandoChave;
    private ActivityResultLauncher<String> criarArquivo;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_ajustes);
        configurarBarra("Ajustes");
        configurarNavegacao(R.id.nav_ajustes);

        RadioGroup tema = findViewById(R.id.grupoTema);
        String atual = config.getTema();
        tema.check("CLARO".equals(atual) ? R.id.temaClaro
                : "ESCURO".equals(atual) ? R.id.temaEscuro : R.id.temaAuto);
        tema.setOnCheckedChangeListener((g, id) -> {
            String novo = id == R.id.temaClaro ? "CLARO" : id == R.id.temaEscuro ? "ESCURO" : "AUTO";
            config.setTema(novo);
            App.aplicarTema(novo); // recria as telas abertas com o novo tema
        });

        chavePausar = findViewById(R.id.chavePausar);
        chavePausar.setOnCheckedChangeListener((b, ligado) -> {
            if (!atualizandoChave) {
                pausar(ligado);
            }
        });

        findViewById(R.id.linhaConta).setOnClickListener(v -> abrir(ContaActivity.class));
        findViewById(R.id.linhaCalibracao).setOnClickListener(v -> abrir(CalibracaoActivity.class));
        findViewById(R.id.linhaCasa).setOnClickListener(v -> abrir(PreferenciasActivity.class));
        findViewById(R.id.linhaRede).setOnClickListener(v -> abrir(RedeActivity.class));
        findViewById(R.id.linhaSilencio).setOnClickListener(v -> abrir(SilencioActivity.class));
        findViewById(R.id.linhaSom).setOnClickListener(v -> escolherSom());
        findViewById(R.id.linhaPolitica).setOnClickListener(v ->
                abrir(PoliticaPrivacidadeActivity.class));
        findViewById(R.id.linhaExcluir).setOnClickListener(v -> confirmarExclusao());
        // o usuário escolhe onde salvar (Downloads, Drive...); o app não pede permissão de arquivos
        criarArquivo = registerForActivityResult(
                new ActivityResultContracts.CreateDocument("application/json"), this::exportar);
        findViewById(R.id.linhaExportar).setOnClickListener(v -> {
            if (config.getUrlServidor().isEmpty()) {
                avisar("Configure a conexão primeiro.");
                return;
            }
            criarArquivo.launch("smart-home-emocional-dados-" + LocalDate.now() + ".json");
        });
        findViewById(R.id.linhaDesenvolvedor).setOnClickListener(v ->
                abrir(DesenvolvedorActivity.class));

        ((TextView) findViewById(R.id.textoVersao)).setText(
                "Smart Home Emocional · TCC TADS · IFG Câmpus Jataí\nUso não clínico");
    }

    @Override
    protected void onResume() {
        super.onResume();
        mostrarSom();
        String nome = config.getNomeConta();
        ((TextView) findViewById(R.id.textoInicialConta)).setText(
                nome.isEmpty() ? "?" : nome.substring(0, 1).toUpperCase());
        ((TextView) findViewById(R.id.subConta)).setText(config.isContaAtiva()
                ? nome + " · " + config.getEmailConta() : "Sem conta neste aparelho");
        if (config.getUrlServidor().isEmpty()) {
            return;
        }
        rodar(() -> cliente().lerPreferencias(), p -> {
            atualizandoChave = true;
            chavePausar.setChecked(p.optBoolean("pausado"));
            atualizandoChave = false;
        });
        rodar(() -> cliente().lerSilencio(), h ->
                ((TextView) findViewById(R.id.subSilencio)).setText(h.optBoolean("ativo")
                        ? "Das " + h.optString("inicio") + " às " + h.optString("fim")
                        : "Desligado"));
        rodar(() -> cliente().linhaDeBase(), b ->
                ((TextView) findViewById(R.id.subCalibracao)).setText(b.optBoolean("calibrado")
                        ? String.format(Locale.ROOT, "Seu padrão: %d bpm", Math.round(b.optDouble("mu")))
                        : "Ainda não calibrado"));
    }

    // ---------- som relaxante (só no celular) ----------

    private void mostrarSom() {
        boolean musica = "MUSICA".equals(config.getAudioPadrao());
        ((TextView) findViewById(R.id.subSom)).setText(musica ? "Minha música" : "Ruído marrom");
    }

    private void escolherSom() {
        String[] opcoes = {"Ruído marrom", "Minha música"};
        int marcado = "MUSICA".equals(config.getAudioPadrao()) ? 1 : 0;
        new AlertDialog.Builder(this)
                .setTitle("Som ao tocar o áudio relaxante")
                .setSingleChoiceItems(opcoes, marcado, (d, qual) -> {
                    config.setAudioPadrao(qual == 1 ? "MUSICA" : "RUIDO");
                    mostrarSom();
                    d.dismiss();
                    if (qual == 1 && config.getMusica().isEmpty()) {
                        avisar("Escolha a música na tela de Áudio.");
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    // ---------- pausa ----------

    private void pausar(boolean pausado) {
        if (config.getUrlServidor().isEmpty()) {
            avisar("Configure a conexão primeiro.");
            return;
        }
        rodar(() -> {
            JSONObject prefs = cliente().lerPreferencias();
            prefs.put("pausado", pausado);
            return cliente().gravarPreferencias(prefs);
        }, r -> avisar(pausado ? "Automações pausadas." : "Automações retomadas."));
    }

    // ---------- exportação (LGPD, portabilidade) ----------

    private void exportar(Uri destino) {
        if (destino == null) {
            return; // desistiu de escolher o local
        }
        avisar("Exportando…");
        rodar(() -> {
            JSONObject dados = cliente().exportarDados();
            try (OutputStream saida = getContentResolver().openOutputStream(destino)) {
                saida.write(dados.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            JSONObject resumo = new JSONObject();
            resumo.put("amostras", dados.optJSONArray("amostras") == null ? 0
                    : dados.optJSONArray("amostras").length());
            return resumo;
        }, r -> avisar("Arquivo salvo com " + r.optInt("amostras") + " medições."));
    }

    // ---------- exclusão de dados (LGPD) ----------

    private void confirmarExclusao() {
        new AlertDialog.Builder(this)
                .setTitle("Excluir meus dados?")
                .setMessage("Apaga do servidor todas as medições, avaliações, calibrações, "
                        + "autorrelatos e o histórico de ajustes. Não pode ser desfeito. "
                        + "Preferências e configurações são mantidas.")
                .setPositiveButton("Excluir", (d, w) -> rodar(() -> cliente().excluirDados(), r -> {
                    avisar("Seus dados foram excluídos.");
                    startActivity(new Intent(this, MainActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
                }))
                .setNegativeButton("Cancelar", null)
                .show();
    }
}
