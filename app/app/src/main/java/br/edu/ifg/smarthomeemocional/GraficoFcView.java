package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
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
 * Gráfico simples da FC média por janela ao longo do tempo, desenhado à mão (sem biblioteca).
 * Cada ponto tem a cor do estado: verde = normal, âmbar = leve, vermelho = elevado.
 * Janelas descartadas (movimento, sem calibração) aparecem como círculos vazados.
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
    private final Paint linha = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint ponto = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint texto = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint grade = new Paint();
    private final float densidade;

    public GraficoFcView(Context contexto, AttributeSet atributos) {
        super(contexto, atributos);
        densidade = getResources().getDisplayMetrics().density;
        linha.setStyle(Paint.Style.STROKE);
        linha.setStrokeWidth(2 * densidade);
        linha.setColor(Color.parseColor("#9E9E9E"));
        texto.setColor(Color.parseColor("#BDBDBD"));
        texto.setTextSize(11 * densidade);
        grade.setColor(Color.parseColor("#33888888"));
        grade.setStrokeWidth(densidade);
    }

    public void definirPontos(List<Ponto> novos) {
        pontos.clear();
        pontos.addAll(novos);
        invalidate();
    }

    private static int cor(String estado) {
        switch (estado) {
            case "LEVE":
                return Color.parseColor("#FFB300");
            case "ELEVADO":
                return Color.parseColor("#E53935");
            default:
                return Color.parseColor("#43A047");
        }
    }

    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        float margemEsq = 36 * densidade;
        float margemBaixo = 18 * densidade;
        float larg = getWidth() - margemEsq - 8 * densidade;
        float alt = getHeight() - margemBaixo - 8 * densidade;
        if (pontos.isEmpty() || larg <= 0 || alt <= 0) {
            c.drawText("Sem dados no período.", margemEsq, getHeight() / 2f, texto);
            return;
        }
        double min = Double.MAX_VALUE;
        double max = -Double.MAX_VALUE;
        for (Ponto p : pontos) {
            min = Math.min(min, p.fc);
            max = Math.max(max, p.fc);
        }
        min = Math.floor(min - 5);
        max = Math.ceil(max + 5);
        long t0 = pontos.get(0).instante.toEpochMilli();
        long t1 = pontos.get(pontos.size() - 1).instante.toEpochMilli();
        long faixa = Math.max(1, t1 - t0);

        // linhas de grade e rótulos de bpm
        for (int i = 0; i <= 2; i++) {
            double v = min + (max - min) * i / 2.0;
            float y = (float) (8 * densidade + alt - (v - min) / (max - min) * alt);
            c.drawLine(margemEsq, y, margemEsq + larg, y, grade);
            c.drawText(String.valueOf(Math.round(v)), 2 * densidade, y + 4 * densidade, texto);
        }

        Path caminho = new Path();
        for (int i = 0; i < pontos.size(); i++) {
            Ponto p = pontos.get(i);
            float x = margemEsq + larg * (p.instante.toEpochMilli() - t0) / (float) faixa;
            float y = (float) (8 * densidade + alt - (p.fc - min) / (max - min) * alt);
            if (i == 0) {
                caminho.moveTo(x, y);
            } else {
                caminho.lineTo(x, y);
            }
        }
        c.drawPath(caminho, linha);

        for (Ponto p : pontos) {
            float x = margemEsq + larg * (p.instante.toEpochMilli() - t0) / (float) faixa;
            float y = (float) (8 * densidade + alt - (p.fc - min) / (max - min) * alt);
            ponto.setColor(cor(p.estado));
            ponto.setStyle(p.descartada ? Paint.Style.STROKE : Paint.Style.FILL);
            ponto.setStrokeWidth(1.5f * densidade);
            c.drawCircle(x, y, 3.5f * densidade, ponto);
        }

        DateTimeFormatter hhmm = DateTimeFormatter.ofPattern("HH:mm");
        ZoneId fuso = ZoneId.systemDefault();
        float yTexto = getHeight() - 4 * densidade;
        c.drawText(LocalTime.ofInstant(pontos.get(0).instante, fuso).format(hhmm),
                margemEsq, yTexto, texto);
        String fim = LocalTime.ofInstant(pontos.get(pontos.size() - 1).instante, fuso).format(hhmm);
        c.drawText(fim, margemEsq + larg - texto.measureText(fim), yTexto, texto);
    }
}
