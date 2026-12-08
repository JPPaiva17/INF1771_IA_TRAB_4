# constantes do bot num lugar so, pra ajustar rapido (inclusive no dia da competicao)

import os

# tamanho do mapa (confirmado na fase 1: x 0..58, y 0..33)
LARGURA = 59
ALTURA = 34

# log em tela. 0 = so eventos, 1 = uma linha por decisao, 2 = debug
# da pra mudar sem mexer no codigo: BOT_LOG=2 python Program.py
LOG_NIVEL = int(os.environ.get("BOT_LOG", "1"))

# se tiver um caminho aqui o log tambem vai pra esse arquivo (so pra gente olhar depois,
# o bot nunca le isso de volta)
LOG_ARQUIVO = os.environ.get("BOT_LOG_ARQUIVO", "")
