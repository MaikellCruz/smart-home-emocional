"""Simulação das regras de inferência de estresse (Smart Home Emocional).
Dados sintéticos: 1 amostra de FC a cada 10 min, ruído gaussiano.
Reproduzível: python3 simulacao_regras.py  (semente fixa)."""
import random, statistics, json

# ---- parâmetros das regras (valores iniciais do TCC) ----
P = dict(z_leve=1.5, z_elev=3.0, z_sai_leve=1.0, z_sai_elev=2.5,
         seq_subida=2, seq_descida=3, max_passos=80, sigma_min=3.0, t_min_mudanca=20)
MU, SIGMA = 70.0, 4.0          # linha de base pessoal (hipótese: repouso 70 ± 4 bpm)
STEP = 10                      # intervalo entre amostras (min), como observado no relógio

def novo():
    return dict(estado='NORMAL', up=0, down=0, t_mudanca=-10**9)

def passo(s, t, fc, passos, p):
    """Processa uma amostra; devolve novo estado se houve mudança, senão None."""
    if passos > p['max_passos']:
        return None                                  # janela descartada: estado mantido
    z = (fc - MU) / max(SIGMA, p['sigma_min'])
    e = s['estado']; mudou = None
    if e == 'NORMAL':
        s['up'] = s['up'] + 1 if z >= p['z_leve'] else 0
        if s['up'] >= p['seq_subida'] and t - s['t_mudanca'] >= p['t_min_mudanca']:
            mudou = 'LEVE'
    elif e == 'LEVE':
        s['up'] = s['up'] + 1 if z >= p['z_elev'] else 0
        s['down'] = s['down'] + 1 if z < p['z_sai_leve'] else 0
        if s['up'] >= p['seq_subida'] and t - s['t_mudanca'] >= p['t_min_mudanca']:
            mudou = 'ELEVADO'
        elif s['down'] >= p['seq_descida'] and t - s['t_mudanca'] >= p['t_min_mudanca']:
            mudou = 'NORMAL'
    else:
        s['down'] = s['down'] + 1 if z < p['z_sai_elev'] else 0
        if s['down'] >= p['seq_descida'] and t - s['t_mudanca'] >= p['t_min_mudanca']:
            mudou = 'LEVE'
    if mudou:
        s.update(estado=mudou, up=0, down=0, t_mudanca=t)
    return mudou

def atraso_pipeline(rng):
    """Sincronização do app do relógio com o Health Connect (0-10 min) + ciclo do app (0-15 min)."""
    return rng.uniform(0, 10) + rng.uniform(0, 15)

def pct(v, q):
    v = sorted(v); 
    return v[min(len(v)-1, int(q*len(v)))] if v else float('nan')

def repouso(n, p, rng, horas=8):
    """Falsos alarmes (entradas em LEVE) em 'horas' de repouso."""
    total = 0; com = 0
    for _ in range(n):
        s = novo(); k = 0
        for i in range(horas*60//STEP):
            if passo(s, i*STEP, rng.gauss(MU, SIGMA), 0, p) == 'LEVE': k += 1
        total += k; com += (k > 0)
    return com/n, total/n

def estresse(n, p, rng, delta, dur=60, horizonte=240):
    """Estresse sustentado (+delta bpm por 'dur' min a partir do instante 0)."""
    lat_leve, lat_elev, lat_volta = [], [], []; det = 0; det_e = 0
    for _ in range(n):
        s = novo(); fase = rng.uniform(0, STEP); t = fase
        # aquece 2 h de repouso antes do início (instante 0 = início do estresse)
        t0 = -120 + fase; tt = t0
        got_l = got_e = got_v = False
        while tt <= horizonte:
            hr = rng.gauss(MU + (delta if 0 <= tt < dur else 0), SIGMA)
            m = passo(s, tt, hr, 0, p)
            if tt >= 0:
                if m == 'LEVE' and not got_l:
                    got_l = True; lat_leve.append(tt + atraso_pipeline(rng))
                if m == 'ELEVADO' and not got_e:
                    got_e = True; lat_elev.append(tt + atraso_pipeline(rng))
                if m == 'NORMAL' and got_l and tt >= dur and not got_v:
                    got_v = True; lat_volta.append(tt - dur + atraso_pipeline(rng))
            tt += STEP
        det += got_l; det_e += got_e
    return dict(det_leve=det/n, det_elev=det_e/n, leve=lat_leve, elev=lat_elev, volta=lat_volta)

def movimento(n, p, rng):
    """Esforço físico: FC +25 bpm com 120 passos por janela (deve ser descartado).
    (Antes: 60 passos com limite de 20; o limite passou a 80 depois do teste T01.)"""
    k = 0
    for _ in range(n):
        s = novo()
        for i in range(48):
            if passo(s, i*STEP, rng.gauss(MU+25, SIGMA), 120, p): k += 1
    return k

if __name__ == '__main__':
    rng = random.Random(2026); N = 20000; R = {'limiares': {}}
    # cenário-base (limiar de entrada em estresse leve = 1,5), reutilizado em todas as tabelas
    fa_ger, fa_med = repouso(N, P, rng)
    e10 = estresse(N, P, rng, 10)
    e16 = estresse(N, P, rng, 16)
    R['limiares'][1.5] = dict(falso_alarme_prob=fa_ger, falsos_por_8h=fa_med, det_leve=e10['det_leve'],
                              lat_leve_med=statistics.median(e10['leve']), lat_leve_p90=pct(e10['leve'], .9))
    for zl in (2.0, 2.5):
        p = dict(P, z_leve=zl)
        fg, fm = repouso(N, p, rng)
        e = estresse(N, p, rng, 10)
        R['limiares'][zl] = dict(falso_alarme_prob=fg, falsos_por_8h=fm, det_leve=e['det_leve'],
                                 lat_leve_med=statistics.median(e['leve']), lat_leve_p90=pct(e['leve'], .9))
    R['estresse10'] = dict(det=e10['det_leve'], med=statistics.median(e10['leve']), p90=pct(e10['leve'], .9),
                           volta_med=statistics.median(e10['volta']), volta_p90=pct(e10['volta'], .9))
    R['estresse16'] = dict(det_leve=e16['det_leve'], det_elev=e16['det_elev'],
                           leve_med=statistics.median(e16['leve']), elev_med=statistics.median(e16['elev']),
                           elev_p90=pct(e16['elev'], .9))
    R['movimento_transicoes'] = movimento(2000, P, rng)
    print(json.dumps(R, indent=1))
    json.dump({str(k): v for k, v in R.items()}, open('resultados_simulacao.json', 'w'), indent=1)
