package br.edu.ifg.smarthomeemocional;

import android.app.Activity;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.CancellationSignal;

/**
 * Desbloqueio com a digital ou com o bloqueio de tela do celular (PIN, padrão, senha).
 * Usa a API do próprio Android (sem biblioteca extra). Nada sai do celular: o Android só
 * diz ao app se a pessoa se identificou.
 */
public final class Biometria {

    public static final int AUTENTICADORES = BiometricManager.Authenticators.BIOMETRIC_STRONG
            | BiometricManager.Authenticators.DEVICE_CREDENTIAL;

    public interface Resultado {
        void ok();

        void falhou(String mensagem);
    }

    private Biometria() {
    }

    /** O celular tem digital ou bloqueio de tela configurado. */
    public static boolean disponivel(Activity tela) {
        BiometricManager bm = tela.getSystemService(BiometricManager.class);
        return bm != null && bm.canAuthenticate(AUTENTICADORES) == BiometricManager.BIOMETRIC_SUCCESS;
    }

    public static void pedir(Activity tela, Resultado resultado) {
        BiometricPrompt prompt = new BiometricPrompt.Builder(tela)
                .setTitle("Desbloquear o Smart Home Emocional")
                .setSubtitle("Use a digital ou o bloqueio de tela")
                .setAllowedAuthenticators(AUTENTICADORES)
                .build();
        prompt.authenticate(new CancellationSignal(), tela.getMainExecutor(),
                new BiometricPrompt.AuthenticationCallback() {
                    @Override
                    public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                        resultado.ok();
                    }

                    @Override
                    public void onAuthenticationError(int codigo, CharSequence mensagem) {
                        resultado.falhou(String.valueOf(mensagem));
                    }
                });
    }
}
