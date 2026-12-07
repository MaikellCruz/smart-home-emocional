package br.edu.ifg.smarthomeemocional;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.util.AttributeSet;
import android.view.View;

/**
 * Anel do cartão de estado. A trilha tem a cor suave do estado; o arco, a cor forte.
 * O comprimento do arco mostra a FC atual em relação ao padrão pessoal:
 * metade do anel = no padrão; cheio = 50% acima do padrão (limitado a 100%).
 * Sem padrão (não calibrado), o arco fica cheio, só como enfeite.
 */
public class AnelEstadoView extends View {

    private final Paint trilha = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint arco = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF area = new RectF();
    private float fracao = 0f;
    private float fracaoDesenhada = 0f;

    public AnelEstadoView(Context contexto, AttributeSet atributos) {
        super(contexto, atributos);
        float d = getResources().getDisplayMetrics().density;
        for (Paint p : new Paint[]{trilha, arco}) {
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(8 * d);
            p.setStrokeCap(Paint.Cap.ROUND);
        }
    }

    /** Define cores e fração (0 a 1) com uma animação curta. */
    public void definir(int corTrilha, int corArco, float novaFracao) {
        trilha.setColor(corTrilha);
        arco.setColor(corArco);
        fracao = Math.max(0.05f, Math.min(1f, novaFracao));
        ValueAnimator a = ValueAnimator.ofFloat(fracaoDesenhada, fracao);
        a.setDuration(700);
        a.addUpdateListener(v -> {
            fracaoDesenhada = (float) v.getAnimatedValue();
            invalidate();
        });
        a.start();
    }

    /** Fração do anel para a FC atual em relação ao padrão (ver comentário da classe). */
    public static float fracao(double fc, Double padrao) {
        if (padrao == null || padrao <= 0 || fc <= 0) {
            return 1f;
        }
        return (float) (0.5 + (fc - padrao) / padrao);
    }

    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        float m = trilha.getStrokeWidth() / 2f + 1;
        area.set(m, m, getWidth() - m, getHeight() - m);
        c.drawArc(area, 0, 360, false, trilha);
        c.drawArc(area, -90, 360 * fracaoDesenhada, false, arco);
    }
}
