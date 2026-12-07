package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Procura o servidor da casa na rede Wi-Fi (mDNS / DNS-SD), sem digitar IP (etapa 10).
 * O servidor se anuncia como "_smarthomeemo._tcp" com a identidade fixa no campo "id".
 * Bloqueia: chame fora da thread principal.
 */
public final class Descoberta {

    public static final String TIPO = "_smarthomeemo._tcp";

    /** Servidor encontrado na rede. */
    public static class Achado {
        public final String id;
        public final String nome;
        public final String host;
        public final int porta;

        Achado(String id, String nome, String host, int porta) {
            this.id = id;
            this.nome = nome;
            this.host = host;
            this.porta = porta;
        }

        public String url() {
            return "http://" + host + ":" + porta;
        }
    }

    private Descoberta() {
    }

    /** Escuta a rede por `tempoMs` e devolve os servidores achados (sem repetir). */
    public static List<Achado> procurar(Context contexto, long tempoMs) {
        NsdManager nsd = contexto.getSystemService(NsdManager.class);
        if (nsd == null) {
            return Collections.emptyList();
        }
        List<NsdServiceInfo> vistos = Collections.synchronizedList(new ArrayList<>());
        NsdManager.DiscoveryListener ouvinte = new NsdManager.DiscoveryListener() {
            @Override
            public void onStartDiscoveryFailed(String tipo, int erro) {
            }

            @Override
            public void onStopDiscoveryFailed(String tipo, int erro) {
            }

            @Override
            public void onDiscoveryStarted(String tipo) {
            }

            @Override
            public void onDiscoveryStopped(String tipo) {
            }

            @Override
            public void onServiceFound(NsdServiceInfo info) {
                vistos.add(info);
            }

            @Override
            public void onServiceLost(NsdServiceInfo info) {
            }
        };
        try {
            nsd.discoverServices(TIPO, NsdManager.PROTOCOL_DNS_SD, ouvinte);
            Thread.sleep(tempoMs);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (RuntimeException e) {
            return Collections.emptyList();
        } finally {
            try {
                nsd.stopServiceDiscovery(ouvinte);
            } catch (RuntimeException ignorada) {
                // já parado
            }
        }
        Map<String, Achado> porId = new LinkedHashMap<>();
        List<NsdServiceInfo> copia;
        synchronized (vistos) {
            copia = new ArrayList<>(vistos);
        }
        for (NsdServiceInfo info : copia) {
            Achado a = resolver(nsd, info);
            if (a != null && !porId.containsKey(a.id)) {
                porId.put(a.id, a);
            }
        }
        return new ArrayList<>(porId.values());
    }

    /** Endereço, porta e identidade de um serviço achado (até 3 s). */
    private static Achado resolver(NsdManager nsd, NsdServiceInfo info) {
        CountDownLatch pronto = new CountDownLatch(1);
        Achado[] resultado = new Achado[1];
        NsdManager.ServiceInfoCallback cb = new NsdManager.ServiceInfoCallback() {
            @Override
            public void onServiceInfoCallbackRegistrationFailed(int erro) {
                pronto.countDown();
            }

            @Override
            public void onServiceUpdated(NsdServiceInfo r) {
                String host = null;
                for (InetAddress end : r.getHostAddresses()) {
                    if (end instanceof Inet4Address) {
                        host = end.getHostAddress();
                        break;
                    }
                }
                Map<String, byte[]> atributos = r.getAttributes();
                String id = texto(atributos, "id");
                if (host != null && r.getPort() > 0 && !id.isEmpty()) {
                    String nome = texto(atributos, "nome");
                    resultado[0] = new Achado(id, nome.isEmpty() ? r.getServiceName() : nome,
                            host, r.getPort());
                    pronto.countDown();
                }
            }

            @Override
            public void onServiceLost() {
            }

            @Override
            public void onServiceInfoCallbackUnregistered() {
            }
        };
        try {
            nsd.registerServiceInfoCallback(info, Executors.newSingleThreadExecutor(), cb);
            pronto.await(3, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (RuntimeException e) {
            return null;
        } finally {
            try {
                nsd.unregisterServiceInfoCallback(cb);
            } catch (RuntimeException ignorada) {
                // já removido
            }
        }
        return resultado[0];
    }

    private static String texto(Map<String, byte[]> atributos, String chave) {
        byte[] v = atributos == null ? null : atributos.get(chave);
        return v == null ? "" : new String(v, StandardCharsets.UTF_8);
    }
}
