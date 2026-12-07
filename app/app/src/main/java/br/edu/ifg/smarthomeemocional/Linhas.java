package br.edu.ifg.smarthomeemocional;

import android.content.res.ColorStateList;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.TextView;

/** Ajudantes para montar as linhas e caixas das telas da etapa 10. */
final class Linhas {

    /** Tom do selo: OK (verde), ESPERA (âmbar) ou RUIM (vermelho). */
    enum Tom { OK, ESPERA, RUIM }

    private Linhas() {
    }

    /** Linha com ícone, título, detalhe e selo (item_status.xml), já adicionada em `pai`. */
    static View status(ViewGroup pai, int icone, String titulo, String sub, String selo, Tom tom) {
        View v = LayoutInflater.from(pai.getContext()).inflate(R.layout.item_status, pai, false);
        ((ImageView) v.findViewById(R.id.iconeStatus)).setImageResource(icone);
        ((TextView) v.findViewById(R.id.tituloStatus)).setText(titulo);
        TextView s = v.findViewById(R.id.subStatus);
        s.setText(sub == null ? "" : sub);
        s.setVisibility(sub == null || sub.isEmpty() ? View.GONE : View.VISIBLE);
        TextView t = v.findViewById(R.id.seloStatus);
        if (selo == null) {
            t.setVisibility(View.GONE);
        } else {
            t.setText(selo);
            int fundo = tom == Tom.OK ? R.color.primaria_suave
                    : tom == Tom.ESPERA ? R.color.leve_fundo : R.color.elevado_fundo;
            int texto = tom == Tom.OK ? R.color.primaria_texto
                    : tom == Tom.ESPERA ? R.color.leve_texto : R.color.elevado_texto;
            t.setBackgroundTintList(ColorStateList.valueOf(pai.getContext().getColor(fundo)));
            t.setTextColor(pai.getContext().getColor(texto));
        }
        if (pai.getChildCount() > 0) {
            View sep = new View(pai.getContext());
            sep.setBackgroundColor(pai.getContext().getColor(R.color.borda));
            ViewGroup.MarginLayoutParams lp = new ViewGroup.MarginLayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 1);
            lp.setMarginStart((int) (68 * pai.getResources().getDisplayMetrics().density));
            pai.addView(sep, lp);
        }
        pai.addView(v);
        return v;
    }

    /** Preenche uma caixa caixa_ok.xml; com `bom` = false fica âmbar, com ícone de aviso. */
    static void caixa(View caixa, String titulo, String texto, boolean bom) {
        ((TextView) caixa.findViewById(R.id.caixaOkTitulo)).setText(titulo);
        ((TextView) caixa.findViewById(R.id.caixaOkTexto)).setText(texto);
        caixa.setBackgroundResource(bom ? R.drawable.bg_ok : R.drawable.bg_aviso);
        ImageView icone = caixa.findViewById(R.id.iconeOk);
        icone.setImageResource(bom ? R.drawable.ic_check : R.drawable.ic_sem_rede);
        icone.setBackgroundTintList(ColorStateList.valueOf(caixa.getContext().getColor(
                bom ? R.color.primaria : R.color.leve_texto)));
        caixa.setVisibility(View.VISIBLE);
    }
}
