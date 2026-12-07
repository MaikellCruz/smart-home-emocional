package br.edu.ifg.smarthomeemocional;

import android.app.Activity;
import android.os.Bundle;

/**
 * Recebe smarthomeemocional://ha-conectado (botão "Voltar ao app" da página do servidor depois
 * do login no Home Assistant) e só fecha: o assistente, que estava por baixo, volta à frente
 * e confere sozinho se o Home Assistant foi conectado.
 */
public class RetornoHaActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        finish();
    }
}
