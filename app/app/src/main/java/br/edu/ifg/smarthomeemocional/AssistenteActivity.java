package br.edu.ifg.smarthomeemocional;

import android.Manifest;
import android.animation.ObjectAnimator;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.Settings;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;

import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.appcompat.app.AlertDialog;

import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanner;
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Assistente de primeira configuração (7 passos numa só tela). Etapa 10: o passo 1 procura o
 * servidor na rede e pede o código de 6 dígitos; o passo 2 acha o Home Assistant e entra com a
 * conta dele (sem colar token). QR e digitação continuam como alternativas.
 *
 * 0 boas-vindas · 1 servidor · 2 Home Assistant · 3 aparelhos · 4 permissões ·
 * 5 calibração · 6 tudo pronto.
 *
 * O servidor guarda o Home Assistant e a escolha dos aparelhos (rotas /v1/casa/*).
 * Parear um aparelho NOVO continua sendo feito no próprio Home Assistant.
 */
public class AssistenteActivity extends TelaBase {

    private static final int ULTIMO = 6;
    private static final String[] TIPOS = {"LUZ", "AR", "VOZ"};

    private int passo;
    private final View[] passos = new View[ULTIMO + 1];
    private TextView textoPasso;
    private LinearLayout barras;
    private View botaoVoltar;
    private TextView botaoPrincipal;
    private TextView botaoSecundario;
    private final Handler handler = new Handler(Looper.getMainLooper());

    private LeitorHealthConnect leitor;
    private JSONObject haAtual; // resposta de GET /v1/casa/ha
    private boolean haPulado;
    private boolean aparelhosCarregados;
    private boolean calibrarAgora;
    /** Nome escolhido por tipo, para o resumo final. */
    private final Map<String, String> nomesEscolhidos = new HashMap<>();

    // etapa 10: passo 1 em modos (procurar na rede → código; dicas; manual) e passo 2
    // (Home Assistant achado pelo servidor → "Entrar com o Home Assistant"; manual; conectado)
    private static final String PROCURAR = "PROCURAR";
    private static final String CODIGO = "CODIGO";
    private static final String PROBLEMA = "PROBLEMA";
    private static final String MANUAL = "MANUAL";
    private static final String CONECTADO = "CONECTADO";
    private String modo1 = PROCURAR;
    private String modoHa = PROCURAR;
    private boolean procurouUmaVez;
    private boolean procurando;
    private Descoberta.Achado servidorEscolhido;
    private String haEscolhida;
    private boolean aguardandoLoginHa;
    private boolean haFalhou;
    private final List<ObjectAnimator> radar = new ArrayList<>();

    private ActivityResultLauncher<Intent> abrirConta;
    private ActivityResultLauncher<String[]> pedirSaude;
    private ActivityResultLauncher<String> pedirNotificacao;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        definirLayout(R.layout.activity_assistente);
        leitor = new LeitorHealthConnect(this);

        int[] ids = {R.id.passo0, R.id.passo1, R.id.passo2, R.id.passo3, R.id.passo4,
                R.id.passo5, R.id.passo6};
        for (int i = 0; i < ids.length; i++) {
            passos[i] = findViewById(ids[i]);
        }
        textoPasso = findViewById(R.id.textoPasso);
        barras = findViewById(R.id.barras);
        botaoVoltar = findViewById(R.id.botaoVoltar);
        botaoPrincipal = findViewById(R.id.botaoPrincipal);
        botaoSecundario = findViewById(R.id.botaoSecundario);

        abrirConta = registerForActivityResult(
                new ActivityResultContracts.StartActivityForResult(), r -> {
                    if (r.getResultCode() == RESULT_OK) {
                        depoisDaConta();
                    }
                });
        pedirSaude = registerForActivityResult(
                new ActivityResultContracts.RequestMultiplePermissions(), r -> atualizarPermissoes());
        pedirNotificacao = registerForActivityResult(
                new ActivityResultContracts.RequestPermission(), r -> atualizarPermissoes());

        botaoVoltar.setOnClickListener(v -> voltar());
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                voltar();
            }
        });
        botaoPrincipal.setOnClickListener(v -> avancar());
        botaoSecundario.setOnClickListener(v -> secundario());

        // passo 1
        ((EditText) findViewById(R.id.campoServidor)).setText(config.getUrlServidor());
        ((EditText) findViewById(R.id.campoCodigo)).setText(config.getToken());
        findViewById(R.id.botaoQr).setOnClickListener(v -> lerQr());
        findViewById(R.id.botaoIrQr).setOnClickListener(v -> lerQr());
        findViewById(R.id.botaoIrManual).setOnClickListener(v -> modo1(MANUAL));
        // passo 2
        findViewById(R.id.botaoComoChave).setOnClickListener(v -> explicarChave());
        findViewById(R.id.botaoHaAvancado).setOnClickListener(v -> modoHa(MANUAL));
        // passo 3
        findViewById(R.id.testarLuz).setOnClickListener(v -> testar("LUZ", R.id.grupoLuz));
        findViewById(R.id.testarAr).setOnClickListener(v -> testar("AR", R.id.grupoAr));
        findViewById(R.id.testarVoz).setOnClickListener(v -> testar("VOZ", R.id.grupoVoz));
        // passo 4
        findViewById(R.id.botaoSaude).setOnClickListener(v -> {
            if (!leitor.disponivel()) {
                avisar("Health Connect indisponível neste aparelho (exige Android 14+).");
                return;
            }
            pedirSaude.launch(LeitorHealthConnect.PERMISSOES);
        });
        findViewById(R.id.botaoNotif).setOnClickListener(v ->
                pedirNotificacao.launch(Manifest.permission.POST_NOTIFICATIONS));
        findViewById(R.id.botaoBateria).setOnClickListener(v -> pedirBateria());
        findViewById(R.id.botaoPolitica).setOnClickListener(v -> abrir(PoliticaPrivacidadeActivity.class));
        // passo 5
        ((RadioGroup) findViewById(R.id.grupoCalibrar)).setOnCheckedChangeListener(
                (g, id) -> calibrarAgora = id == R.id.calibrarAgora);

        mostrar(0);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (passo == 4) {
            atualizarPermissoes(); // volta das telas de permissão do Android
        } else if (passo == 2 && aguardandoLoginHa) {
            conferirLoginHa(); // voltou do navegador (login no Home Assistant)
        }
    }

    // ---------- navegação ----------

    private void mostrar(int novo) {
        passo = novo;
        for (int i = 0; i <= ULTIMO; i++) {
            passos[i].setVisibility(i == novo ? View.VISIBLE : View.GONE);
        }
        boolean meio = novo >= 1 && novo <= 5;
        textoPasso.setText(meio ? "Passo " + novo + " de 5" : "");
        barras.setVisibility(meio ? View.VISIBLE : View.INVISIBLE);
        for (int i = 0; i < barras.getChildCount(); i++) {
            barras.getChildAt(i).setBackgroundTintList(ColorStateList.valueOf(
                    getColor(i < novo ? R.color.primaria : R.color.borda)));
        }
        botaoVoltar.setVisibility(novo == 0 || novo == ULTIMO ? View.INVISIBLE : View.VISIBLE);

        String principal = novo == 0 ? "Começar" : novo == 5 ? "Concluir"
                : novo == ULTIMO ? "Ir para o início" : "Continuar";
        botaoPrincipal.setText(principal);
        String sec = novo == 0 ? "Já configurei antes" : novo == 2 ? "Pular por enquanto" : null;
        botaoSecundario.setVisibility(sec == null ? View.GONE : View.VISIBLE);
        if (sec != null) {
            botaoSecundario.setText(sec);
        }
        ((android.widget.ScrollView) findViewById(R.id.rolagem)).scrollTo(0, 0);

        if (novo == 1) {
            modo1(modo1);
            if (PROCURAR.equals(modo1) && !procurouUmaVez) {
                procurarServidores();
            }
        } else if (novo == 2) {
            entrarHa();
        } else if (novo == 3 && !aparelhosCarregados) {
            carregarAparelhos();
        } else if (novo == 4) {
            atualizarPermissoes();
        } else if (novo == ULTIMO) {
            montarResumo();
        }
    }

    private void voltar() {
        if (passo == 1 && !PROCURAR.equals(modo1)) {
            modo1(MANUAL.equals(modo1) ? PROBLEMA : PROCURAR);
            return;
        }
        if (passo == 2 && MANUAL.equals(modoHa) && !(haAtual != null && haAtual.optBoolean("configurado"))) {
            modoHa(PROCURAR);
            return;
        }
        if (passo == 0 || passo == ULTIMO) {
            finish();
        } else if (passo == 4 && haPulado) {
            mostrar(2);
        } else {
            mostrar(passo - 1);
        }
    }

    private void avancar() {
        switch (passo) {
            case 0:
                mostrar(1);
                break;
            case 1:
                if (CODIGO.equals(modo1)) {
                    parear();
                } else if (MANUAL.equals(modo1)) {
                    conectarServidor();
                } else {
                    modo1(PROCURAR);
                    procurarServidores();
                }
                break;
            case 2:
                if (CONECTADO.equals(modoHa) && haFalhou) {
                    haFalhou = false;
                    modoHa(PROCURAR);
                    procurarHa();
                } else if (CONECTADO.equals(modoHa)) {
                    haPulado = false;
                    mostrar(3);
                } else if (MANUAL.equals(modoHa)) {
                    conectarHa();
                } else if (haEscolhida != null) {
                    entrarComHa();
                } else {
                    procurarHa();
                }
                break;
            case 3:
                gravarAparelhos();
                break;
            case 4:
                concluirPermissoes();
                break;
            case 5:
                mostrar(ULTIMO);
                break;
            default:
                terminar();
        }
    }

    private void secundario() {
        if (passo == 2 && CONECTADO.equals(modoHa)) {
            modoHa(PROCURAR);
            procurarHa();
            return;
        }
        if (passo == 1) {
            if (MANUAL.equals(modo1)) {
                modo1(PROCURAR);
                procurarServidores();
            } else {
                modo1(PROBLEMA);
            }
            return;
        }
        if (passo == 0) { // já configurado: entra na conta
            config.setAssistenteConcluido(true);
            startActivity(new Intent(this, EntrarActivity.class));
            finish();
        } else if (passo == 2) {
            haPulado = true;
            mostrar(4);
        }
    }


    // ---------- 1. servidor ----------

    /** Troca o modo do passo 1 e os textos/botões da tela. */
    private void modo1(String modo) {
        modo1 = modo;
        findViewById(R.id.modoProcurar).setVisibility(PROCURAR.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.modoCodigo).setVisibility(CODIGO.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.modoProblema).setVisibility(PROBLEMA.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.modoManual).setVisibility(MANUAL.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.okServidor).setVisibility(View.GONE);
        String titulo;
        String texto;
        String principal;
        String sec = null;
        switch (modo) {
            case CODIGO:
                titulo = "Digite o código do computador";
                texto = "No computador, abra o atalho “Ligar Smart Home”. A página mostra um código de 6 dígitos.";
                principal = "Continuar";
                break;
            case PROBLEMA:
                titulo = "Não achei o servidor";
                texto = "Confira estes pontos e toque em procurar de novo.";
                principal = "Procurar de novo";
                break;
            case MANUAL:
                titulo = "Conecte o servidor da casa";
                texto = "É o computador que roda o Smart Home Emocional. Ele precisa estar ligado e na mesma rede Wi-Fi do celular.";
                principal = "Continuar";
                sec = "Procurar na rede";
                break;
            default:
                titulo = procurando ? "Procurando sua casa…" : "Sua casa na rede";
                texto = "Deixe o computador da casa ligado e o celular no mesmo Wi-Fi. Não precisa digitar nada.";
                principal = "Procurar de novo";
                sec = "Não encontrou? Ver outras formas";
        }
        ((TextView) findViewById(R.id.t1)).setText(titulo);
        ((TextView) findViewById(R.id.d1)).setText(texto);
        botaoPrincipal.setText(principal);
        botaoPrincipal.setEnabled(!(PROCURAR.equals(modo) && procurando));
        botaoSecundario.setVisibility(sec == null ? View.GONE : View.VISIBLE);
        if (sec != null) {
            botaoSecundario.setText(sec);
        }
        if (CODIGO.equals(modo)) {
            findViewById(R.id.campoPareamento).requestFocus();
        }
    }

    /** Escuta a rede por 5 s procurando servidores do Smart Home Emocional. */
    private void procurarServidores() {
        procurouUmaVez = true;
        procurando = true;
        modo1(PROCURAR);
        LinearLayout lista = findViewById(R.id.listaServidores);
        lista.removeAllViews();
        findViewById(R.id.rotuloAchados).setVisibility(View.GONE);
        TextView status = findViewById(R.id.textoProcurando);
        status.setText("Procurando…");
        status.setVisibility(View.VISIBLE);
        iniciarRadar();
        rodar(() -> Descoberta.procurar(this, 5000), achados -> {
            procurando = false;
            pararRadar();
            if (achados.isEmpty()) {
                modo1(PROBLEMA);
                return;
            }
            modo1(PROCURAR);
            status.setVisibility(View.GONE);
            findViewById(R.id.rotuloAchados).setVisibility(View.VISIBLE);
            for (Descoberta.Achado a : achados) {
                View item = getLayoutInflater().inflate(R.layout.item_achado, lista, false);
                ((TextView) item.findViewById(R.id.tituloAchado)).setText(a.nome);
                ((TextView) item.findViewById(R.id.subAchado)).setText(
                        "Smart Home Emocional · " + a.host);
                if (achados.size() == 1 || a.id.equals(config.getServidorId())) {
                    item.setBackgroundResource(R.drawable.bg_opcao_marcada);
                }
                item.setOnClickListener(v -> escolherServidor(a));
                lista.addView(item);
            }
        });
    }

    private void escolherServidor(Descoberta.Achado a) {
        servidorEscolhido = a;
        ((TextView) findViewById(R.id.nomeServidorCodigo)).setText(a.nome);
        ((TextView) findViewById(R.id.ipServidorCodigo)).setText(a.host);
        ((EditText) findViewById(R.id.campoPareamento)).setText("");
        modo1(CODIGO);
    }

    /** Troca o código de 6 dígitos pelo acesso e segue para a conta (como o QR). */
    private void parear() {
        String codigo = texto(R.id.campoPareamento).replaceAll("\\D", "");
        if (codigo.length() != 6 || servidorEscolhido == null) {
            avisar("Digite os 6 números que aparecem na tela do computador.");
            return;
        }
        String url = servidorEscolhido.url();
        botaoPrincipal.setEnabled(false);
        rodar(() -> {
            JSONObject r = new ClienteServidor(url, "").parear(codigo, ClienteServidor.nomeDoAparelho());
            config.salvarServidor(url, r.isNull("token") ? "" : r.optString("token"));
            config.setServidor(r.optString("servidor_id"), r.optString("nome"));
            return cliente().contaEstado();
        }, this::depoisDoServidor);
    }

    private void iniciarRadar() {
        pararRadar();
        int[] ids = {R.id.radar1, R.id.radar2};
        for (int i = 0; i < ids.length; i++) {
            View v = findViewById(ids[i]);
            ObjectAnimator a = ObjectAnimator.ofPropertyValuesHolder(v,
                    android.animation.PropertyValuesHolder.ofFloat("scaleX", 0.6f, 1.5f),
                    android.animation.PropertyValuesHolder.ofFloat("scaleY", 0.6f, 1.5f),
                    android.animation.PropertyValuesHolder.ofFloat("alpha", 0.45f, 0f));
            a.setDuration(2000);
            a.setRepeatCount(ObjectAnimator.INFINITE);
            a.setStartDelay(i * 1000L);
            a.start();
            radar.add(a);
        }
    }

    private void pararRadar() {
        for (ObjectAnimator a : radar) {
            a.cancel();
        }
        radar.clear();
        findViewById(R.id.radar1).setAlpha(0f);
        findViewById(R.id.radar2).setAlpha(0f);
    }

    private void lerQr() {
        GmsBarcodeScannerOptions opcoes = new GmsBarcodeScannerOptions.Builder()
                .setBarcodeFormats(Barcode.FORMAT_QR_CODE).build();
        GmsBarcodeScanner leitorQr = GmsBarcodeScanning.getClient(this, opcoes);
        leitorQr.startScan()
                .addOnSuccessListener(codigo -> {
                    try {
                        JSONObject j = new JSONObject(codigo.getRawValue());
                        ((EditText) findViewById(R.id.campoServidor)).setText(j.getString("servidor"));
                        ((EditText) findViewById(R.id.campoCodigo)).setText(j.optString("token"));
                        modo1(MANUAL);
                        conectarServidor();
                    } catch (Exception e) {
                        avisar("Esse código não é do Smart Home Emocional.");
                    }
                })
                .addOnFailureListener(e -> avisar("Não foi possível abrir o leitor de código QR."));
    }

    private void conectarServidor() {
        String url = texto(R.id.campoServidor);
        String codigo = texto(R.id.campoCodigo);
        if (url.isEmpty()) {
            avisar("Preencha o endereço do servidor.");
            return;
        }
        if (!url.startsWith("http")) {
            url = "http://" + url;
        }
        config.salvarServidor(url, codigo);
        botaoPrincipal.setEnabled(false);
        rodar(() -> {
            cliente().saude();
            JSONObject info = cliente().servidor(); // guarda a identidade: reencontra se o IP mudar
            config.setServidor(info.optString("servidor_id"), info.optString("nome"));
            JSONObject estado = cliente().contaEstado();
            if (!estado.optBoolean("existe")) {
                cliente().lerHa(); // sem conta, o código do servidor vale: confirma que está certo
            }
            return estado;
        }, this::depoisDoServidor);
    }

    /** Servidor confirmado (código, QR ou manual): conta antes de continuar. */
    private void depoisDoServidor(JSONObject estado) {
        botaoPrincipal.setEnabled(true);
        ((TextView) findViewById(R.id.okServidorTitulo)).setText("Servidor encontrado");
        ((TextView) findViewById(R.id.okServidorTexto)).setText(estado.optBoolean("existe")
                ? "Entre com a sua conta" : "Agora crie a sua conta");
        findViewById(R.id.okServidor).setVisibility(View.VISIBLE);
        // dados sensíveis: conta antes de continuar (criar, ou entrar se já existe)
        Intent i = new Intent(this, estado.optBoolean("existe")
                ? EntrarActivity.class : CriarContaActivity.class)
                .putExtra(EntrarActivity.EXTRA_PARA_ASSISTENTE, true);
        handler.postDelayed(() -> abrirConta.launch(i), 600);
    }

    /** Voltou da conta (criada ou login feito): lê o Home Assistant já com a sessão. */
    private void depoisDaConta() {
        rodar(() -> cliente().lerHa(), ha -> {
            haAtual = ha;
            mostrar(2);
        });
    }

    // ---------- 2. Home Assistant ----------

    private void entrarHa() {
        findViewById(R.id.okHa).setVisibility(View.GONE);
        if (haAtual != null && haAtual.optBoolean("configurado")) {
            ((EditText) findViewById(R.id.campoHa)).setText(haAtual.optString("url"));
            ((EditText) findViewById(R.id.campoChave)).setHint("Já conectado: deixe em branco para manter");
            mostrarHaConectado("Home Assistant já conectado", "app".equals(haAtual.optString("origem"))
                    ? haAtual.optString("url") : "Configurado no arquivo .env do servidor");
            return;
        }
        modoHa(PROCURAR);
        procurarHa();
    }

    private void modoHa(String modo) {
        modoHa = modo;
        findViewById(R.id.modoHaProcurar).setVisibility(PROCURAR.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.modoHaManual).setVisibility(MANUAL.equals(modo) ? View.VISIBLE : View.GONE);
        findViewById(R.id.modoHaConectado).setVisibility(CONECTADO.equals(modo) ? View.VISIBLE : View.GONE);
        String titulo;
        String texto;
        String principal;
        switch (modo) {
            case MANUAL:
                titulo = "Ligue o Home Assistant";
                texto = "É por ele que o sistema controla os aparelhos. O endereço e a chave ficam guardados só no servidor da casa.";
                principal = "Continuar";
                break;
            case CONECTADO:
                titulo = "Casa conectada";
                texto = "Encontrei estes aparelhos. No próximo passo você escolhe qual é qual e testa cada um.";
                principal = "Escolher aparelhos";
                break;
            default:
                titulo = "Conecte o Home Assistant";
                texto = "É ele que fala com a luminária, o ar-condicionado e a Alexa.";
                principal = haEscolhida != null ? "Entrar com o Home Assistant" : "Procurar de novo";
        }
        ((TextView) findViewById(R.id.t2)).setText(titulo);
        ((TextView) findViewById(R.id.d2)).setText(texto);
        botaoPrincipal.setText(principal);
        botaoSecundario.setVisibility(View.VISIBLE);
        botaoSecundario.setText(CONECTADO.equals(modo) ? "Conectar de outro jeito" : "Pular por enquanto");
    }

    /** O servidor (que está na mesma rede do Home Assistant) procura e devolve a lista. */
    private void procurarHa() {
        LinearLayout lista = findViewById(R.id.listaHa);
        lista.removeAllViews();
        TextView status = findViewById(R.id.textoHaProcurando);
        status.setText("Procurando o Home Assistant na rede…");
        status.setVisibility(View.VISIBLE);
        botaoPrincipal.setEnabled(false);
        rodar(() -> cliente().procurarHa(), r -> {
            botaoPrincipal.setEnabled(true);
            JSONArray achados = r.optJSONArray("encontrados");
            int n = achados == null ? 0 : achados.length();
            haEscolhida = n == 1 ? achados.optJSONObject(0).optString("url") : null;
            status.setText(n == 0 ? "Não achei o Home Assistant nesta rede. Ele está ligado? "
                    + "Se preferir, use o avançado para digitar o endereço."
                    : n == 1 ? "Achei este na sua rede:" : "Achei estes na sua rede. Toque no seu:");
            for (int i = 0; i < n; i++) {
                JSONObject a = achados.optJSONObject(i);
                String url = a.optString("url");
                View item = getLayoutInflater().inflate(R.layout.item_achado, lista, false);
                ((android.widget.ImageView) item.findViewById(R.id.iconeAchado)).setImageResource(R.drawable.ic_casa);
                ((TextView) item.findViewById(R.id.tituloAchado)).setText(a.optString("nome", "Home Assistant"));
                ((TextView) item.findViewById(R.id.subAchado)).setText(url.replace("http://", ""));
                ((TextView) item.findViewById(R.id.acaoAchado)).setText(url.equals(haEscolhida) ? "✓" : "Usar");
                if (url.equals(haEscolhida)) {
                    item.setBackgroundResource(R.drawable.bg_opcao_marcada);
                }
                item.setOnClickListener(v -> {
                    haEscolhida = url;
                    procurarHaMarcar(lista, item);
                });
                lista.addView(item);
            }
            modoHa(PROCURAR);
        });
    }

    private void procurarHaMarcar(LinearLayout lista, View escolhido) {
        for (int i = 0; i < lista.getChildCount(); i++) {
            View v = lista.getChildAt(i);
            v.setBackgroundResource(v == escolhido ? R.drawable.bg_opcao_marcada : R.drawable.bg_cartao_20);
            ((TextView) v.findViewById(R.id.acaoAchado)).setText(v == escolhido ? "✓" : "Usar");
        }
        modoHa(PROCURAR);
    }

    /** Abre a página de login do PRÓPRIO Home Assistant no navegador. */
    private void entrarComHa() {
        String url = haEscolhida;
        botaoPrincipal.setEnabled(false);
        rodar(() -> cliente().entrarHa(url), r -> {
            botaoPrincipal.setEnabled(true);
            aguardandoLoginHa = true;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(r.optString("endereco"))));
            } catch (android.content.ActivityNotFoundException e) {
                aguardandoLoginHa = false;
                avisar("Não encontrei um navegador neste celular.");
            }
        });
    }

    /** Voltou do navegador: o servidor já recebeu a chave? */
    private void conferirLoginHa() {
        rodar(() -> cliente().lerHa(), ha -> {
            boolean ok = ha.optBoolean("configurado") && (haEscolhida == null
                    || haEscolhida.equals(ha.optString("url")));
            if (!ok) {
                avisar("Ainda não recebi o login. Termine no navegador e volte ao app.");
                return;
            }
            aguardandoLoginHa = false;
            haAtual = ha;
            haPulado = false;
            aparelhosCarregados = false;
            mostrarHaConectado("Conectado ao Home Assistant", ha.optString("url"));
        });
    }

    private void mostrarHaConectado(String titulo, String texto) {
        haFalhou = false;
        Linhas.caixa(findViewById(R.id.okHaConectado), titulo, texto.replace("http://", ""), true);
        modoHa(CONECTADO);
        LinearLayout lista = findViewById(R.id.listaHaContagem);
        lista.removeAllViews();
        rodar(() -> cliente().aparelhos(), r -> {
            int[] n = new int[3];
            JSONArray l = r.optJSONArray("aparelhos");
            for (int i = 0; l != null && i < l.length(); i++) {
                String tipo = l.optJSONObject(i).optString("tipo");
                n["LUZ".equals(tipo) ? 0 : "AR".equals(tipo) ? 1 : 2]++;
            }
            lista.removeAllViews();
            Linhas.status(lista, R.drawable.ic_luz, "Luzes", null, String.valueOf(n[0]),
                    n[0] > 0 ? Linhas.Tom.OK : Linhas.Tom.ESPERA);
            Linhas.status(lista, R.drawable.ic_ar, "Ar-condicionado", null, String.valueOf(n[1]),
                    n[1] > 0 ? Linhas.Tom.OK : Linhas.Tom.ESPERA);
            Linhas.status(lista, R.drawable.ic_sino, "Alto-falantes (Alexa)", null, String.valueOf(n[2]),
                    n[2] > 0 ? Linhas.Tom.OK : Linhas.Tom.ESPERA);
            if (n[0] + n[1] + n[2] == 0) {
                avisar("O Home Assistant respondeu, mas sem luzes, ar ou alto-falantes.");
            }
        }, erro -> {
            // o Home Assistant salvo não respondeu (ex.: endereço antigo no .env)
            lista.removeAllViews();
            Linhas.status(lista, R.drawable.ic_casa, "Não consegui ler os aparelhos",
                    erro.paraUsuario(), "sem resposta", Linhas.Tom.RUIM);
            Linhas.caixa(findViewById(R.id.okHaConectado), "O Home Assistant não respondeu",
                    "Toque em “Conectar de novo” para procurar e entrar com ele.", false);
            botaoPrincipal.setText("Conectar de novo");
            haFalhou = true;
        });
    }

    private void conectarHa() {
        String url = texto(R.id.campoHa);
        String chave = texto(R.id.campoChave);
        boolean jaConectado = haAtual != null && haAtual.optBoolean("configurado");
        if (chave.isEmpty() && jaConectado) {
            haPulado = false;
            mostrar(3);
            return;
        }
        if (url.isEmpty() || chave.isEmpty()) {
            avisar("Preencha o endereço e a chave do Home Assistant.");
            return;
        }
        final String endereco = url.startsWith("http") ? url : "http://" + url;
        botaoPrincipal.setEnabled(false);
        rodar(() -> cliente().gravarHa(endereco, chave), r -> {
            botaoPrincipal.setEnabled(true);
            haAtual = r;
            haPulado = false;
            aparelhosCarregados = false;
            mostrarHaConectado("Home Assistant conectado", r.optString("url"));
        });
    }

    private void explicarChave() {
        new AlertDialog.Builder(this)
                .setTitle("Chave do Home Assistant")
                .setMessage("1. Abra o Home Assistant no navegador e entre com sua conta.\n"
                        + "2. Toque no seu nome (canto inferior esquerdo) e abra a aba Segurança.\n"
                        + "3. Em \"Tokens de acesso de longa duração\", toque em Criar token.\n"
                        + "4. Dê um nome (ex.: Smart Home Emocional), copie a chave e cole aqui.\n\n"
                        + "A chave aparece uma vez só. Ela fica guardada só no servidor da casa.")
                .setPositiveButton("Entendi", null)
                .show();
    }

    // ---------- 3. aparelhos ----------

    private void carregarAparelhos() {
        rodar(() -> cliente().aparelhos(), r -> {
            aparelhosCarregados = true;
            JSONObject escolhidos = r.optJSONObject("escolhidos");
            JSONArray lista = r.optJSONArray("aparelhos");
            preencher((RadioGroup) findViewById(R.id.grupoLuz), "LUZ", lista, escolhidos);
            preencher((RadioGroup) findViewById(R.id.grupoAr), "AR", lista, escolhidos);
            preencher((RadioGroup) findViewById(R.id.grupoVoz), "VOZ", lista, escolhidos);
        });
    }

    /** Uma opção por aparelho do tipo, mais "Não usar". Marca o que já está em uso. */
    private void preencher(RadioGroup grupo, String tipo, JSONArray lista, JSONObject escolhidos) {
        grupo.removeAllViews();
        String atual = escolhidos == null || escolhidos.isNull(tipo) ? null : escolhidos.optString(tipo);
        int marcar = -1;
        for (int i = 0; lista != null && i < lista.length(); i++) {
            JSONObject a = lista.optJSONObject(i);
            if (!tipo.equals(a.optString("tipo"))) {
                continue;
            }
            String eid = a.optString("entity_id");
            String rotulo = a.optString("nome") + (a.optBoolean("disponivel") ? "" : " (indisponível)")
                    + "\n" + eid;
            RadioButton b = opcao(grupo, rotulo, eid);
            if (eid.equals(atual)) {
                marcar = b.getId();
            }
        }
        RadioButton nenhum = opcao(grupo, "Não usar", null);
        grupo.check(marcar != -1 ? marcar : nenhum.getId());
    }

    private RadioButton opcao(RadioGroup grupo, String rotulo, String entityId) {
        RadioButton b = new RadioButton(this);
        b.setId(View.generateViewId());
        b.setText(rotulo);
        b.setTag(entityId);
        b.setTextSize(14);
        b.setTextColor(getColor(R.color.texto));
        b.setButtonTintList(ColorStateList.valueOf(getColor(R.color.primaria)));
        b.setBackgroundResource(R.drawable.bg_opcao);
        int p = (int) (10 * getResources().getDisplayMetrics().density);
        b.setPadding(p, p, p, p);
        b.setMinHeight((int) (52 * getResources().getDisplayMetrics().density));
        RadioGroup.LayoutParams lp = new RadioGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = grupo.getChildCount() == 0 ? 0 : p * 3 / 4;
        grupo.addView(b, lp);
        return b;
    }

    /** entity_id marcado no grupo, ou null ("Não usar"). */
    private String escolhido(int idGrupo) {
        RadioGroup g = findViewById(idGrupo);
        View v = g.findViewById(g.getCheckedRadioButtonId());
        return v == null ? null : (String) v.getTag();
    }

    private String nomeEscolhido(int idGrupo) {
        RadioGroup g = findViewById(idGrupo);
        View v = g.findViewById(g.getCheckedRadioButtonId());
        if (v == null || v.getTag() == null) {
            return "Não usar";
        }
        String t = ((RadioButton) v).getText().toString();
        int quebra = t.indexOf('\n');
        return quebra > 0 ? t.substring(0, quebra) : t;
    }

    private void testar(String tipo, int idGrupo) {
        String eid = escolhido(idGrupo);
        if (eid == null) {
            avisar("Escolha um aparelho para testar.");
            return;
        }
        TextView resultado = findViewById(R.id.textoTeste);
        resultado.setText("Testando…");
        resultado.setVisibility(View.VISIBLE);
        super.avisar("AR".equals(tipo)
                ? "Testando o ar… leva uns 15 segundos (a nuvem da LG é lenta)."
                : "Testando… olhe para o aparelho.");
        rodar(() -> cliente().testarAparelho(tipo, eid), r -> {
            String msg = r.optString("mensagem");
            resultado.setText(msg);
            super.avisar(msg); // aparece na tela mesmo se o texto estiver fora da vista
        });
    }

    private void gravarAparelhos() {
        if (!aparelhosCarregados) {
            avisar("Aguarde carregar os aparelhos.");
            return;
        }
        try {
            JSONObject escolha = new JSONObject();
            int[] grupos = {R.id.grupoLuz, R.id.grupoAr, R.id.grupoVoz};
            for (int i = 0; i < TIPOS.length; i++) {
                String eid = escolhido(grupos[i]);
                escolha.put(TIPOS[i], eid == null ? JSONObject.NULL : eid);
                nomesEscolhidos.put(TIPOS[i], nomeEscolhido(grupos[i]));
            }
            rodar(() -> cliente().escolherAparelhos(escolha), r -> mostrar(4));
        } catch (org.json.JSONException e) {
            avisar("Erro ao montar a escolha.");
        }
    }

    // ---------- 4. permissões ----------

    private boolean saudeOk() {
        if (!leitor.disponivel()) {
            return false;
        }
        for (String p : LeitorHealthConnect.PERMISSOES) {
            if (!leitor.temPermissao(p)) {
                return false;
            }
        }
        return true;
    }

    private boolean bateriaOk() {
        PowerManager pm = getSystemService(PowerManager.class);
        return pm != null && pm.isIgnoringBatteryOptimizations(getPackageName());
    }

    private void atualizarPermissoes() {
        marcar(R.id.botaoSaude, R.id.prontoSaude, saudeOk());
        marcar(R.id.botaoNotif, R.id.prontoNotif, Notificador.podeNotificar(this));
        marcar(R.id.botaoBateria, R.id.prontoBateria, bateriaOk());
    }

    private void marcar(int botao, int pronto, boolean ok) {
        findViewById(botao).setVisibility(ok ? View.GONE : View.VISIBLE);
        findViewById(pronto).setVisibility(ok ? View.VISIBLE : View.GONE);
    }

    private void pedirBateria() {
        try {
            startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    Uri.parse("package:" + getPackageName())));
        } catch (android.content.ActivityNotFoundException e) {
            startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
        }
    }

    private void concluirPermissoes() {
        if (!saudeOk()) {
            avisar("Permita o acesso aos batimentos e passos para continuar.");
            return;
        }
        if (!((CheckBox) findViewById(R.id.caixaConsentimento)).isChecked()) {
            avisar("Para continuar, marque que você concorda com o uso dos dados.");
            return;
        }
        rodar(() -> cliente().consentimento(true), r -> {
            config.setAutomatico(true);
            SincronizacaoWorker.agendar(this); // a coleta automática já fica ligada
            mostrar(5);
        });
    }

    // ---------- 6. resumo e fim ----------

    private void montarResumo() {
        StringBuilder sb = new StringBuilder();
        sb.append("Servidor: conectado\n");
        if (haPulado) {
            sb.append("Home Assistant: configurar depois\n");
        } else {
            sb.append("Luminária: ").append(valor("LUZ")).append('\n')
                    .append("Ar-condicionado: ").append(valor("AR")).append('\n')
                    .append("Alexa: ").append(valor("VOZ")).append('\n');
        }
        sb.append("Coleta automática: ligada\n");
        sb.append("Calibração: ").append(calibrarAgora ? "agora" : "amanhã cedo");
        ((TextView) findViewById(R.id.textoResumo)).setText(sb.toString());
    }

    private String valor(String tipo) {
        String n = nomesEscolhidos.get(tipo);
        return n == null ? "como já estava" : n;
    }

    private void terminar() {
        config.setAssistenteConcluido(true);
        irParaInicio(calibrarAgora);
    }

    private void irParaInicio(boolean abrirCalibracao) {
        startActivity(new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
        if (abrirCalibracao) {
            startActivity(new Intent(this, CalibracaoActivity.class));
        }
        finish();
    }

    /** Mensagens de erro também liberam o botão para tentar de novo. */
    @Override
    protected void avisar(String mensagem) {
        super.avisar(mensagem);
        if (botaoPrincipal != null) {
            botaoPrincipal.setEnabled(true);
        }
        if (procurando) { // a procura falhou (ex.: sem Wi-Fi)
            procurando = false;
            pararRadar();
            modo1(PROBLEMA);
        }
    }

    private String texto(int id) {
        return ((EditText) findViewById(id)).getText().toString().trim();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        pararRadar();
        handler.removeCallbacksAndMessages(null);
    }
}
