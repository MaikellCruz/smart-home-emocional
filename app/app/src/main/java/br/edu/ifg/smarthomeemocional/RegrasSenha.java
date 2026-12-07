package br.edu.ifg.smarthomeemocional;

import android.content.Context;
import android.content.res.ColorStateList;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.EditText;
import android.widget.TextView;

/**
 * Mostra, enquanto a pessoa digita, se a senha segue as regras do servidor:
 * pelo menos 8 caracteres, letras e números, e as duas senhas iguais.
 * (O servidor confere de novo: o app só ajuda a acertar de primeira.)
 */
public final class RegrasSenha implements TextWatcher {

    private final Context contexto;
    private final EditText senha;
    private final EditText repetir;
    private final TextView regraTamanho;
    private final TextView regraLetrasNumeros;
    private final TextView regraIguais;

    public RegrasSenha(Context contexto, EditText senha, EditText repetir, TextView tamanho,
                       TextView letrasNumeros, TextView iguais) {
        this.contexto = contexto;
        this.senha = senha;
        this.repetir = repetir;
        this.regraTamanho = tamanho;
        this.regraLetrasNumeros = letrasNumeros;
        this.regraIguais = iguais;
        senha.addTextChangedListener(this);
        repetir.addTextChangedListener(this);
        atualizar();
    }

    static boolean temTamanho(String s) {
        return s.length() >= 8;
    }

    static boolean temLetrasENumeros(String s) {
        return s.matches(".*[A-Za-zÀ-ÿ].*") && s.matches(".*\\d.*");
    }

    /** Tudo certo para enviar. */
    public boolean ok() {
        String a = senha.getText().toString();
        return temTamanho(a) && temLetrasENumeros(a) && a.equals(repetir.getText().toString());
    }

    public String senha() {
        return senha.getText().toString();
    }

    private void atualizar() {
        String a = senha.getText().toString();
        marcar(regraTamanho, temTamanho(a));
        marcar(regraLetrasNumeros, temLetrasENumeros(a));
        marcar(regraIguais, !a.isEmpty() && a.equals(repetir.getText().toString()));
    }

    private void marcar(TextView regra, boolean ok) {
        int cor = contexto.getColor(ok ? R.color.primaria_texto : R.color.suave);
        regra.setTextColor(cor);
        regra.setCompoundDrawableTintList(ColorStateList.valueOf(cor));
        regra.setCompoundDrawablesRelativeWithIntrinsicBounds(
                ok ? R.drawable.ic_check : R.drawable.ic_circulo, 0, 0, 0);
    }

    @Override
    public void beforeTextChanged(CharSequence s, int a, int b, int c) {
    }

    @Override
    public void onTextChanged(CharSequence s, int a, int b, int c) {
    }

    @Override
    public void afterTextChanged(Editable e) {
        atualizar();
    }
}
