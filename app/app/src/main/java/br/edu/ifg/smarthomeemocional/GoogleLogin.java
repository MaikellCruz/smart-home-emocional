package br.edu.ifg.smarthomeemocional;

import android.app.Activity;
import android.os.CancellationSignal;

import androidx.credentials.Credential;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.CustomCredential;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.exceptions.GetCredentialCancellationException;
import androidx.credentials.exceptions.GetCredentialException;

import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption;
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential;

/**
 * Pede ao Android (Credential Manager) que a pessoa escolha a conta Google e devolve o
 * token de identidade. O app não lê nada da conta: só repassa o token ao servidor, que
 * confere a assinatura com o Google. O ID de cliente Web vem do servidor
 * (GET /v1/conta/estado → google_client_id).
 */
public final class GoogleLogin {

    public interface Resultado {
        void ok(String idToken);

        void erro(String mensagem);
    }

    private GoogleLogin() {
    }

    public static void obterIdToken(Activity tela, String clientIdWeb, Resultado resultado) {
        if (clientIdWeb == null || clientIdWeb.isEmpty()) {
            resultado.erro("A recuperação com o Google não está configurada no servidor.");
            return;
        }
        GetSignInWithGoogleOption opcao = new GetSignInWithGoogleOption.Builder(clientIdWeb).build();
        GetCredentialRequest pedido = new GetCredentialRequest.Builder()
                .addCredentialOption(opcao).build();
        CredentialManager.create(tela).getCredentialAsync(tela, pedido, new CancellationSignal(),
                tela.getMainExecutor(),
                new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
                    @Override
                    public void onResult(GetCredentialResponse resposta) {
                        Credential c = resposta.getCredential();
                        if (c instanceof CustomCredential && GoogleIdTokenCredential
                                .TYPE_GOOGLE_ID_TOKEN_CREDENTIAL.equals(c.getType())) {
                            resultado.ok(GoogleIdTokenCredential.createFrom(c.getData()).getIdToken());
                        } else {
                            resultado.erro("Resposta inesperada do Google.");
                        }
                    }

                    @Override
                    public void onError(GetCredentialException e) {
                        resultado.erro(e instanceof GetCredentialCancellationException
                                ? "Cancelado." : "Não foi possível usar a conta Google neste celular.");
                    }
                });
    }
}
