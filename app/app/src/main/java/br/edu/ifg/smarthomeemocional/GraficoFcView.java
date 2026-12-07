package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.util.AttributeSet;
import android.view.View;

import java.time.Instant;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;

/**
 * Gráfico da FC média por janela, desenhado à mão (sem biblioteca), nas cores do tema.
 * - linha tracejada: padrão pessoal (μ da linha de base);
 * - faixa clara: a partir de onde o estado pode subir para LEVE (μ + z_leve·max(σ, 3));
 * - pontos coloridos pelo estado; janelas descartadas (movimento) aparecem vazadas.
 */
public class GraficoFcView extends View {

    /** Um ponto do gráfico (uma janela avaliada). */
    public static class Ponto {
        final Instant instante;
        final double fc;
        final String estado;
        final boolean descartada;

        public Ponto(Instant instante, double fc, String estado, boolean descartada) {
            this.instante = instante;
            this.fc = fc;
            this.estado = estado;
            this.descartada = descartada;
        }
    }

    private final List<Ponto> pontos = new ArrayList<>();
    private Double padrao;
    private Double inicioAtencao;
    private final Paint linha = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint ponto = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint texto = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint grade = new Paint();
    private final Paint tracejado = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint faixa = new Paint();
    private final float d;

    public GraficoFcView(Context contexto, AttributeSet atributos) {
        super(contexto, atributos);
        d = getResources().getDisplayMetrics().density;
        linha.setStyle(Paint.Style.STROKE);
        linha.setStrokeWidth(2 * d);
        linha.setStrokeJoin(Paint.Join.ROUND);
        linha.setColor(contexto.getColor(R.color.primaria));
        texto.setColor(contexto.getColor(R.color.suave));
        texto.setTextSize(11 * d);
        grade.setColor(contexto.getColor(R.color.borda));
        grade.setStrokeWidth(d);
        tracejado.setStyle(Paint.Style.STROKE);
        tracejado.setStrokeWidth(1.5f * d);
        tracejado.setColor(contexto.getColor(R.color.suave));
        tracejado.setPathEffect(new DashPathEffect(new float[]{6 * d, 5 * d}, 0));
        faixa.setColor(contexto.getColor(R.color.faixa_atencao));
    }

    public void definir(List<Ponto> novos, Double padrao, Double inicioAtencao) {
        pontos.clear();
        pontos.addAll(novos);
        this.padrao = padrao;
        this.inicioAtencao = inicioAtencao;
        invalidate();
    }

    private int cor(String estado) {
        switch (estado) {
            case "LEVE":
                return getContext().getColor(R.color.leve);
            case "ELEVADO":
                return getContext().getColor(R.color.elevado);
            default:
                return getContext().getColor(R.color.primaria);
        }
    }

    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        float esq = 30 * d;
        float topo = 6 * d;
        float larg = getWidth() - esq - 6 * d;
        float alt = getHeight() - topo - 20 * d;
        if (pontos.isEmpty() || larg <= 0 || alt <= 0) {
            String msg = "Sem medições neste período";
            c.drawText(msg, (getWidth() - texto.measureText(msg)) / 2f, getHeight() / 2f, texto);
            return;
        }
        double min = Double.MAX_VALUE;
        double max = -Double.MAX_VALUE;
        for (Ponto p : pontos) {
            min = Math.min(min, p.fc);
            max = Math.max(max, p.fc);
        }
        if (padrao != null) {
            min = Math.min(min, padrao);
            max = Math.max(max, padrao);
        }
        min = Math.floor(min - 5);
        max = Math.ceil(max + 5);
        long t0 = pontos.get(0).instante.toEpochMilli();
        long t1 = pontos.get(pontos.size() - 1).instante.toEpochMilli();
        long intervalo = Math.max(1, t1 - t0);

        // faixa de atenção (do limite até o topo)
        if (inicioAtencao != null && inicioAtencao < max) {
            float y = y(Math.max(inicioAtencao, min), min, max, topo, alt);
            c.drawRect(esq, topo, esq + larg, y, faixa);
        }
        // grade e rótulos
        for (int i = 0; i <= 2; i++) {
            double v = min + (max - min) * i / 2.0;
            float y = y(v, min, max, topo, alt);
            c.drawLine(esq, y, esq + larg, y, grade);
            c.drawText(String.valueOf(Math.round(v)), 0, y + 4 * d, texto);
        }
        // padrão pessoal
        if (padrao != null) {
            float y = y(padrao, min, max, topo, alt);
            Path p = new Path();
            p.moveTo(esq, y);
            p.lineTo(esq + larg, y);
            c.drawPath(p, tracejado);
        }
        // linha da FC
        Path caminho = new Path();
        for (int i = 0; i < pontos.size(); i++) {
            Ponto p = pontos.get(i);
            float x = esq + larg * (p.instante.toEpochMilli() - t0) / (float) intervalo;
            float yy = y(p.fc, min, max, topo, alt);
            if (i == 0) {
                caminho.moveTo(x, yy);
            } else {
                caminho.lineTo(x, yy);
            }
        }
        c.drawPath(caminho, linha);
        // pontos (só os que não são NORMAL, para não poluir; descartados vazados)
        for (Ponto p : pontos) {
            if ("NORMAL".equals(p.estado) && !p.descartada && pontos.size() > 12) {
                continue;
            }
            float x = esq + larg * (p.instante.toEpochMilli() - t0) / (float) intervalo;
            ponto.setColor(p.descartada ? getContext().getColor(R.color.suave) : cor(p.estado));
            ponto.setStyle(p.descartada ? Paint.Style.STROKE : Paint.Style.FILL);
            ponto.setStrokeWidth(1.5f * d);
            c.drawCircle(x, y(p.fc, min, max, topo, alt), 3.5f * d, ponto);
        }
        // horários das pontas
        DateTimeFormatter hhmm = DateTimeFormatter.ofPattern("HH:mm");
        ZoneId fuso = ZoneId.systemDefault();
        float yTexto = getHeight() - 4 * d;
        c.drawText(LocalTime.ofInstant(pontos.get(0).instante, fuso).format(hhmm), esq, yTexto, texto);
        String fim = LocalTime.ofInstant(pontos.get(pontos.size() - 1).instante, fuso).format(hhmm);
        c.drawText(fim, esq + larg - texto.measureText(fim), yTexto, texto);
    }

    private static float y(double v, double min, double max, float topo, float alt) {
        return (float) (topo + alt - (v - min) / (max - min) * alt);
    }
}
