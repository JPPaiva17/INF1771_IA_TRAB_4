# log em tela das acoes (o enunciado pede). uma linha por decisao:
# [02:31] (12,07) E en= 80 pt= +1340 | breeze,steps | andar | explorar
#
# o Bot e o socket rodam em threads diferentes, por isso o lock no print

import threading

from ai import config

_lock = threading.Lock()
_arquivo = None

LETRA_DIR = {"north": "N", "east": "E", "south": "S", "west": "W"}


def _abrir_arquivo():
    global _arquivo
    if _arquivo is None and config.LOG_ARQUIVO:
        _arquivo = open(config.LOG_ARQUIVO, "a", encoding="utf-8", buffering=1)
    return _arquivo


def _escrever(linha):
    with _lock:
        print(linha, flush=True)
        f = _abrir_arquivo()
        if f:
            f.write(linha + "\n")


def tempo(segundos):
    segundos = max(0, int(segundos))
    return f"{segundos // 60:02d}:{segundos % 60:02d}"


def decisao(t, x, y, dir, energia, pontos, obs, acao, motivo):
    if config.LOG_NIVEL < 1:
        return
    obs_txt = ",".join(obs) if obs else "-"
    acao_txt = acao if acao else "(espera)"
    _escrever(f"[{tempo(t)}] ({x:02d},{y:02d}) {LETRA_DIR.get(dir, '?')} "
              f"en={energia:3d} pt={pontos:+6d} | {obs_txt} | {acao_txt} | {motivo}")


def evento(t, texto):
    # coisas importantes que aparecem mesmo com LOG_NIVEL 0
    _escrever(f"[{tempo(t)}] !! {texto}")


def debug(t, texto):
    if config.LOG_NIVEL >= 2:
        _escrever(f"[{tempo(t)}]    {texto}")

