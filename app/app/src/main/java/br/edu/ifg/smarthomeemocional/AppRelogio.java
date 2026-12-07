package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;

import java.util.List;
import java.util.Locale;

/**
 * Abre o app do fabricante do relógio (Haylou Fun), que sincroniza o relógio ao abrir.
 * Não há forma pública de pedir a sincronização sem abrir o app; por isso o botão abre o
 * app e, quando a pessoa volta, o Início sincroniza sozinho.
 *
 * O app é encontrado pelo nome ("Haylou") entre os apps com ícone na tela inicial, para não
 * depender de um nome de pacote fixo. Exige o bloco <queries> no AndroidManifest (Android 11+).
 */
public final class AppRelogio {

    static final String TRECHO_DO_NOME = "haylou";

    private AppRelogio() {
    }

    /** Intent para abrir o app do relógio, ou null se ele não estiver instalado. */
    public static Intent intentParaAbrir(Context contexto) {
        PackageManager pm = contexto.getPackageManager();
        List<ResolveInfo> apps = pm.queryIntentActivities(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0);
        for (ResolveInfo app : apps) {
            String nome = String.valueOf(app.loadLabel(pm)).toLowerCase(Locale.ROOT);
            String pacote = app.activityInfo.packageName;
            if (nome.contains(TRECHO_DO_NOME) || pacote.toLowerCase(Locale.ROOT).contains(TRECHO_DO_NOME)) {
                return pm.getLaunchIntentForPackage(pacote);
            }
        }
        return null;
    }

    /** Abre o app do relógio. Devolve false se não encontrou. */
    public static boolean abrir(Context contexto) {
        Intent i = intentParaAbrir(contexto);
        if (i == null) {
            return false;
        }
        contexto.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        return true;
    }
}
