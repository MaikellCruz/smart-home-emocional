"""Gera as métricas dos testes do TCC a partir do banco (seção 12.1 da especificação).

Uso (na pasta "servidor"; ou dois cliques em windows\\Gerar metricas.bat):
    python -m scripts.metricas                       # últimos 7 dias
    python -m scripts.metricas --inicio 2026-12-01 --fim 2026-12-08
    python -m scripts.metricas --sessoes metricas\\sessoes_t03.csv   # inclui o T03
    python -m scripts.metricas --t08                 # roda também os testes de privacidade

Gera a pasta metricas\\AAAA-MM-DD_HHMM\\ com:
    relatorio.md        tabelas prontas para o TCC (mediana, P90, taxas)
    t01_amostras.csv    cada amostra: momento, chegada, atraso
    t03_janelas.csv     cada janela das sessões do T03 (se houver --sessoes)
    t04_acoes.csv       cada ação nos aparelhos: sucesso e tempo
    t05_episodios.csv   cada ação com os tempos de cada trecho

Só lê o banco: não muda nada. Datas e horas no horário deste computador.
Não usa dados de identificação: o relatório traz só números agregados.
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.metricas.calculos import (
    Matriz,
    cobertura,
    fmt_min,
    fmt_pct,
    fmt_seg,
    matriz,
    previsto_estressado,
    resumir,
    trechos,
)
from app.persistencia import repositorio
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import (
    AcaoExecutada,
    Amostra,
    Autorrelato,
    Avaliacao,
    Dispositivo,
    Episodio,
    Preferencias,
    RegrasConfigModelo,
    Snapshot,
    Usuario,
)

PASTA = Path(__file__).resolve().parent.parent / "metricas"
NOMES = {"LUZ": "Luminária", "AR": "Ar-condicionado", "VOZ": "Alexa (voz)", "ROTINA": "Rotina da Alexa"}


def local(t: datetime) -> str:
    return t.astimezone().strftime("%d/%m/%Y %H:%M:%S")


def ler_data(texto: str) -> datetime:
    """'2026-12-08' ou '2026-12-08 14:30' no horário local deste computador."""
    return datetime.fromisoformat(texto.strip()).astimezone()


@dataclass
class Sessao:
    inicio: datetime
    fim: datetime
    cenario: str
    estressado: bool


def ler_sessoes(caminho: Path) -> list[Sessao]:
    """CSV com cabeçalho: inicio;fim;cenario;autorrelato  (autorrelato: ESTRESSADO ou BEM)."""
    sessoes = []
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        amostra = f.read(2048)
        f.seek(0)
        sep = ";" if amostra.count(";") >= amostra.count(",") else ","
        for linha in csv.DictReader(f, delimiter=sep):
            if not (linha.get("inicio") or "").strip():
                continue
            rel = (linha.get("autorrelato") or "").strip().upper()
            if rel not in ("ESTRESSADO", "BEM"):
                raise SystemExit(f"Autorrelato inválido na sessão {linha}: use ESTRESSADO ou BEM.")
            sessoes.append(Sessao(ler_data(linha["inicio"]), ler_data(linha["fim"]),
                                  (linha.get("cenario") or "").strip().upper(), rel == "ESTRESSADO"))
    return sessoes


def tabela(cabecalho: list[str], linhas: list[list[str]]) -> str:
    out = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    out += ["| " + " | ".join(str(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def linha_resumo(nome: str, valores: list[float], em_minutos: bool) -> list[str]:
    r = resumir(valores)
    f = fmt_min if em_minutos else fmt_seg
    return [nome, str(r.n), f(r.mediana), f(r.p90), f(r.minimo), f(r.maximo)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Métricas dos testes do TCC")
    ap.add_argument("--inicio", help="AAAA-MM-DD [HH:MM] (padrão: 7 dias atrás)")
    ap.add_argument("--fim", help="AAAA-MM-DD [HH:MM] (padrão: agora)")
    ap.add_argument("--sessoes", help="CSV das sessões do T03")
    ap.add_argument("--t08", action="store_true", help="roda os testes automáticos de privacidade")
    args = ap.parse_args()

    fim = ler_data(args.fim) if args.fim else datetime.now().astimezone()
    inicio = ler_data(args.inicio) if args.inicio else fim - timedelta(days=7)
    saida = PASTA / datetime.now().strftime("%Y-%m-%d_%H%M")
    saida.mkdir(parents=True, exist_ok=True)
    rel: list[str] = [
        "# Métricas dos testes — Smart Home Emocional",
        f"Período: {local(inicio)} a {local(fim)} (horário deste computador). "
        f"Gerado em {local(datetime.now().astimezone())}.",
        "Mediana e P90 (percentil 90). Tempos em minutos (min) ou segundos (s), como indicado.",
    ]

    with SessaoLocal() as s:
        usuario = s.scalars(select(Usuario).order_by(Usuario.id)).first()
        if usuario is None:
            print("Banco sem usuário: nada para medir.")
            return 1
        uid = usuario.id
        regras = s.get(RegrasConfigModelo, uid)
        janela_min = regras.janela_min if regras else 10

        # ---------- T01: coleta ----------
        amostras = list(s.scalars(select(Amostra).where(
            Amostra.usuario_id == uid, Amostra.momento >= inicio, Amostra.momento < fim)
            .order_by(Amostra.momento)))
        atrasos = [(a.recebido_em - a.momento).total_seconds() for a in amostras]
        cob = cobertura([a.momento for a in amostras], janela_min)
        with open(saida / "t01_amostras.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["momento", "recebido_em", "atraso_min", "fc_bpm", "passos"])
            for a, d in zip(amostras, atrasos):
                w.writerow([local(a.momento), local(a.recebido_em), fmt_min(d), a.fc_bpm, a.passos])
        rel += ["", "## T01 — Viabilidade da coleta",
                f"Janelas de {janela_min} min entre a primeira e a última amostra do período.", "",
                tabela(["Métrica", "Valor"], [
                    ["Amostras recebidas", str(len(amostras))],
                    ["Janelas esperadas", str(cob.janelas_esperadas)],
                    ["Janelas com amostra", str(cob.janelas_com_amostra)],
                    ["Amostras recebidas / esperadas (por janela)", fmt_pct(cob.taxa)],
                    ["Lacunas de 30 min ou mais", str(len(cob.lacunas))],
                    ["Última medição no período",
                     local(amostras[-1].momento) if amostras else "—"],
                    ["Chegou ao servidor em", local(amostras[-1].recebido_em) if amostras else "—"],
                ]), "",
                "Atraso de sincronização (medição no relógio → chegada ao servidor):", "",
                tabela(["Trecho", "n", "Mediana (min)", "P90 (min)", "Mín.", "Máx."],
                       [linha_resumo("Relógio → servidor", atrasos, True)]), "",
                "Lacunas (relógio fora do pulso, sem sincronizar, servidor desligado…):"]
        rel += [f"- {local(a)} → {local(b)} ({fmt_min((b - a).total_seconds())} min)"
                for a, b in cob.lacunas[:30]] or ["- nenhuma"]
        if len(cob.lacunas) > 30:
            rel.append(f"- … e mais {len(cob.lacunas) - 30}")
        rel += ["", "Presença de HRV: o servidor não recebe HRV. Conferir no app Health Connect "
                    "(Dados e acesso) se o Haylou Fun grava variabilidade da frequência cardíaca."]

        # ---------- T03: cenários controlados ----------
        if args.sessoes:
            sessoes = ler_sessoes(Path(args.sessoes))
            avals = list(s.scalars(select(Avaliacao).where(
                Avaliacao.usuario_id == uid,
                Avaliacao.janela_inicio >= min(x.inicio for x in sessoes) - timedelta(minutes=janela_min),
                Avaliacao.janela_inicio < max(x.fim for x in sessoes)).order_by(Avaliacao.janela_inicio)))
            pares_janela, pares_sessao = [], []
            por_cenario: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # válidas, descartadas, positivas
            with open(saida / "t03_janelas.csv", "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["sessao", "cenario", "autorrelato", "janela_inicio", "fc_media", "passos",
                            "z", "estado", "descartada", "motivo"])
                for i, se in enumerate(sessoes, 1):
                    dentro = [a for a in avals if a.janela_inicio >= se.inicio and a.janela_fim <= se.fim]
                    validas = [a for a in dentro if not a.descartada]
                    for a in dentro:
                        w.writerow([i, se.cenario, "ESTRESSADO" if se.estressado else "BEM",
                                    local(a.janela_inicio), f"{a.fc_media:.1f}", a.passos,
                                    "" if a.z is None else f"{a.z:.2f}", a.estado, a.descartada,
                                    a.motivo_descarte or ""])
                    c = por_cenario[se.cenario]
                    c[0] += len(validas)
                    c[1] += len(dentro) - len(validas)
                    c[2] += sum(1 for a in validas if previsto_estressado(a.estado))
                    pares_janela += [(se.estressado, previsto_estressado(a.estado)) for a in validas]
                    pares_sessao.append((se.estressado, any(previsto_estressado(a.estado) for a in validas)))

            def linhas_matriz(m: Matriz) -> list[list[str]]:
                return [["Verdadeiros positivos (estressado e detectado)", str(m.vp)],
                        ["Falsos negativos (estressado e não detectado)", str(m.fn)],
                        ["Verdadeiros negativos (bem e não detectado)", str(m.vn)],
                        ["Falsos positivos (bem e detectado)", str(m.fp)],
                        ["Sensibilidade", fmt_pct(m.sensibilidade)],
                        ["Especificidade", fmt_pct(m.especificidade)],
                        ["Acurácia", fmt_pct(m.acuracia)]]

            mj, ms = matriz(pares_janela), matriz(pares_sessao)
            rel += ["", "## T03 — Cenários controlados com autorrelato",
                    f"{len(sessoes)} sessões. Referência: o autorrelato anotado na planilha de sessões. "
                    "Detectado = estado LEVE ou ELEVADO. Janelas descartadas (movimento) ficam fora "
                    "da matriz e são contadas à parte.", "",
                    "Por janela de 10 min:", "", tabela(["Métrica", "Valor"], linhas_matriz(mj)), "",
                    "Por sessão (detectada se ao menos uma janela válida ficou em LEVE/ELEVADO):", "",
                    tabela(["Métrica", "Valor"], linhas_matriz(ms)), "",
                    "Por cenário:", "",
                    tabela(["Cenário", "Janelas válidas", "Descartadas", "Em LEVE/ELEVADO"],
                           [[k or "—", str(v[0]), str(v[1]), str(v[2])] for k, v in sorted(por_cenario.items())])]
        else:
            rel += ["", "## T03 — Cenários controlados",
                    "Não incluído: rode com --sessoes metricas\\sessoes_t03.csv (modelo na pasta metricas)."]

        # ---------- T04 / T05 / T06 / T07: ações nos aparelhos ----------
        linhas = s.execute(
            select(AcaoExecutada, Dispositivo, Episodio)
            .join(Dispositivo, AcaoExecutada.dispositivo_id == Dispositivo.id)
            .join(Episodio, AcaoExecutada.episodio_id == Episodio.id)
            .where(Episodio.usuario_id == uid, AcaoExecutada.solicitada_em >= inicio,
                   AcaoExecutada.solicitada_em < fim)
            .order_by(AcaoExecutada.solicitada_em)).all()

        # T04: taxa de sucesso e tempo por aparelho
        grupos: dict[tuple[str, bool], list[AcaoExecutada]] = defaultdict(list)
        with open(saida / "t04_acoes.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["solicitada_em", "aparelho", "tipo_acao", "restauracao", "sucesso", "tempo_s", "erro"])
            for ac, disp, _ in linhas:
                grupos[(disp.tipo, ac.restauracao)].append(ac)
                w.writerow([local(ac.solicitada_em), disp.tipo, ac.tipo, ac.restauracao, ac.sucesso,
                            fmt_seg((ac.concluida_em - ac.solicitada_em).total_seconds()), ac.erro or ""])
        t04 = []
        for (tipo, restauracao), acs in sorted(grupos.items()):
            ok = [a for a in acs if a.sucesso]
            tempos = [(a.concluida_em - a.solicitada_em).total_seconds() for a in ok]
            r = resumir(tempos)
            t04.append([NOMES.get(tipo, tipo), "restauração" if restauracao else "ação", str(len(acs)),
                        fmt_pct(len(ok) / len(acs)), fmt_seg(r.mediana), fmt_seg(r.p90)])
        rel += ["", "## T04 — Atuação nos aparelhos",
                "Ações reais registradas no período (episódios, autorrelatos e demonstração). "
                "Tempo = do pedido ao Home Assistant até a confirmação, só das ações com sucesso.", "",
                tabela(["Aparelho", "Tipo", "n", "Sucesso", "Mediana (s)", "P90 (s)"], t04)
                if t04 else "Nenhuma ação no período."]

        # T05: latência fim a fim (só ações disparadas por uma janela avaliada)
        tr_lista, sem_janela = [], 0
        with open(saida / "t05_episodios.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["episodio", "aparelho", "medicao", "chegada", "avaliacao", "pedido", "concluida",
                        "medicao_servidor_min", "servidor_decisao_s", "decisao_comando_s",
                        "execucao_s", "total_min"])
            for ac, disp, ep in linhas:
                if ac.restauracao or not ac.sucesso:
                    continue
                if ac.avaliacao_id is None:
                    sem_janela += 1  # autorrelato ou demonstração: não começa num batimento medido
                    continue
                av = s.get(Avaliacao, ac.avaliacao_id)
                gatilho = s.scalars(select(Amostra).where(
                    Amostra.usuario_id == uid, Amostra.momento >= av.janela_inicio,
                    Amostra.momento < av.janela_fim,
                    Amostra.recebido_em <= av.avaliado_em + timedelta(seconds=1))
                    .order_by(Amostra.momento.desc())).first()
                if gatilho is None:
                    sem_janela += 1
                    continue
                t = trechos(gatilho.momento, gatilho.recebido_em, av.avaliado_em,
                            ac.solicitada_em, ac.concluida_em)
                tr_lista.append(t)
                w.writerow([ep.id, disp.tipo, local(gatilho.momento), local(gatilho.recebido_em),
                            local(av.avaliado_em), local(ac.solicitada_em), local(ac.concluida_em),
                            fmt_min(t.medicao_ate_servidor), fmt_seg(t.servidor_ate_decisao),
                            fmt_seg(t.decisao_ate_comando), fmt_seg(t.execucao), fmt_min(t.total)])
        # mudanças de estado vindas do relógio que chegaram tarde demais para a casa agir
        from app.config import obter_config

        limite = obter_config().atraso_max_acao_min
        subidas = list(s.scalars(select(Avaliacao).where(
            Avaliacao.usuario_id == uid, Avaliacao.mudou.is_(True),
            Avaliacao.estado.in_(["LEVE", "ELEVADO"]),
            Avaliacao.janela_inicio >= inicio, Avaliacao.janela_inicio < fim)))
        atrasos_sub = [(a.avaliado_em - a.janela_fim).total_seconds() for a in subidas]
        tardias = sum(1 for d in atrasos_sub if limite > 0 and d > limite * 60)
        linhas_base = list(s.execute(select(Avaliacao.motivo_descarte, func.count()).where(
            Avaliacao.usuario_id == uid, Avaliacao.janela_inicio >= inicio, Avaliacao.janela_inicio < fim)
            .group_by(Avaliacao.motivo_descarte)))
        rel += ["", "## Janelas avaliadas no período", "",
                tabela(["Situação", "Janelas"],
                       [[m or "válida", str(n)] for m, n in sorted(linhas_base, key=lambda x: x[0] or "")])
                if linhas_base else "Nenhuma janela avaliada no período."]
        rel += ["", "## T05 — Latência fim a fim",
                "Do batimento que completou a janela decisiva até o aparelho confirmar a ação. "
                f"Ações sem janela de origem (autorrelato, demonstração) ficam fora: {sem_janela}.", "",
                tabela(["Trecho", "n", "Mediana", "P90", "Mín.", "Máx."], [
                    linha_resumo("Relógio → servidor (min)", [t.medicao_ate_servidor for t in tr_lista], True),
                    linha_resumo("Chegada → decisão (s)", [t.servidor_ate_decisao for t in tr_lista], False),
                    linha_resumo("Decisão → comando (s)", [t.decisao_ate_comando for t in tr_lista], False),
                    linha_resumo("Execução no aparelho (s)", [t.execucao for t in tr_lista], False),
                    linha_resumo("Total (min)", [t.total for t in tr_lista], True),
                ]) if tr_lista else "Nenhuma ação disparada por janela no período.",
                "",
                f"Subidas de estado detectadas pelas regras no período: {len(subidas)}. "
                f"Chegaram ao servidor mais de {limite} min depois do fim da janela (só registradas, "
                f"sem acionar a casa, por ATRASO_MAX_ACAO_MIN): {tardias}.",
                "", tabela(["Trecho", "n", "Mediana", "P90", "Mín.", "Máx."],
                           [linha_resumo("Fim da janela → avaliação, nas subidas (min)", atrasos_sub, True)])
                if subidas else ""]
        if subidas:
            prefs = s.get(Preferencias, uid)
            diag = []
            for a in subidas:
                motivos = []
                ep = s.scalars(select(Episodio).where(
                    Episodio.usuario_id == uid,
                    Episodio.inicio >= a.avaliado_em - timedelta(minutes=2),
                    Episodio.inicio <= a.avaliado_em + timedelta(minutes=2))).first()
                rel_ult = s.scalars(select(Autorrelato).where(
                    Autorrelato.usuario_id == uid, Autorrelato.momento <= a.avaliado_em)
                    .order_by(Autorrelato.momento.desc())).first()
                if rel_ult is not None and rel_ult.tipo == "BEM" and \
                        a.avaliado_em < rel_ult.momento + timedelta(minutes=30):
                    motivos.append(f"pausa do Estou bem ({local(rel_ult.momento)})")
                atraso = (a.avaliado_em - a.janela_fim).total_seconds()
                if limite > 0 and atraso > limite * 60:
                    motivos.append(f"chegou atrasada ({fmt_min(atraso)} min)")
                if prefs is not None and prefs.pausado:
                    motivos.append("automações pausadas (hoje)")
                if prefs is not None and a.estado == "LEVE" and not prefs.luz_ativa:
                    motivos.append("luz desligada nos ajustes (hoje)")
                if repositorio.esta_em_silencio(s, uid, a.avaliado_em):
                    motivos.append("horário de silêncio (luz e voz não agem)")
                ativos = repositorio.dispositivos_ativos(s, uid)
                if a.estado == "LEVE" and "LUZ" not in ativos:
                    motivos.append("nenhuma luz escolhida como aparelho ativo")
                if a.estado == "ELEVADO" and "AR" not in ativos and "VOZ" not in ativos:
                    motivos.append("nem ar nem voz ativos")
                diag.append([local(a.janela_inicio), a.estado, f"{a.fc_media:.0f}",
                             "" if a.z is None else f"{a.z:.2f}".replace(".", ","),
                             f"sim (n.º {ep.id})" if ep else "não",
                             "; ".join(motivos) or ("—" if ep else "não identificado (ver log do servidor)")])
            rel += ["", "Cada subida e o que aconteceu:", "",
                    tabela(["Janela", "Para", "FC", "z", "Episódio aberto", "Por que não agiu"], diag)]

        # T06: restauração
        eps = list(s.scalars(select(Episodio).where(
            Episodio.usuario_id == uid, Episodio.inicio >= inicio, Episodio.inicio < fim,
            Episodio.fim.is_not(None))))
        snaps = list(s.scalars(select(Snapshot).where(Snapshot.episodio_id.in_([e.id for e in eps])))) if eps else []
        rel += ["", "## T06 — Restauração do ambiente", "",
                tabela(["Métrica", "Valor"], [
                    ["Episódios encerrados", str(len(eps))],
                    ["Episódios restaurados", str(sum(1 for e in eps if e.restaurado))],
                    ["Aparelhos guardados (snapshot)", str(len(snaps))],
                    ["Aparelhos devolvidos ao estado anterior", str(sum(1 for x in snaps if x.restaurado_em))],
                ]),
                "A diferença entre guardados e devolvidos inclui os aparelhos alterados à mão durante "
                "o episódio, que de propósito não são restaurados (conferir no t04_acoes.csv)."]

        # T07: tolerância a falhas
        por_ep: dict[int, list[tuple[AcaoExecutada, Dispositivo]]] = defaultdict(list)
        for ac, disp, ep in linhas:
            por_ep[ep.id].append((ac, disp))
        parciais = []
        for ep_id, acs in por_ep.items():
            falhas = [(a, d) for a, d in acs if not a.sucesso]
            if falhas:
                oks = [d.tipo for a, d in acs if a.sucesso]
                parciais.append([str(ep_id), local(acs[0][0].solicitada_em),
                                 ", ".join(sorted({d.tipo for _, d in falhas})),
                                 ", ".join(sorted(set(oks))) or "nenhum",
                                 "; ".join(sorted({(a.erro or "sem mensagem")[:80] for a, _ in falhas}))])
        rel += ["", "## T07 — Tolerância a falhas",
                "Episódios com ao menos um aparelho que falhou: os demais executaram? O erro ficou registrado?", "",
                tabela(["Episódio", "Quando", "Falhou", "Executaram mesmo assim", "Erro registrado"], parciais)
                if parciais else "Nenhuma falha registrada no período.",
                "", "Conferir à mão e anotar: aviso ao usuário (notificação/app), queda da internet e da "
                    "API de clima (o ar fica sem agir, com o motivo, e os outros aparelhos seguem)."]

    # ---------- T08: privacidade ----------
    if args.t08:
        testes = ["tests/test_api_etapa1.py::test_sem_consentimento_403",
                  "tests/test_api_etapa1.py::test_registrar_e_revogar_consentimento",
                  "tests/test_api_etapa2.py::test_calibracao_exige_consentimento",
                  "tests/test_api_etapa4.py::test_excluir_dados",
                  "tests/test_api_etapa4.py::test_retencao_apaga_amostras_antigas"]
        r = subprocess.run([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider", *testes],
                           capture_output=True, cwd=Path(__file__).resolve().parent.parent)
        texto = (r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace")
        (saida / "t08_pytest.txt").write_text(texto, encoding="utf-8")
        # a última linha pode ser o rodapé dos avisos: pega a linha com o placar
        placar = [l for l in texto.splitlines()
                  if any(p in l for p in (" passed", " failed", " error", "no tests ran"))]
        if not placar:  # só a linha de progresso ("..... [100%]"): conta os pontos
            prog = next((l for l in texto.splitlines() if l.rstrip().endswith("[100%]")), "")
            marcas = prog.split("[")[0].strip()
            if marcas:
                placar = [f"{marcas.count('.')} passed, {marcas.count('F')} failed, "
                          f"{marcas.count('E')} error"]
        ultima = (placar[-1].strip("= ") if placar
                  else f"não rodou (código {r.returncode}); a saída está em t08_pytest.txt")
        rel += ["", "## T08 — Privacidade (testes automáticos, banco de testes)", "",
                tabela(["Teste", "O que confere"], [
                    ["test_sem_consentimento_403", "envio sem consentimento → 403"],
                    ["test_registrar_e_revogar_consentimento", "revogar volta a bloquear"],
                    ["test_calibracao_exige_consentimento", "calibrar sem consentimento → 403"],
                    ["test_excluir_dados", "exclusão apaga os dados de saúde e derivados"],
                    ["test_retencao_apaga_amostras_antigas", "amostras antigas apagadas pela retenção"]]),
                "", f"Resultado: `{ultima}`"]
    else:
        rel += ["", "## T08 — Privacidade", "Não incluído: rode com --t08."]

    (saida / "relatorio.md").write_text("\n".join(rel) + "\n", encoding="utf-8")
    print(f"Pronto: {saida / 'relatorio.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
