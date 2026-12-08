# maquina de estados que decide o que o bot faz a cada ciclo.
# os estados sao testados em ordem de prioridade e o primeiro que se aplica decide.
# cada estado e uma funcao pequena que devolve (acao, motivo) ou None se nao se aplica

import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

from ai import config
from ai.geometry import ahead, manhattan, neighbors4, turn_left, turn_right
from ai.pathfinding import alcancaveis, astar, bfs, passavel


class Estado(Enum):
    PEGAR = "pegar"
    ATACAR = "atacar"
    FUGIR = "fugir"
    CACAR = "cacar"
    RECUPERAR = "recuperar"
    COLETAR = "coletar"
    EXPLORAR = "explorar"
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
        self.modo_fraco = False       # histerese da energia baixa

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
            (Estado.RECUPERAR, self.recuperar),
            (Estado.COLETAR, self.coletar),
            (Estado.EXPLORAR, self.explorar),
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
        if ctx.enemy_steps is not None:
            self.giros_caca = 0
            return "atacar", f"inimigo a {ctx.enemy_steps} na frente"
        return None

    def fugir(self, ctx):
        levou_tiro = ctx.agora - ctx.ultimo_dano <= config.DANO_RECENTE

        # continua uma fuga que ja comecou
        if self.fuga_alvo is not None:
            if ctx.pos == self.fuga_alvo or ctx.agora - self.fuga_desde > config.FUGA_MAX:
                self.fuga_alvo = None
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
                self.fuga_alvo = alvo
                self.fuga_desde = ctx.agora
                cam = self._caminho_ate(ctx, alvo)
                if cam:
                    return cam[0], f"levou tiro, saindo de lado pra {alvo}"

        if self.modo_fraco and "steps" in ctx.obs:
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
        if ctx.energia < config.FIGHT_ENERGY or self.giros_caca >= config.HUNT_MAX_TURNS:
            return None
        self.giros_caca += 1
        return "virar_direita", f"inimigo perto, procurando ({self.giros_caca}/{config.HUNT_MAX_TURNS})"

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

    def _evitar(self, ctx):
        return ctx.kb.bloqueios_ativos(ctx.tempo_jogo)

    def _caminho_ate(self, ctx, alvo):
        return astar(ctx.kb, ctx.estado_busca, alvo, self._evitar(ctx))

    def _casa_lateral(self, ctx):
        # casa segura do lado esquerdo ou direito (perpendicular a onde to olhando)
        for d in (turn_left(ctx.dir), turn_right(ctx.dir)):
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
        # so vizinhas de casas que eu ja pisei: dessas eu sei o que senti
        chego = {p for p in alcancaveis(kb, ctx.estado_busca, evitar) if kb.cell(*p).visited}

        def prob(pos, conjunto, provado):
            p = 0.0
            for b in neighbors4(*pos):
                if b in conjunto:
                    cand = [v for v in neighbors4(*b)
                            if not kb.cell(*v).wall and not getattr(kb.cell(*v), provado)]
                    if cand:
                        p = max(p, 1 / len(cand))
            return p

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
                p_poco = 0.0 if c.no_pit else prob(v, kb.brisas, "no_pit")
                p_tele = 0.0 if c.no_tele else prob(v, kb.flashes, "no_tele")
                r.append((v, p_poco, p_tele))
        return r
