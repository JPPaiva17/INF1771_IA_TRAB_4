# memoria do mapa durante a partida (zera em toda partida nova, nao pode guardar entre elas)
#
# a ideia e a mesma do wumpus que a gente fez em prolog:
# - onde eu piso e seguro
# - sem brisa, nenhuma vizinha e poco; sem flash, nenhuma vizinha e teleporte
# - se uma casa com brisa so tem uma vizinha que ainda pode ser poco, essa vizinha e o poco

from ai import config
from ai.geometry import ahead, in_bounds, manhattan, neighbors4, opposite

MOVIMENTOS = ("andar", "andar_re")

# quanto tempo (segundos de jogo) a posicao estimada de um inimigo ainda vale
VALIDADE_INIMIGO = 3


class Cell:
    __slots__ = ("visited", "wall", "no_pit", "no_tele", "pit", "tele",
                 "breeze", "flash", "item", "item_seen_at")

    def __init__(self):
        self.visited = False
        self.wall = False
        self.no_pit = False     # provado que nao e poco
        self.no_tele = False    # provado que nao e teleporte
        self.pit = False        # poco com certeza
        self.tele = False       # teleporte com certeza
        self.breeze = None      # None = nunca pisei aqui
        self.flash = None
        self.item = None        # "treasure" ou "powerup"
        self.item_seen_at = 0

    @property
    def safe(self):
        return self.no_pit and self.no_tele and not self.wall

    @property
    def pit_risk(self):
        return not self.no_pit and not self.pit and not self.wall

    @property
    def tele_risk(self):
        return not self.no_tele and not self.tele and not self.wall


class KnowledgeBase:
    def __init__(self, largura=None, altura=None):
        self.largura = largura or config.LARGURA
        self.altura = altura or config.ALTURA
        self.reset()

    def reset(self):
        self.grid = [[Cell() for _ in range(self.altura)] for _ in range(self.largura)]
        self.ultima_acao = None
        self.pos_antes = None       # (x, y, dir) quando a ultima acao foi decidida
        self.inimigo = None         # (x, y, tempo) estimado pelo enemy#N
        self.steps_em = None        # tempo do ultimo "steps"
        self.bloqueios = {}         # (x, y) -> tempo. casa onde bateu com inimigo perto (pode ser ele)
        self.itens_sumidos = {}     # (x, y) -> tempo em que o item sumiu (pra ronda)
        self.itens_tipo = {}        # (x, y) -> "treasure" ou "powerup" (lembra mesmo depois de pegar)
        # None = nao sei, True = sei que volta (o professor avisou ou eu vi)
        self.respawn_visto = True if config.ITEM_VOLTA_CONHECIDO else None
        self.tempo_volta = config.ITEM_VOLTA
        self.brisas = set()         # casas visitadas com brisa
        self.flashes = set()        # casas visitadas com flash

    def cell(self, x, y):
        return self.grid[x][y]

    # ---------- entrada ----------

    def registrar_acao(self, acao, x, y, dir):
        # chamado logo depois do GetDecision, antes da resposta do servidor
        self.ultima_acao = acao
        self.pos_antes = (x, y, dir)

    def atualizar(self, x, y, dir, obs, tempo):
        # chamado quando chega a observacao do ciclo. a posicao ja e a de depois da acao.
        # devolve uma lista de textos pro log (paredes, teleportes e pocos descobertos)
        novidades = []
        if not in_bounds(x, y):
            return novidades
        obs = set(obs)

        self._movimento(x, y, obs, tempo, novidades)
        self.ultima_acao = None

        c = self.cell(x, y)
        c.visited = True
        c.no_pit = True
        c.no_tele = True
        c.wall = False
        c.breeze = "breeze" in obs
        c.flash = "flash" in obs

        for nx, ny in neighbors4(x, y):
            v = self.cell(nx, ny)
            if not c.breeze:
                v.no_pit = True
            if not c.flash:
                v.no_tele = True

        if c.breeze:
            self.brisas.add((x, y))
        if c.flash:
            self.flashes.add((x, y))

        self._propagar(novidades)
        self._itens(x, y, c, obs, tempo, novidades)
        self._inimigos(x, y, dir, obs, tempo)
        return novidades

    def morreu(self, x, y, levou_tiro):
        # o servidor manda a posicao onde morreu. se foi andando e sem tiro, ali e poco
        novidades = []
        if self.ultima_acao in MOVIMENTOS and not levou_tiro and in_bounds(x, y):
            c = self.cell(x, y)
            if not c.pit:
                c.pit = True
                c.no_pit = False
                c.tele = False
                c.no_tele = True
                novidades.append(f"poco em {(x, y)} (morreu nele)")
        self.ultima_acao = None
        self.pos_antes = None
        return novidades

    def _movimento(self, x, y, obs, tempo, novidades):
        if self.ultima_acao not in MOVIMENTOS or self.pos_antes is None:
            return
        ax, ay, adir = self.pos_antes
        d = adir if self.ultima_acao == "andar" else opposite(adir)
        alvo = ahead(ax, ay, d)
        dist = manhattan((ax, ay), (x, y))

        if "blocked" in obs and dist == 0:
            # se tem inimigo perto pode ter sido ele no caminho, entao nao marca parede.
            # uso o blocked do servidor e nao so "nao andou" porque com lag a observacao
            # pode chegar atrasada e a posicao ainda ser a velha
            if in_bounds(*alvo) and "steps" not in obs:
                a = self.cell(*alvo)
                if not a.wall:
                    a.wall = True
                    novidades.append(f"parede em {alvo}")
            elif in_bounds(*alvo):
                # evita essa casa por uns segundos pra nao ficar batendo no inimigo
                self.bloqueios[alvo] = tempo
        elif dist > 2 and in_bounds(*alvo):
            # andou uma casa e apareceu longe: a casa era teleporte.
            # > 2 e nao > 1 pra nao confundir com dois passos seguidos quando o semaforo estoura
            a = self.cell(*alvo)
            if not a.tele and not a.pit:
                a.tele = True
                a.no_pit = True
                novidades.append(f"teleporte em {alvo} (caiu em {(x, y)})")

    def _propagar(self, novidades):
        # repete ate nao descobrir mais nada
        mudou = True
        while mudou:
            mudou = False
            for (bx, by) in self.brisas:
                cand = [p for p in neighbors4(bx, by)
                        if not self.cell(*p).wall and not self.cell(*p).no_pit]
                if len(cand) == 1 and not self.cell(*cand[0]).pit:
                    p = self.cell(*cand[0])
                    p.pit = True
                    p.no_tele = True
                    novidades.append(f"poco certo em {cand[0]}")
                    mudou = True
            for (fx, fy) in self.flashes:
                cand = [p for p in neighbors4(fx, fy)
                        if not self.cell(*p).wall and not self.cell(*p).no_tele]
                if len(cand) == 1 and not self.cell(*cand[0]).tele:
                    t = self.cell(*cand[0])
                    t.tele = True
                    t.no_pit = True
                    novidades.append(f"teleporte certo em {cand[0]}")
                    mudou = True

    def _itens(self, x, y, c, obs, tempo, novidades):
        luz = "treasure" if "blueLight" in obs else "powerup" if "redLight" in obs else None
        if luz:
            if (x, y) in self.itens_sumidos:
                # voltei num lugar onde o item tinha sumido e ele ta la de novo
                passou = tempo - self.itens_sumidos.pop((x, y))
                if not self.respawn_visto:
                    novidades.append(f"item reapareceu em {(x, y)} depois de {passou}s")
                self.respawn_visto = True
                if 0 < passou < self.tempo_volta:
                    self.tempo_volta = passou
                    novidades.append(f"itens voltam em ate {passou}s")
            c.item = luz
            self.itens_tipo[(x, y)] = luz
            c.item_seen_at = tempo
        else:
            if c.item:
                # tinha item e agora nao tem luz: alguem pegou (ou a gente)
                self.itens_sumidos[(x, y)] = tempo
            c.item = None

    def _inimigos(self, x, y, dir, obs, tempo):
        if "steps" in obs:
            self.steps_em = tempo
        for o in obs:
            if o.startswith("enemy#") or o.startswith("eneny#"):
                try:
                    n = int(o.split("#")[1])
                except ValueError:
                    continue
                ex, ey = ahead(x, y, dir, n)
                self.inimigo = (ex, ey, tempo)

    # ---------- consultas ----------

    def bloqueios_ativos(self, tempo, duracao=3):
        return {p for p, t in self.bloqueios.items() if tempo - t <= duracao}

    def inimigo_estimado(self, tempo):
        if self.inimigo and tempo - self.inimigo[2] <= VALIDADE_INIMIGO:
            return self.inimigo[:2]
        return None

    def itens(self, tipo=None):
        r = []
        for x in range(self.largura):
            for y in range(self.altura):
                c = self.grid[x][y]
                if c.item and (tipo is None or c.item == tipo):
                    r.append((x, y))
        return r

    def contagem(self):
        visitadas = seguras = pocos = teles = paredes = 0
        for coluna in self.grid:
            for c in coluna:
                visitadas += c.visited
                seguras += c.safe
                pocos += c.pit
                teles += c.tele
                paredes += c.wall
        return dict(visitadas=visitadas, seguras=seguras, pocos=pocos, teles=teles, paredes=paredes)

    def desenhar(self, pos=None, dir=None):
        # mapa em texto pra debug / fim de partida
        seta = {"north": "^", "east": ">", "south": "v", "west": "<"}
        perto_brisa = self._vizinhas_de(self.brisas)
        perto_flash = self._vizinhas_de(self.flashes)
        linhas = []
        for y in range(self.altura):
            linha = []
            for x in range(self.largura):
                c = self.grid[x][y]
                if pos and (x, y) == tuple(pos):
                    ch = seta.get(dir, "@")
                elif c.wall:
                    ch = "#"
                elif c.pit:
                    ch = "P"
                elif c.tele:
                    ch = "T"
                elif c.item == "treasure":
                    ch = "$"
                elif c.item == "powerup":
                    ch = "+"
                elif c.visited:
                    ch = ":"
                elif c.safe:
                    ch = "."
                elif (x, y) in perto_brisa and c.pit_risk:
                    ch = "p"
                elif (x, y) in perto_flash and c.tele_risk:
                    ch = "t"
                else:
                    ch = " "
                linha.append(ch)
            linhas.append("|" + "".join(linha) + "|")
        borda = "+" + "-" * self.largura + "+"
        legenda = "# parede  P poco  T teleporte  p/t talvez  $ tesouro  + powerup  : visitada  . segura"
        return "\n".join([borda] + linhas + [borda, legenda])

    def _vizinhas_de(self, casas):
        r = set()
        for (x, y) in casas:
            r.update(neighbors4(x, y))
        return r

