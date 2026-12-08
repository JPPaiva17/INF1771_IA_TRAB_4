# chance de poco (e de teleporte) nas casas de fronteira, do jeito do wumpus probabilistico do AIMA.
#
# cada casa com brisa precisa ter pelo menos um poco entre as vizinhas que ainda podem ser poco.
# junto as casas de fronteira em grupos (duas casas ficam no mesmo grupo se dividem uma brisa),
# enumero todas as combinacoes de poco/nao poco de cada grupo que respeitam as brisas e peso cada
# combinacao pela chance a priori (densidade de pocos no mapa). a chance de uma casa e a soma dos
# pesos das combinacoes em que ela e poco dividida pela soma de todas.
# grupo grande demais (2^n explode) cai na conta simples 1/quantidade.

from itertools import product

from ai import config
from ai.geometry import neighbors4

MAX_GRUPO = 14


def probabilidades(kb, tipo="poco"):
    if tipo == "poco":
        sinais, provado, certo, prior = kb.brisas, "no_pit", "pit", config.DENSIDADE_POCO
    else:
        sinais, provado, certo, prior = kb.flashes, "no_tele", "tele", config.DENSIDADE_TELE

    def candidatas(b):
        return [v for v in neighbors4(*b)
                if not kb.cell(*v).wall and not getattr(kb.cell(*v), provado)]

    # restricoes: brisa -> conjunto de casas que podem ser o poco dela
    restricoes = []
    for b in sinais:
        cand = candidatas(b)
        if any(getattr(kb.cell(*v), certo) for v in cand):
            continue  # ja tem poco certo do lado, essa brisa nao diz mais nada
        if cand:
            restricoes.append(frozenset(cand))

    # casas desconhecidas na fronteira (sem as que ja sao certas)
    fronteira = set()
    for r in restricoes:
        fronteira |= r

    probs = {}
    for grupo, regras in _grupos(fronteira, restricoes):
        if len(grupo) > MAX_GRUPO:
            for v in grupo:
                probs[v] = max((1 / len(r) for r in regras if v in r), default=prior)
            continue
        probs.update(_enumerar(grupo, regras, prior))
    return probs


def _grupos(fronteira, restricoes):
    # componentes conexos: casas ligadas por dividirem uma restricao
    pai = {v: v for v in fronteira}

    def achar(v):
        while pai[v] != v:
            pai[v] = pai[pai[v]]
            v = pai[v]
        return v

    for r in restricoes:
        r = list(r)
        for v in r[1:]:
            pai[achar(v)] = achar(r[0])

    grupos = {}
    for v in fronteira:
        grupos.setdefault(achar(v), set()).add(v)
    resultado = []
    for g in grupos.values():
        regras = [r for r in restricoes if r & g]
        resultado.append((sorted(g), regras))
    return resultado


def _enumerar(casas, regras, prior):
    idx = {v: i for i, v in enumerate(casas)}
    regras_idx = [[idx[v] for v in r] for r in regras]
    total = 0.0
    soma = [0.0] * len(casas)
    for combo in product((0, 1), repeat=len(casas)):
        if not all(any(combo[i] for i in r) for r in regras_idx):
            continue
        k = sum(combo)
        peso = (prior ** k) * ((1 - prior) ** (len(casas) - k))
        total += peso
        for i, tem in enumerate(combo):
            if tem:
                soma[i] += peso
    if total == 0:
        return {v: 1.0 for v in casas}
    return {v: soma[i] / total for v, i in idx.items()}
