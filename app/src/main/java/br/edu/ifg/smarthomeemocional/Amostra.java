package br.edu.ifg.smarthomeemocional;

import java.time.Instant;

/** Uma medição de frequência cardíaca com os passos da janela de 10 minutos que a contém. */
public class Amostra {
    public final Instant momento;
    public final int fcBpm;
    public final int passos;

    public Amostra(Instant momento, int fcBpm, int passos) {
        this.momento = momento;
        this.fcBpm = fcBpm;
        this.passos = passos;
    }
}
