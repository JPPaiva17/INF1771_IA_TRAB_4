# busca de caminho no mapa da memoria. o estado e (x, y, dir) porque virar custa
# igual andar, entao a direcao entra na conta. todas as acoes custam 1:
#   virar_esquerda, virar_direita, andar (frente), andar_re (tras, sem virar)
# so passa por casa segura (sem poco e sem teleporte provados) que nao e parede

import heapq
from collections import deque

from ai.geometry import ahead, in_bounds, manhattan, opposite, turn_left, turn_right

ACOES = ("andar", "andar_re", "virar_esquerda", "virar_direita")


def passavel(kb, x, y, evitar=()):
    if not in_bounds(x, y) or (x, y) in evitar:
        return False
    c = kb.cell(x, y)
    return c.safe and not c.pit and not c.tele


def vizinhos(kb, estado, evitar=(), alvo_livre=None):
    # alvo_livre: casa que pode ser usada mesmo nao sendo segura (modo arriscar)
    x, y, d = estado
    for acao in ACOES:
        if acao == "virar_esquerda":
            yield acao, (x, y, turn_left(d))
        elif acao == "virar_direita":
            yield acao, (x, y, turn_right(d))
        else:
            nx, ny = ahead(x, y, d if acao == "andar" else opposite(d))
            if (nx, ny) == alvo_livre and in_bounds(nx, ny) and not kb.cell(nx, ny).wall:
                yield acao, (nx, ny, d)
            elif passavel(kb, nx, ny, evitar):
                yield acao, (nx, ny, d)


def _caminho(pais, fim):
    acoes = []
    while pais[fim] is not None:
        anterior, acao = pais[fim]
        acoes.append(acao)
        fim = anterior
    acoes.reverse()
    return acoes


def bfs(kb, inicio, objetivo, evitar=(), alvo_livre=None, limite=20000):
    # busca em largura ate a primeira casa que satisfaz objetivo(x, y).
    # como tudo custa 1, a primeira que achar e a mais barata.
    # devolve (lista de acoes, casa) ou (None, None)
    if objetivo(inicio[0], inicio[1]):
        return [], (inicio[0], inicio[1])
    pais = {inicio: None}
    fila = deque([inicio])
    while fila and len(pais) < limite:
        estado = fila.popleft()
        for acao, prox in vizinhos(kb, estado, evitar, alvo_livre):
            if prox in pais:
                continue
            pais[prox] = (estado, acao)
            if objetivo(prox[0], prox[1]):
                return _caminho(pais, prox), (prox[0], prox[1])
            fila.append(prox)
    return None, None


def astar(kb, inicio, alvo, evitar=(), permitir_alvo_arriscado=False):
    # caminho mais barato ate uma casa especifica. devolve lista de acoes ou None
    alvo = tuple(alvo)
    if (inicio[0], inicio[1]) == alvo:
        return []
    alvo_livre = alvo if permitir_alvo_arriscado else None

    def h(estado):
        x, y, d = estado
        dist = manhattan((x, y), alvo)
        # se o alvo nao ta na linha da frente nem de tras, vai ter que virar pelo menos uma vez
        fx, fy = ahead(x, y, d)
        alinhado = (fx - x and alvo[1] == y) or (fy - y and alvo[0] == x)
        return dist + (0 if alinhado else 1)

    contador = 0
    abertos = [(h(inicio), 0, contador, inicio)]
    custo = {inicio: 0}
    pais = {inicio: None}
    while abertos:
        _, g, _, estado = heapq.heappop(abertos)
        if (estado[0], estado[1]) == alvo:
            return _caminho(pais, estado)
        if g > custo.get(estado, 1 << 30):
            continue
        for acao, prox in vizinhos(kb, estado, evitar, alvo_livre):
            ng = g + 1
            if ng < custo.get(prox, 1 << 30):
                custo[prox] = ng
                pais[prox] = (estado, acao)
                contador += 1
                heapq.heappush(abertos, (ng + h(prox), ng, contador, prox))
    return None


def bfs_frontier(kb, inicio, evitar=()):
    # casa segura mais perto que eu ainda nao visitei
    def fronteira(x, y):
        c = kb.cell(x, y)
        return c.safe and not c.visited
    return bfs(kb, inicio, fronteira, evitar)


def nearest(kb, inicio, predicado, evitar=()):
    return bfs(kb, inicio, predicado, evitar)


def distancias(kb, inicio, evitar=()):
    vistos = {inicio: 0}
    fila = deque([inicio])
    dist = {(inicio[0], inicio[1]): 0}
    while fila:
        estado = fila.popleft()
        d = vistos[estado] + 1
        for _, prox in vizinhos(kb, estado, evitar):
            if prox not in vistos:
                vistos[prox] = d
                casa = (prox[0], prox[1])
                if casa not in dist:
                    dist[casa] = d
                fila.append(prox)
    return dist


def alcancaveis(kb, inicio, evitar=()):
    # todas as casas que da pra chegar andando so por casa segura
    vistos = {inicio}
    fila = deque([inicio])
    casas = {(inicio[0], inicio[1])}
    while fila:
        estado = fila.popleft()
        for _, prox in vizinhos(kb, estado, evitar):
            if prox not in vistos:
                vistos.add(prox)
                casas.add((prox[0], prox[1]))
                fila.append(prox)
    return casas

