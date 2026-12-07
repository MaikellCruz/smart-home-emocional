package br.edu.ifg.smarthomeemocional;

import android.app.Activity;
import android.app.Application;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;

import androidx.appcompat.app.AppCompatDelegate;

/**
 * Aplica o tema escolhido e cuida do bloqueio por digital (ligado por padrão quando há conta):
 * o app pede a digital ou o bloqueio de tela ao ser aberto e ao voltar depois de mais de
 * 1 minuto em segundo plano.
 */
public class App extends Application {

    static final long TEMPO_SEM_PEDIR_MS = 60_000;

    private static boolean desbloqueado;
    private static long foiParaFundoEm; // 0 = ainda não saiu do app desde que abriu
    private int telasVisiveis;

    /** Chamado pela tela de bloqueio (e ao ligar a opção) depois de a digital ser aceita. */
    static void desbloquear() {
        desbloqueado = true;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        Reconexao.iniciar(this); // etapa 10: reencontra o servidor se o IP mudar
        aplicarTema(new Config(this).getTema());
        registerActivityLifecycleCallbacks(new ActivityLifecycleCallbacks() {
            @Override
            public void onActivityStarted(Activity tela) {
                if (telasVisiveis == 0 && foiParaFundoEm != 0
                        && SystemClock.elapsedRealtime() - foiParaFundoEm > TEMPO_SEM_PEDIR_MS) {
                    desbloqueado = false; // ficou tempo demais fora: pede de novo
                }
                telasVisiveis++;
                Config c = new Config(tela);
                if (!desbloqueado && !isenta(tela) && c.isBloqueioDigital() && c.isContaAtiva()) {
                    tela.startActivity(new Intent(tela, BloqueioActivity.class));
                }
            }

            @Override
            public void onActivityStopped(Activity tela) {
                telasVisiveis--;
                if (telasVisiveis == 0) {
                    foiParaFundoEm = SystemClock.elapsedRealtime();
                }
            }

            @Override
            public void onActivityCreated(Activity tela, Bundle estado) {
            }

            @Override
            public void onActivityResumed(Activity tela) {
            }

            @Override
            public void onActivityPaused(Activity tela) {
            }

            @Override
            public void onActivitySaveInstanceState(Activity tela, Bundle estado) {
            }

            @Override
            public void onActivityDestroyed(Activity tela) {
            }
        });
    }

    /** Telas que aparecem antes de entrar (ou a própria tela de bloqueio). */
    private static boolean isenta(Activity tela) {
        return tela instanceof BloqueioActivity || tela instanceof AberturaActivity
                || tela instanceof EntrarActivity || tela instanceof CriarContaActivity
                || tela instanceof RecuperarActivity || tela instanceof AssistenteActivity;
    }

    public static void aplicarTema(String tema) {
        int modo;
        switch (tema) {
            case "CLARO":
                modo = AppCompatDelegate.MODE_NIGHT_NO;
                break;
            case "ESCURO":
                modo = AppCompatDelegate.MODE_NIGHT_YES;
                break;
            default:
                modo = AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM;
        }
        AppCompatDelegate.setDefaultNightMode(modo);
    }
}
