# logica fuzzy pra decidir o quanto vale brigar (agressividade de 0 a 1)
#
# entradas: energia (0..100), distancia do inimigo (casas), segundos desde o ultimo tiro
# levado e quantas vezes ja acertei o alvo. saida: agressividade.
# uso sugeno de ordem zero (cada regra aponta pra um valor fixo e faz media ponderada),
# que da o mesmo efeito do centroide e e bem mais simples de calcular na mao

# valores de saida de cada conjunto
BAIXA = 0.1
MEDIA = 0.5
ALTA = 0.9


def trap(x, a, b, c, d):
    # trapezio: sobe de a ate b, fica 1 ate c, desce ate d
    if x <= a or x >= d:
        return 1.0 if (b <= x <= c) else 0.0
    if x < b:
        return (x - a) / (b - a)
    if x <= c:
        return 1.0
    return (d - x) / (d - c)


def tri(x, a, b, c):
    return trap(x, a, b, b, c)


# ---------- conjuntos de entrada ----------

def energia_baixa(e):
    return trap(e, -1, 0, 20, 40)


def energia_media(e):
    return tri(e, 25, 50, 75)


def energia_alta(e):
    return trap(e, 60, 80, 100, 101)


def perto(d):
    return trap(d, -1, 0, 2, 4)


def medio(d):
    return tri(d, 2, 5, 8)


def longe(d):
    return trap(d, 6, 9, 99, 100)


def levando_tiro(s):
    # s = segundos desde o ultimo tiro levado
    return trap(s, -1, 0, 0.5, 1.5)


def ferido(acertos):
    # alvo que ja levou muito tiro meu (com 100 de energia morre com 10)
    return trap(acertos, 5, 8, 99, 100)


def regras(energia, distancia, seg_dano, acertos):
    eb, em, ea = energia_baixa(energia), energia_media(energia), energia_alta(energia)
    dp, dm, dl = perto(distancia), medio(distancia), longe(distancia)
    lt = levando_tiro(seg_dano)
    sem = 1 - lt
    fer = ferido(acertos)
    # (forca da regra, saida). E = min
    return [
        (min(ea, dp), ALTA),     # energia alta e inimigo perto: vai pra cima
        (min(ea, dm), ALTA),
        (min(ea, dl), MEDIA),    # longe nao vale tanto
        (min(em, sem), ALTA),    # energia media sem estar apanhando: briga
        (min(em, lt), MEDIA),    # energia media apanhando: troca tiro se tiver na frente, nao vai atras
        (min(eb, lt), BAIXA),    # pouca energia e apanhando: foge
        (min(eb, sem), MEDIA),   # pouca energia mas ninguem atirando: so se aparecer na frente
        (min(eb, dp), BAIXA),    # pouca energia com inimigo colado: foge
        (fer, ALTA),             # alvo quase morto: termina o servico
    ]


def agressividade(energia, distancia=10, seg_dano=99.0, acertos=0):
    r = regras(energia, distancia, seg_dano, acertos)
    soma = sum(f for f, _ in r)
    if soma == 0:
        return MEDIA
    return sum(f * v for f, v in r) / soma
