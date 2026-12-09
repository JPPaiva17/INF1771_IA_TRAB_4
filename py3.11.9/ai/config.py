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

# ---------- decisao (fase 6) ----------
# duracao da partida no servidor de treino (medido na fase 1). usado pra decidir se vale arriscar
DURACAO_PARTIDA = int(os.environ.get("BOT_DURACAO", "300"))

LOW_ENERGY = 30             # abaixo disso foge quando tem inimigo perto
SAIR_FUGA_ENERGY = 50       # so sai do modo fuga acima disso (histerese)
FIGHT_ENERGY = 50           # acima disso vai atras de quem ta perto
POWERUP_SEEK_ENERGY = 70    # abaixo disso vale ir buscar power-up conhecido
HUNT_MAX_TURNS = 3          # giros procurando inimigo antes de desistir
DANO_RECENTE = 1.5          # segundos que um tiro levado ainda conta como "acabei de levar"
FUGA_MAX = 2.5              # segundos no maximo fugindo de um tiro
ENERGIA_CRITICA = 20        # com isso ou menos, levando tiro, foge em vez de trocar tiro
ACERTOS_PRA_MATAR = 8       # se ja acertei o alvo isso tudo ele ta quase morto, vale insistir

ANTI_LOOP_JANELA = 16       # olha as ultimas N posicoes
ANTI_LOOP_DISTINTAS = 3     # se ficou em <= N casas diferentes nesse tempo, ta em loop
IGNORAR_ALVO = 10           # segundos ignorando um alvo que deu loop

ARRISCAR_MAX_PROB = 0.34    # chance maxima de poco aceita no modo arriscar
ARRISCAR_TEMPO_MIN = 45     # se faltar menos que isso (s) nao arrisca poco, fica parado

# ---------- extras (fase 8) ----------
USAR_FUZZY = True           # False volta pros limiares fixos da fase 6/7
FUZZY_ATACAR = 0.20         # com inimigo na frente, atira se agressividade >= isso
FUZZY_CACAR = 0.55          # com passos perto, vai procurar se >= isso
FUZZY_FUGIR = 0.35          # com passos perto, foge se < isso

# chance a priori de uma casa qualquer ser poco / teleporte (chute pelos mapas vistos:
# uns 35 pocos e 6 teleportes em 2006 casas)
DENSIDADE_POCO = 0.02
DENSIDADE_TELE = 0.003

USAR_RONDA = True           # voltar nos lugares onde ja teve item pra ver se reapareceu
RONDA_ESPERA = 20           # segundos depois de pegar antes de voltar pra conferir (dobra a cada tentativa)
RONDA_PROVA = 90            # so conta como "nao volta" se ja passou isso desde que o item sumiu
RONDA_MAX_FALHAS = 3        # com isso de provas de que nao volta, desiste da ronda

ITEM_VOLTA = int(os.environ.get("BOT_ITEM_VOLTA", "15"))
ITEM_VOLTA_CONHECIDO = True     # ja comeca sabendo que volta, nao precisa descobrir
SEG_POR_PASSO = 0.12            # cada acao leva uns 0.1 s + rede
VALOR_TESOURO = 750             # ouro 1000 / anel 500, nao da pra saber qual e pela luz
VALOR_POWERUP = 200             # so conta se a energia nao ta cheia
ITEM_TAXA_MIN = 15              # pontos por passo minimos pra largar a exploracao e ir no item
ITEM_ESPERA_MAX = 2             # chegar no maximo isso antes do item voltar
ITEM_COOLDOWN = 3               # cheguei e nao tinha nada: deixa esse lugar quieto por um tempo

MAX_TIROS_SEM_HIT = 4           # tiros seguidos sem acertar antes de parar
PAUSA_TIRO = 1.5                # segundos sem atirar depois disso

PERSEGUIR_ENERGIA = 80          # so vai atras de inimigo com energia alta
PERSEGUIR_MAX_DIST = 12         # e se ele tiver perto
