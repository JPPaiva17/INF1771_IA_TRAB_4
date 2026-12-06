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

#############################################################
# [GRUPO] VISÃO GERAL DESTE ARQUIVO
#
# É AQUI que fica o nosso trabalho. Hoje o GameAI só guarda o status
# do jogador e decide ALEATORIAMENTE. Precisamos implementar:
#   1. Knowledge base (mapa 59x34 em memória) - em GetObservations
#   2. Limpeza das observações do ciclo        - em GetObservationsClean
#   3. Decisão (máquina de estados + A*)       - em GetDecision
#   4. Reset da memória a cada nova partida (regra: nada persiste)
# Passo a passo completo em docs/IMPLEMENTACAO.md.
#
# Sistema de coordenadas (deduzido de NextPositionAhead):
#   origem no canto superior esquerdo; x cresce para LESTE,
#   y cresce para o SUL ("north" = y - 1).
#   Direções: "north", "east", "south", "west" (sempre minúsculas).
#
# Quem chama os métodos daqui (Bot.py):
#   SetStatus(...)          <- resposta "s" (a cada ciclo)
#   GetObservations([...])  <- resposta "o" com conteúdo, e também
#                              ["hit"] / ["damage"] a qualquer momento
#   GetObservationsClean()  <- resposta "o" VAZIA (nada observado)
#   GetDecision()           <- a cada thread_interval durante "Game"
#############################################################

import random
from Map.Position import Position
from enum import Enum
from typing import List, Dict

# <summary>
# Game AI Example
# </summary>
class GameAI():

    # Atributos de CLASSE (compartilhados entre instâncias). Funciona
    # porque o Bot cria um único GameAI, mas a knowledge base deve ser
    # criada no __init__/reset (atributo de instância), não aqui.
    # state ∈ {"ready", "game", "dead", "gameover"} (enum State do devkit)
    player = Position()
    state = "ready"
    dir = "north"
    score = 0
    energy = 0

    # <summary>
    # Refresh player status
    # </summary>
    # <param name="x">player position x</param>
    # <param name="y">player position y</param>
    # <param name="dir">player direction</param>
    # <param name="state">player state</param>
    # <param name="score">player score</param>
    # <param name="energy">player energy</param>
    #
    # [GRUPO] Chamado a cada resposta "s". Comparar a posição nova com a
    # anterior permite detectar:
    #   - passo normal (mudou 1 casa na direção esperada);
    #   - "blocked" (não mudou);
    #   - TELEPORTE (saltou para longe sem ter andado normalmente);
    #   - morte/respawn (state == "dead" ou energia voltou a 100).
    def SetStatus(self, x: int, y: int, dir: str, state: str, score: int, energy: int):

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
        
    # As 4 vizinhas (sem diagonal) de "pos". São exatamente as casas
    # afetadas por "breeze" (poço) e "flash" (teleporte).
    # ATENÇÃO: não filtra os limites do mapa (pode devolver x=-1, y=34...).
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
    # Nenhum sensor do jogo usa diagonais: esta função é pouco útil
    # para inferência (breeze/flash são só nas 4 vizinhas).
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

    # Casa "steps" posições à frente na direção atual. Útil para
    # converter "enemy#N" em coordenada: NextPositionAhead(N).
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

    # [NOTA] NextPosition está definido DUAS vezes; em Python vale a
    # última definição (esta abaixo). O comportamento é idêntico ao de
    # NextPositionAhead(1), então pode-se apagar uma das duas.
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
        #
        # [GRUPO] Significado de cada observação e o que fazer
        # (detalhes e regras de inferência em docs/IMPLEMENTACAO.md):
        #   blocked    -> casa à frente/atrás é PAREDE; posição não mudou
        #   steps      -> inimigo a <= 2 casas (Manhattan), posição incerta
        #   breeze     -> POÇO numa das 4 vizinhas (-1000 se cair!)
        #   flash      -> TELEPORTE numa das 4 vizinhas
        #   blueLight  -> TESOURO aqui (ouro +1000 / anel +500) -> pegar
        #   redLight   -> POWER-UP aqui (+10/+20/+50 energia)   -> pegar
        #   greenLight -> veneno (não aparece nos mapas do trabalho)
        #   weakLight  -> indefinido (não aparece nos mapas)    -> ignorar
        #   damage     -> levamos tiro (chega fora do ciclo, via "d")
        #   hit        -> nosso tiro acertou (chega fora do ciclo, via "h")
        #   enemy#N    -> inimigo em linha reta À FRENTE a N casas (N<=10)
        #
        # ATENÇÃO: quando há observações, o Bot NÃO chama
        # GetObservationsClean() antes. As observações de sensores do
        # ciclo (breeze, flash, luzes...) devem ser zeradas aqui no
        # início, MAS damage/hit chegam sozinhos (lista de 1 item) e não
        # podem apagar as observações do ciclo atual.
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
            
            elif s.startswith("enemy#"):
                # O enunciado avisa que pode vir escrito "eneny#xx" (typo
                # do servidor). Conferir no log se aparece; se sim, tratar
                # os dois prefixos.
                # [NOTA] "steps" aqui é variável LOCAL e se perde ao sair
                # da função: guardar em self (ex.: self.enemy_distance).
                try:
                    steps = int(s.replace("enemy#", ""))
                except:
                    pass


    # <summary>
    # No observations received
    # </summary>
    def GetObservationsClean(self):
    
        # IMPLEMENTAR
        # como "apagar/esquecer" as observacoes?
        # devemos apagar as atuais para poder receber novas
        # se nao apagarmos, as novas se misturam com as anteriores
        pass
    

    # <summary>
    # Get Decision
    # </summary>
    # <returns>command string to new decision</returns>
    def GetDecision(self) -> str:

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
        
        # [GRUPO] Estratégia escolhida (docs/IMPLEMENTACAO.md):
        #   Máquina de estados com prioridades:
        #     1 PEGAR  (luz na casa)      2 ATACAR (enemy#N à frente)
        #     3 FUGIR  (damage/energia baixa)  4 CAÇAR (steps)
        #     5 RECUPERAR (power-up conhecido) 6 COLETAR (tesouro conhecido)
        #     7 EXPLORAR (BFS até fronteira segura) 8 ARRISCAR (menor risco)
        #   + A* sobre (x, y, direção) na knowledge base para navegar.
        # Nunca retornar "pegar_*" sem luz (-5) nem "atacar" sem alvo (-10).
        # Retornar "" = não agir neste ciclo.

        # Exemplo de decisão aleatória:
        n = random.randint(0,7)

        if n == 0:
            return "virar_direita"
        elif n == 1:
            return "virar_esquerda"
        elif n == 2:
            return "andar"
        elif n == 3:
            return "atacar"
        elif n == 4:
            return "pegar_ouro"
        elif n == 5:
            return "pegar_anel"
        elif n == 6:
            return "pegar_powerup"
        elif n == 7:
            return "andar_re"

        return ""

