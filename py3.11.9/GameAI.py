#!/usr/bin/env python

"""GameAI.py: INF1771 GameAI File - Where Decisions are made."""
#############################################################
#Copyright 2020 Augusto Baffa
#
#Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
#
#The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
#
#THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################
__author__      = "Augusto Baffa"
__copyright__   = "Copyright 2020, Rio de janeiro, Brazil"
__license__ = "GPL"
__version__ = "1.0.0"
__email__ = "abaffa@inf.puc-rio.br"
#############################################################

import random
import threading
import time
from collections import Counter
from Map.Position import Position
from ai import config, logger
from ai.knowledge_base import KnowledgeBase
from ai.fsm import Contexto, Maquina
from enum import Enum
from typing import List, Dict

# <summary>
# Game AI Example
# </summary>
class GameAI():

    # state pode ser ready, game, dead ou gameover
    # o mapa da memoria tem que ser criado no __init__/reset, nao aqui na classe
    player = Position()
    state = "ready"
    dir = "north"
    score = 0
    energy = 0
    game_status = ""
    game_time = 0
    last_attacker = None
    last_target = None
    # observacoes do ciclo atual e distancia do inimigo na mira (None = ninguem)
    obs = []
    enemy_steps = None

    def __init__(self):
        self.player = Position()
        self.kb = KnowledgeBase()
        self.fsm = Maquina()
        self.ultimo_dano = -1e9
        self.ultimo_hit = -1e9
        # quantas vezes cada um acertou a gente / a gente acertou cada um (so na partida)
        self.agressores = Counter()
        self.acertos = Counter()
        # GetObservations vem da thread do socket e GetDecision da thread do timer
        self.lock = threading.Lock()

    # <summary>
    # Refresh player status
    # </summary>
    # <param name="x">player position x</param>
    # <param name="y">player position y</param>
    # <param name="dir">player direction</param>
    # <param name="state">player state</param>
    # <param name="score">player score</param>
    # <param name="energy">player energy</param>
    # comparando com a posicao anterior da pra saber se bateu (nao mexeu) ou se teleportou (pulou longe)
    def SetStatus(self, x: int, y: int, dir: str, state: str, score: int, energy: int):

        if state == "dead" and self.state != "dead":
            logger.evento(self.game_time, f"morreu em ({x},{y}) com {score} pontos")
            # energia caiu pra 0 de uma vez = poco. se vinha perdendo de 10 em 10 foi tiro
            levou_tiro = self.last_attacker is not None and self.energy <= 10
            with self.lock:
                novidades = self.kb.morreu(x, y, levou_tiro)
            for n in novidades:
                logger.evento(self.game_time, n)

        self.SetPlayerPosition(x, y)
        self.dir = dir.lower()

        self.state = state
        self.score = score
        self.energy = energy


    # <summary>
    # Get list of observable adjacent positions
    # </summary>
    # <returns>List of observable adjacent positions</returns>
    def GetCurrentObservableAdjacentPositions(self) -> List[Position]:
        return self.GetObservableAdjacentPositions(self.player)
        
    # nao checa os limites do mapa, pode voltar coordenada negativa
    def GetObservableAdjacentPositions(self, pos):
        ret = []

        ret.append(Position(pos.x - 1, pos.y))
        ret.append(Position(pos.x + 1, pos.y))
        ret.append(Position(pos.x, pos.y - 1))
        ret.append(Position(pos.x, pos.y + 1))

        return ret


    # <summary>
    # Get list of all adjacent positions (including diagonal)
    # </summary>
    # <returns>List of all adjacent positions (including diagonal)</returns>
    def GetAllAdjacentPositions(self):
    
        ret = []

        ret.append(Position(self.player.x - 1, self.player.y - 1))
        ret.append(Position(self.player.x, self.player.y - 1))
        ret.append(Position(self.player.x + 1, self.player.y - 1))

        ret.append(Position(self.player.x - 1, self.player.y))
        ret.append(Position(self.player.x + 1, self.player.y))

        ret.append(Position(self.player.x - 1, self.player.y + 1))
        ret.append(Position(self.player.x, self.player.y + 1))
        ret.append(Position(self.player.x + 1, self.player.y + 1))

        return ret

    # north diminui o y, entao a origem e no canto de cima a esquerda
    # da pra usar com o N do enemy#N pra saber onde ta o inimigo
    def NextPositionAhead(self, steps):
        ret = None
        if self.dir == "north":
            ret = Position(self.player.x, self.player.y - steps)
        elif self.dir == "east":
            ret = Position(self.player.x + steps, self.player.y)
        elif self.dir == "south":
            ret = Position(self.player.x, self.player.y + steps)
        elif self.dir == "west":
            ret = Position(self.player.x - steps, self.player.y)
        return ret

    # <summary>
    # Get next forward position
    # </summary>
    # <returns>next forward position</returns>
    def NextPosition(self) -> Position:
        return self.NextPositionAhead(1)
        
    # NextPosition ta definido duas vezes, vale essa de baixo (faz a mesma coisa)
    def NextPosition(self):
    
        ret = None
        
        if self.dir == "north":
            ret = Position(self.player.x, self.player.y - 1)
                
        elif self.dir == "east":
                ret = Position(self.player.x + 1, self.player.y)
                
        elif self.dir == "south":
                ret = Position(self.player.x, self.player.y + 1)
                
        elif self.dir == "west":
                ret = Position(self.player.x - 1, self.player.y)

        return ret
    

    # <summary>
    # Player position
    # </summary>
    # <returns>player position</returns>
    def GetPlayerPosition(self):
        return Position(self.player.x, self.player.y)


    # <summary>
    # Set player position
    # </summary>
    # <param name="x">x position</param>
    # <param name="y">y position</param>
    def SetPlayerPosition(self, x: int, y: int):
        self.player.x = x
        self.player.y = y
    

    # <summary>
    # Observations received
    # </summary>
    # <param name="o">list of observations</param>
    def GetObservations(self, o):
    
        # IMPLEMENTAR
        # como sua solucao vai tratar as observacoes?
        # como seu bot vai memorizar os lugares por onde passou?
        # aqui, recebe-se as observacoes dos sensores para as
        # coordenadas atuais do player
        # damage e hit chegam sozinhos fora do ciclo, nao podem apagar as outras observacoes
        if o == ["damage"]:
            self.ultimo_dano = time.monotonic()
            return
        if o == ["hit"]:
            self.ultimo_hit = time.monotonic()
            return

        self.obs = list(o)
        self.enemy_steps = None

        for s in o:
        
            if s == "blocked":
                pass
            
            elif s == "steps":
                pass
            
            elif s == "breeze":
                pass

            elif s == "flash":
                pass

            elif s == "blueLight":
                pass

            elif s == "redLight":
                pass

            elif s == "greenLight":
                pass

            elif s == "weakLight":
                pass

            elif s == "damage":
                pass

            elif s == "hit":
                pass
            
            elif s.startswith("enemy#") or s.startswith("eneny#"):
                # o enunciado fala que pode vir "eneny#" (erro de digitacao do servidor)
                try:
                    self.enemy_steps = int(s.split("#")[1])
                except ValueError:
                    pass

        self.AtualizarKB()


    # <summary>
    # No observations received
    # </summary>
    def GetObservationsClean(self):
    
        # IMPLEMENTAR
        # como "apagar/esquecer" as observacoes?
        # devemos apagar as atuais para poder receber novas
        # se nao apagarmos, as novas se misturam com as anteriores
        self.obs = []
        self.enemy_steps = None
        # nao observar nada tambem e informacao (sem brisa = vizinhas sem poco)
        self.AtualizarKB()

    # passa a observacao do ciclo pra memoria do mapa
    def AtualizarKB(self):
        if self.state != "game":
            return
        with self.lock:
            novidades = self.kb.atualizar(self.player.x, self.player.y, self.dir, self.obs, self.game_time)
        for n in novidades:
            if n.startswith("parede"):
                logger.debug(self.game_time, n)
            else:
                logger.evento(self.game_time, n)
    

    # o Bot chama quando o estado do jogo muda (Ready, Game, Gameover)
    def OnGameStatus(self, status):
        self.game_status = status
        if status == "Game":
            self.NovaPartida()
        elif status == "Gameover" and config.LOG_NIVEL >= 1:
            # mapa que o bot montou na partida, pra comparar com o visualizador
            with self.lock:
                c = self.kb.contagem()
                mapa = self.kb.desenhar((self.player.x, self.player.y), self.dir)
            logger.evento(self.game_time, f"fim de partida: {self.score} pontos, mapa conhecido {c}")
            print(mapa, flush=True)

    # tudo que o bot aprendeu tem que ser esquecido aqui, nao pode passar de uma partida pra outra
    def NovaPartida(self):
        with self.lock:
            self.kb.reset()
            self.fsm.reset()
        self.ultimo_dano = -1e9
        self.ultimo_hit = -1e9
        self.agressores.clear()
        self.acertos.clear()
        self.last_attacker = None
        self.last_target = None
        self.obs = []
        self.enemy_steps = None
        logger.evento(0, "nova partida, memoria zerada")

    # nome de quem atirou na gente / de quem a gente acertou
    def OnDamage(self, nome):
        self.last_attacker = nome
        self.agressores[nome] += 1
        logger.evento(self.game_time, f"levou tiro de {nome} ({self.agressores[nome]}x na partida)")

    def OnHit(self, nome):
        self.last_target = nome
        self.acertos[nome] += 1
        logger.evento(self.game_time, f"acertou {nome} ({self.acertos[nome]}x na partida)")


    # <summary>
    # Get Decision
    # </summary>
    # <returns>command string to new decision</returns>
    def GetDecision(self) -> str:

        # morto ou fora da partida nao faz nada (e nao enche o log)
        if self.state != "game":
            return ""

        decisao, motivo = self.Decidir()
        logger.decisao(self.game_time, self.player.x, self.player.y, self.dir,
                       self.energy, self.score, self.obs, decisao, motivo)
        # a KB precisa saber de onde a gente saiu pra deduzir parede e teleporte
        with self.lock:
            self.kb.registrar_acao(decisao, self.player.x, self.player.y, self.dir)
        return decisao

    # devolve (acao, motivo). o motivo vai pro log
    def Decidir(self):

        # IMPLEMENTAR
        # Qual a decisão do seu bot?

        # A cada ciclo, o bot segue os passos:
        # 1- Solicita observações
        # 2- Ao receber observações:
        # 2.1 - chama "GetObservationsClean()" para apagar as anteriores
        # 2.2 - chama "GetObservations(_)" passando as novas observacoes
        # 3- chama "GetDecision()" para perguntar o que deve fazer agora
        # 4- envia decisão ao servidor
        # 5- após ação enviada, reinicia voltando ao passo 1
        
        # maquina de estados (ai/fsm.py): pegar > atacar > fugir > cacar > recuperar > coletar > explorar > arriscar
        ctx = Contexto(x=self.player.x, y=self.player.y, dir=self.dir, energia=self.energy,
                       obs=set(self.obs), kb=self.kb, tempo_jogo=self.game_time,
                       enemy_steps=self.enemy_steps, ultimo_dano=self.ultimo_dano,
                       ultimo_hit=self.ultimo_hit,
                       acertos_alvo=self.acertos[self.last_target] if self.last_target else 0)
        with self.lock:
            estado, acao, motivo = self.fsm.decide(ctx)
        return acao, f"{estado.value.upper()}: {motivo}"

