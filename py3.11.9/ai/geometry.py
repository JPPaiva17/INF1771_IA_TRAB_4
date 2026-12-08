# direcoes e vizinhanca no mapa. north diminui o y (origem no canto de cima a esquerda)

from ai import config

DIRS = ["north", "east", "south", "west"]
DELTA = {"north": (0, -1), "east": (1, 0), "south": (0, 1), "west": (-1, 0)}


def turn_left(dir):
    return DIRS[(DIRS.index(dir) - 1) % 4]


def turn_right(dir):
    return DIRS[(DIRS.index(dir) + 1) % 4]


def opposite(dir):
    return DIRS[(DIRS.index(dir) + 2) % 4]


def in_bounds(x, y):
    return 0 <= x < config.LARGURA and 0 <= y < config.ALTURA


def ahead(x, y, dir, n=1):
    dx, dy = DELTA[dir]
    return x + dx * n, y + dy * n


def neighbors4(x, y):
    # so as que estao dentro do mapa (a borda e parede)
    viz = []
    for dx, dy in DELTA.values():
        nx, ny = x + dx, y + dy
        if in_bounds(nx, ny):
            viz.append((nx, ny))
    return viz


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
