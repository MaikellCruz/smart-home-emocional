package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.Instant;
import java.util.UUID;

/**
 * O que aconteceu no celular enquanto ele estava sem servidor (etapa 10): episódios
 * detectados aqui, "Estou bem"/"Estou estressado", botões tocados.
 *
 * Fica nas preferências privadas do app. Cada item tem um id gerado aqui: se o envio cair
 * no meio, reenviar não duplica no servidor. Batimentos e passos NÃO entram aqui: o Health
 * Connect já guarda e o Sincronizador envia desde o último envio confirmado.
 */
public final class FilaOffline {

    static final int MAXIMO = 500;
    private static final Object TRAVA = new Object();

    private FilaOffline() {
    }

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences("fila_offline", Context.MODE_PRIVATE);
    }

    public static JSONArray itens(Context c) {
        try {
            return new JSONArray(prefs(c).getString("itens", "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    public static int tamanho(Context c) {
        return itens(c).length();
    }

    /** tipo: EPISODIO, AUTORRELATO ou ACAO. */
    public static void adicionar(Context c, String tipo, Instant momento, JSONObject dados) {
        synchronized (TRAVA) {
            JSONArray lista = itens(c);
            if (lista.length() >= MAXIMO) {
                lista.remove(0); // guarda os mais recentes
            }
            try {
                lista.put(new JSONObject()
                        .put("id_local", UUID.randomUUID().toString().replace("-", ""))
                        .put("tipo", tipo)
                        .put("momento", ClienteServidor.iso(momento))
                        .put("dados", dados == null ? new JSONObject() : dados));
            } catch (JSONException e) {
                return;
            }
            prefs(c).edit().putString("itens", lista.toString()).apply();
        }
    }

    /** Envia tudo; só apaga do celular depois que o servidor confirmou. Devolve quantos foram. */
    public static int enviar(Context c, ClienteServidor cliente) throws ErroServidor {
        JSONArray lista;
        synchronized (TRAVA) {
            lista = itens(c);
        }
        if (lista.length() == 0) {
            return 0;
        }
        cliente.enviarItensOffline(lista);
        synchronized (TRAVA) {
            // tira só os enviados (pode ter entrado item novo enquanto enviava)
            JSONArray atual = itens(c);
            JSONArray resto = new JSONArray();
            java.util.Set<String> enviados = new java.util.HashSet<>();
            for (int i = 0; i < lista.length(); i++) {
                enviados.add(lista.optJSONObject(i).optString("id_local"));
            }
            for (int i = 0; i < atual.length(); i++) {
                JSONObject it = atual.optJSONObject(i);
                if (it != null && !enviados.contains(it.optString("id_local"))) {
                    resto.put(it);
                }
            }
            prefs(c).edit().putString("itens", resto.toString()).apply();
        }
        return lista.length();
    }
}
