# maquina de estados que decide o que o bot faz a cada ciclo.
# os estados sao testados em ordem de prioridade e o primeiro que se aplica decide.
# cada estado e uma funcao pequena que devolve (acao, motivo) ou None se nao se aplica

import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

from ai import config, fuzzy, risco
from ai.geometry import ahead, manhattan, neighbors4, turn_left, turn_right
from ai.pathfinding import alcancaveis, astar, bfs, distancias, passavel


class Estado(Enum):
    PEGAR = "pegar"
    ATACAR = "atacar"
    FUGIR = "fugir"
    CACAR = "cacar"
    PERSEGUIR = "perseguir"
    RECUPERAR = "recuperar"
    COLETAR = "coletar"
    BUSCAR_ITEM = "buscar_item"
    EXPLORAR = "explorar"
    RONDA = "ronda"
    ARRISCAR = "arriscar"
    ESPERAR = "esperar"


@dataclass
class Contexto:
    x: int
    y: int
    dir: str
    energia: int
    obs: set
    kb: object
    tempo_jogo: int = 0               # segundos de partida (do "g")
    enemy_steps: int | None = None    # N do enemy#N deste ciclo
    agora: float = field(default_factory=time.monotonic)
    ultimo_dano: float = -1e9         # monotonic do ultimo tiro levado
    ultimo_hit: float = -1e9          # monotonic do ultimo tiro acertado
    acertos_alvo: int = 0             # quantas vezes ja acertei o ultimo que eu acertei

    @property
    def pos(self):
        return (self.x, self.y)

    @property
    def estado_busca(self):
        return (self.x, self.y, self.dir)


class Maquina:
    def __init__(self):
        self.reset()

    def reset(self):
        self.estado = Estado.ESPERAR
        self.historico = deque(maxlen=config.ANTI_LOOP_JANELA)
        self.alvos_ignorados = {}     # (x, y) -> ate quando ignorar
        self.alvo = None              # alvo atual de explorar/coletar
        self.giros_caca = 0
        self.pegou_em = {}            # (x, y) -> monotonic da ultima tentativa de pegar
        self.fuga_alvo = None
        self.fuga_desde = 0.0
        self.fuga_eixo = None         # "x" ou "y": eixo da ultima fuga lateral
        self.fuga_fim = -1e9          # quando a ultima fuga terminou
        self.modo_fraco = False       # histerese da energia baixa
        self.ronda_falhas = 0         # quantas vezes conferi bem depois e o item nao tinha voltado
        self.ronda_checks = {}        # (x, y) -> (quantas vezes conferi, quando foi a ultima)
        self.item_cooldown = {}       # (x, y) -> monotonic ate quando nao voltar ali
        self.tiros_sem_hit = 0
        self.hit_visto = -1e9         # ultimo hit que eu ja contei
        self.sem_tiro_ate = -1e9
        self.inimigo_descartado = None  # estimativa que eu ja fui conferir e nao tinha ninguem

    # ---------- entrada ----------

    def decide(self, ctx):
        self.historico.append(ctx.pos)
        self._atualizar_histerese(ctx)

        for estado, regra in self.regras():
            r = regra(ctx)
            if r is not None:
                acao, motivo = r
                self.estado = estado
                return estado, acao, motivo

        self.estado = Estado.ESPERAR
        return Estado.ESPERAR, "", "nada seguro e nao vale arriscar"

    def regras(self):
        # ordem = prioridade. pra mudar a prioridade e so mexer aqui
        return [
            (Estado.PEGAR, self.pegar),
            (Estado.ATACAR, self.atacar),
            (Estado.FUGIR, self.fugir),
            (Estado.CACAR, self.cacar),
            (Estado.PERSEGUIR, self.perseguir),
            (Estado.RECUPERAR, self.recuperar),
            (Estado.COLETAR, self.coletar),
            (Estado.BUSCAR_ITEM, self.buscar_item),
            (Estado.EXPLORAR, self.explorar),
            (Estado.RONDA, self.ronda),
            (Estado.ARRISCAR, self.arriscar),
        ]

    def _atualizar_histerese(self, ctx):
        if ctx.energia < config.LOW_ENERGY:
            self.modo_fraco = True
        elif ctx.energia > config.SAIR_FUGA_ENERGY:
            self.modo_fraco = False

    # ---------- estados ----------

    def pegar(self, ctx):
        # tenta de novo no mesmo lugar so depois de um tempo (se a luz nao sumiu, algo deu errado)
        ultima = self.pegou_em.get(ctx.pos, -1e9)
        if ctx.agora - ultima < 2.0:
            return None
        if "blueLight" in ctx.obs:
            self.pegou_em[ctx.pos] = ctx.agora
            return "pegar_ouro", "tesouro aqui"
        if "redLight" in ctx.obs and ctx.energia < 100:
            self.pegou_em[ctx.pos] = ctx.agora
            return "pegar_powerup", f"powerup aqui (energia {ctx.energia})"
        return None

    def atacar(self, ctx):
        if ctx.enemy_steps is None:
            return None
        self.giros_caca = 0
        if ctx.ultimo_hit > self.hit_visto:
            self.hit_visto = ctx.ultimo_hit
            self.tiros_sem_hit = 0
        if ctx.agora < self.sem_tiro_ate:
            return None
        if self.tiros_sem_hit >= config.MAX_TIROS_SEM_HIT:
            self.tiros_sem_hit = 0
            self.sem_tiro_ate = ctx.agora + config.PAUSA_TIRO
            return None
        if config.USAR_FUZZY:
            ag = self._agressividade(ctx, ctx.enemy_steps)
            if ag < config.FUZZY_ATACAR:
                return None
            self.tiros_sem_hit += 1
            return "atacar", f"inimigo a {ctx.enemy_steps} na frente (agressividade {ag:.2f})"
        levando_tiro = ctx.agora - ctx.ultimo_dano <= config.DANO_RECENTE
        quase_morto = ctx.acertos_alvo >= config.ACERTOS_PRA_MATAR
        # quase sem energia e levando tiro: trocar tiro e perder. so insiste se ele tambem ta quase morto
        if ctx.energia <= config.ENERGIA_CRITICA and levando_tiro and not quase_morto:
            return None
        return "atacar", f"inimigo a {ctx.enemy_steps} na frente"

    def fugir(self, ctx):
        levou_tiro = ctx.agora - ctx.ultimo_dano <= config.DANO_RECENTE

        # continua uma fuga que ja comecou
        if self.fuga_alvo is not None:
            if ctx.pos == self.fuga_alvo or ctx.agora - self.fuga_desde > config.FUGA_MAX:
                self.fuga_alvo = None
                self.fuga_fim = ctx.agora
            else:
                cam = self._caminho_ate(ctx, self.fuga_alvo)
                if cam:
                    return cam[0], f"fugindo pra {self.fuga_alvo}"
                self.fuga_alvo = None

        if levou_tiro:
            # quem atirou ta na minha linha ou coluna. andar pra frente/tras nao adianta,
            # tem que sair de lado
            alvo = self._casa_lateral(ctx)
            if alvo:
                self.fuga_eixo = "x" if alvo[1] == ctx.y else "y"
                self.fuga_alvo = alvo
                self.fuga_desde = ctx.agora
                cam = self._caminho_ate(ctx, alvo)
                if cam:
                    return cam[0], f"levou tiro, saindo de lado pra {alvo}"
            # corredor sem saida do lado: pelo menos vira pra tentar achar quem ta atirando
            if ctx.energia > config.ENERGIA_CRITICA:
                return "virar_direita", "levou tiro num corredor, virando pra achar o atirador"

        if config.USAR_FUZZY:
            fraco = "steps" in ctx.obs and self._agressividade(ctx, 2) < config.FUZZY_FUGIR
        else:
            fraco = self.modo_fraco and "steps" in ctx.obs
        if fraco:
            alvo = self._casa_longe(ctx, 4)
            if alvo:
                self.fuga_alvo = alvo
                self.fuga_desde = ctx.agora
                cam = self._caminho_ate(ctx, alvo)
                if cam:
                    return cam[0], f"energia baixa ({ctx.energia}) e inimigo perto, fugindo"
        return None

    def cacar(self, ctx):
        if "steps" not in ctx.obs:
            self.giros_caca = 0
            return None
        if self.giros_caca >= config.HUNT_MAX_TURNS:
            return None
        if config.USAR_FUZZY:
            if self._agressividade(ctx, 2) < config.FUZZY_CACAR:
                return None
        elif ctx.energia < config.FIGHT_ENERGY:
            return None
        self.giros_caca += 1
        # se vi ele na mira faz pouco, vira pro lado de onde ele tava em vez de girar no escuro
        visto = ctx.kb.inimigo_estimado(ctx.tempo_jogo)
        if visto and visto != ctx.pos:
            d = _direcao_para(ctx.pos, visto)
            if d != ctx.dir:
                giro = "virar_esquerda" if turn_left(ctx.dir) == d else "virar_direita"
                return giro, f"inimigo perto, virando pra onde ele tava {visto}"
        return "virar_direita", f"inimigo perto, procurando ({self.giros_caca}/{config.HUNT_MAX_TURNS})"

    def perseguir(self, ctx):
        # com energia alta, vai atras de quem eu vi na mira faz pouco (abate vale +1000)
        if ctx.energia < config.PERSEGUIR_ENERGIA or ctx.enemy_steps is not None:
            return None
        kb = ctx.kb
        visto = kb.inimigo_estimado(ctx.tempo_jogo)
        if not visto or kb.inimigo == self.inimigo_descartado or visto == ctx.pos:
            return None
        if manhattan(ctx.pos, visto) > config.PERSEGUIR_MAX_DIST:
            return None
        if ctx.pos[0] == visto[0] or ctx.pos[1] == visto[1]:
            d = _direcao_para(ctx.pos, visto)
            if d != ctx.dir:
                giro = "virar_esquerda" if turn_left(ctx.dir) == d else "virar_direita"
                return giro, f"virando pro inimigo visto em {visto}"
            # to alinhado e olhando pra la e nao tem ninguem: ele saiu, esquece essa estimativa
            self.inimigo_descartado = kb.inimigo
            return None
        evitar = self._evitar(ctx)
        acoes, alvo = bfs(kb, ctx.estado_busca,
                          lambda x, y: (x == visto[0] or y == visto[1]) and (x, y) != visto
                          and manhattan((x, y), visto) <= 6, evitar)
        if acoes:
            return acoes[0], f"indo atras do inimigo visto em {visto} (energia {ctx.energia})"
        self.inimigo_descartado = kb.inimigo
        return None

    def recuperar(self, ctx):
        if ctx.energia >= config.POWERUP_SEEK_ENERGY:
            return None
        acoes, alvo = bfs(ctx.kb, ctx.estado_busca,
                          lambda x, y: ctx.kb.cell(x, y).item == "powerup", self._evitar(ctx))
        if acoes:
            return acoes[0], f"indo pegar powerup em {alvo} (energia {ctx.energia})"
        return None

    def coletar(self, ctx):
        acoes, alvo = bfs(ctx.kb, ctx.estado_busca,
                          lambda x, y: ctx.kb.cell(x, y).item == "treasure", self._evitar(ctx))
        if acoes:
            return acoes[0], f"indo pegar tesouro em {alvo}"
        return None

    def buscar_item(self, ctx):
        kb = ctx.kb
        if not config.USAR_RONDA or not kb.respawn_visto or not kb.itens_sumidos:
            return None
        if ctx.pos in kb.itens_sumidos:
            self.item_cooldown[ctx.pos] = ctx.agora + config.ITEM_COOLDOWN
        evitar = self._evitar(ctx)
        dist = distancias(kb, ctx.estado_busca, evitar)
        melhor = None
        for p, sumiu in kb.itens_sumidos.items():
            if p == ctx.pos or self.item_cooldown.get(p, -1e9) > ctx.agora or p not in dist:
                continue
            tipo = kb.itens_tipo.get(p, "treasure")
            if tipo == "powerup":
                if ctx.energia >= 100:
                    continue
                valor = config.VALOR_POWERUP
            else:
                valor = config.VALOR_TESOURO
            d = dist[p]
            chega = ctx.tempo_jogo + d * config.SEG_POR_PASSO
            espera = sumiu + kb.tempo_volta - chega
            if espera > config.ITEM_ESPERA_MAX:
                continue
            taxa = valor / (d + 1)
            if taxa >= config.ITEM_TAXA_MIN and (melhor is None or taxa > melhor[0]):
                melhor = (taxa, p, max(0, espera))
        if not melhor:
            return None
        taxa, p, espera = melhor
        cam = astar(kb, ctx.estado_busca, p, evitar)
        if cam:
            return cam[0], f"indo no item em {p} ({taxa:.0f} pts/passo, volta em {espera:.0f}s)"
        return None

    def explorar(self, ctx):
        self._checar_loop(ctx)

        def fronteira(x, y):
            c = ctx.kb.cell(x, y)
            return c.safe and not c.visited and not self._ignorado(ctx, (x, y))

        acoes, alvo = bfs(ctx.kb, ctx.estado_busca, fronteira, self._evitar(ctx))
        if acoes:
            self.alvo = alvo
            return acoes[0], f"explorar {alvo}"
        return None

    def ronda(self, ctx):
        # nada pra explorar: volta nos lugares onde ja peguei item pra ver se reapareceu.
        # nao sabemos se o servidor faz isso, entao se conferir algumas vezes e nunca voltar, desiste
        kb = ctx.kb
        if not config.USAR_RONDA:
            return None
        if kb.respawn_visto is not True and self.ronda_falhas >= config.RONDA_MAX_FALHAS:
            return None
        agora = ctx.tempo_jogo

        def pronto(p, sumiu):
            # cada vez que confiro e nao tem nada, espero o dobro pra voltar ali
            n, ultima = self.ronda_checks.get(p, (0, sumiu))
            return agora - ultima >= config.RONDA_ESPERA * (2 ** n)

        prontos = {p for p, t in kb.itens_sumidos.items() if pronto(p, t)}
        if ctx.pos in prontos:
            # cheguei e nao tem luz (senao o PEGAR tinha pego)
            n, _ = self.ronda_checks.get(ctx.pos, (0, 0))
            self.ronda_checks[ctx.pos] = (n + 1, agora)
            if kb.respawn_visto is not True and agora - kb.itens_sumidos[ctx.pos] >= config.RONDA_PROVA:
                self.ronda_falhas += 1
            prontos.discard(ctx.pos)
        if not prontos:
            return None
        acoes, alvo = bfs(kb, ctx.estado_busca, lambda x, y: (x, y) in prontos, self._evitar(ctx))
        if acoes:
            return acoes[0], f"conferindo se o item voltou em {alvo}"
        return None

    def arriscar(self, ctx):
        # sem casa segura pra explorar. escolhe a casa de menor risco que da pra alcancar.
        # teleporte possivel e melhor que poco possivel (teleporte nao mata)
        candidatas = self._candidatas_risco(ctx)
        if not candidatas:
            return None
        restante = config.DURACAO_PARTIDA - ctx.tempo_jogo
        melhor = None
        for pos, p_poco, p_tele in candidatas:
            if p_poco > 0 and (p_poco > config.ARRISCAR_MAX_PROB or restante < config.ARRISCAR_TEMPO_MIN):
                continue
            nota = (p_poco * 10 + p_tele, manhattan(ctx.pos, pos))
            if melhor is None or nota < melhor[0]:
                melhor = (nota, pos, p_poco, p_tele)
        if melhor is None:
            return None
        _, pos, p_poco, p_tele = melhor
        cam = astar(ctx.kb, ctx.estado_busca, pos, self._evitar(ctx), permitir_alvo_arriscado=True)
        if cam:
            return cam[0], f"arriscando {pos} (poco {p_poco:.0%}, tele {p_tele:.0%})"
        return None

    # ---------- ajudas ----------

    def _agressividade(self, ctx, distancia):
        return fuzzy.agressividade(ctx.energia, distancia, ctx.agora - ctx.ultimo_dano, ctx.acertos_alvo)

    def _evitar(self, ctx):
        return ctx.kb.bloqueios_ativos(ctx.tempo_jogo)

    def _caminho_ate(self, ctx, alvo):
        return astar(ctx.kb, ctx.estado_busca, alvo, self._evitar(ctx))

    def _casa_lateral(self, ctx):
        # casa segura do lado esquerdo ou direito (perpendicular a onde to olhando).
        # se acabei de fugir e levei tiro de novo, o atirador ta no eixo que eu fugi,
        # entao agora foge no outro eixo (senao fica rodando na linha dele)
        dirs = [turn_left(ctx.dir), turn_right(ctx.dir)]
        if self.fuga_eixo and ctx.agora - self.fuga_fim < config.DANO_RECENTE * 2:
            if self.fuga_eixo == "x":
                dirs = ["north", "south"]
            else:
                dirs = ["east", "west"]
        for d in dirs:
            nx, ny = ahead(ctx.x, ctx.y, d)
            if passavel(ctx.kb, nx, ny, self._evitar(ctx)):
                return (nx, ny)
        return None

    def _casa_longe(self, ctx, dist):
        evitar = self._evitar(ctx)
        acoes, alvo = bfs(ctx.kb, ctx.estado_busca,
                          lambda x, y: manhattan((x, y), ctx.pos) >= dist, evitar)
        return alvo

    def _ignorado(self, ctx, pos):
        ate = self.alvos_ignorados.get(pos)
        return ate is not None and ctx.agora < ate

    def _checar_loop(self, ctx):
        # se ficou rodando nas mesmas poucas casas, ignora o alvo atual por um tempo
        if len(self.historico) < self.historico.maxlen:
            return
        if len(set(self.historico)) <= config.ANTI_LOOP_DISTINTAS and self.alvo is not None:
            self.alvos_ignorados[self.alvo] = ctx.agora + config.IGNORAR_ALVO
            self.historico.clear()

    def _candidatas_risco(self, ctx):
        # casas nao seguras (e nao poco/tele/parede certos) do lado de uma casa que eu alcanco.
        # chance de poco = 1 / (quantas vizinhas da brisa ainda podem ser poco), pega a maior
        kb = ctx.kb
        evitar = self._evitar(ctx)
        p_pocos = risco.probabilidades(kb, "poco")
        p_teles = risco.probabilidades(kb, "tele")
        # so vizinhas de casas que eu ja pisei: dessas eu sei o que senti
        chego = {p for p in alcancaveis(kb, ctx.estado_busca, evitar) if kb.cell(*p).visited}

        vistas = set()
        r = []
        for a in chego:
            for v in neighbors4(*a):
                if v in vistas or v in chego or v in evitar:
                    continue
                vistas.add(v)
                c = kb.cell(*v)
                if c.wall or c.pit or c.tele or c.safe:
                    continue
                p_poco = 0.0 if c.no_pit else p_pocos.get(v, config.DENSIDADE_POCO)
                p_tele = 0.0 if c.no_tele else p_teles.get(v, config.DENSIDADE_TELE)
                r.append((v, p_poco, p_tele))
        return r


def _direcao_para(de, para):
    # direcao que mais aproxima (o eixo com mais diferenca)
    dx, dy = para[0] - de[0], para[1] - de[1]
    if abs(dx) >= abs(dy):
        return "east" if dx > 0 else "west"
    return "south" if dy > 0 else "north"

