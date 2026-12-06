#!/usr/bin/env python

"""Bot.py: INF1771 Bot Class."""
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
# Bot.py faz a "ponte" entre o servidor e a nossa IA (GameAI.py).
# Ele já vem pronto do professor. Só devemos mexer em:
#   1. name / botcolor / host / port / thread_interval  (configuração)
#   2. semáforo de observação (dica do professor - ver docs/IMPLEMENTACAO.md)
#   3. (opcional) correção dos bugs marcados com "[BUG]" abaixo
#   4. (opcional) repassar ao GameAI o estado do jogo (Ready/Game/Gameover)
#      e o nome de quem atirou/foi atingido
#
# Fluxo de execução:
#   Program.py -> Bot() -> conecta no servidor (HandleClient, compilado)
#                       -> Timer chama timer1_Tick() a cada thread_interval
#   timer1_Tick(): pede o status do jogo ("g"); se estado == "Game",
#                  chama DoDecision()
#   DoDecision():  GameAI.GetDecision() -> envia o comando -> pede o status
#                  do jogador ("q") e as observações ("o")
#   ReceiveCommand(): roda na thread do socket e trata TUDO o que chega
#                  do servidor, chamando GameAI.SetStatus / GetObservations.
#
# ATENÇÃO (concorrência): ReceiveCommand roda na thread do socket e
# timer1_Tick numa thread do Timer. As duas tocam no mesmo GameAI.
#
# Dependências compiladas (.pyc Python 3.11 - NÃO apagar/editar):
#   Socket/HandleClient.pyc  -> socket TCP + métodos send*()
#   dto/PlayerInfo.pyc       -> enums Direction(north,east,south,west)
#                               e State(ready,game,dead,gameover)
#   dto/ScoreBoard.pyc, dto/ShotInfo.pyc, Map/Position.pyc
#############################################################

from threading import Timer
from GameAI import GameAI
import Socket.HandleClient
from Socket.HandleClient import HandleClient
from dto.PlayerInfo import PlayerInfo
from dto.ScoreBoard import ScoreBoard
import time
import datetime
import re

# <summary>
# Bot Class
# </summary>
class Bot():

    # ---------------- [GRUPO] CONFIGURAÇÃO DO BOT ----------------
    # TODO(grupo): descomentar e escolher a cor (R, G, B de 0 a 255).
    #   Sem cor definida, o servidor sorteia uma cor a cada conexão.
    #Descomente para escolher uma cor
    #botcolor = (255,0,0)  # BOT COLOR
    # TODO(grupo): trocar pelo nome do nosso bot (aparece no placar).
    name = "INF1771 Bot Example1" # BOT NAME
    # Servidor de treino oficial (enunciado 2025.2). No dia da
    # competição o endereço pode mudar: confirmar com o professor.
    host = "atari.icad.puc-rio.br" # SERVER
    port = 8888

    client = None
    gameAi = None
    timer1 = None
    
    running = True
    # Intervalo entre decisões, em segundos.
    #   0.1 = velocidade real (usar na competição)
    #   1.0 = debug: 1 comando por segundo, fácil de acompanhar no visualizador
    thread_interval = 0.1 # USE BETWEEN 0.1 and 1 (0.1 real setting, 1 debug settings and makes the bot slower)

    # [BUG] playerList é um dict, mas o tratamento de "player" (em
    # ReceiveCommand) chama self.playerList.append(...), que não existe
    # em dict. O erro é engolido pelo try/except e só aparece no console.
    # Não afeta o jogo (a lista de jogadores não é usada pela IA).
    playerList = {} #new Dictionary<long, PlayerInfo>
    shotList = [] #new List<ShotInfo>
    scoreList = [] #List<ScoreBoard>
    time = 0

    gameStatus = ""
    sscoreList = ""

    msg = []
    msgSeconds = 0
    gamestatus_interval = 0
    # [BUG] Nome inconsistente: aqui é "sayHello" (H maiúsculo), mas
    # timer1_Tick lê "self.sayhello" (minúsculo). Hoje funciona porque
    # SocketStatusChange cria "self.sayhello = 1" ao conectar, antes do
    # primeiro tick. Se essa ordem mudar, timer1_Tick levanta
    # AttributeError, a thread do Timer morre e o bot PARA de jogar.
    # Correção sugerida: usar um único nome (ex.: sayhello) nos 3 lugares.
    sayHello = 0

    # <summary>
    # Bot Constructor
    # </summary>
    def __init__(self):

        self.client = HandleClient()
        self.gameAi = GameAI()

        # duration is in seconds
        self.timer1 = Timer(self.thread_interval, self.timer1_Tick)

        self.client.append_cmd_handler(self.ReceiveCommand)
        self.client.append_chg_handler(self.SocketStatusChange)

        while(not self.client.connect(self.host, self.port)):
            print("Connection failed... Trying to connect in 5 seconds...")
            time.sleep(5)

        self.timer1.start()

    
    def convertFromString(self, c):

        p = re.split(',|]', c)

        A = int(p[0][(p[0].find('=') + 1):])
        R = int(p[1][(p[1].find('=') + 1):])
        G = int(p[2][(p[2].find('=') + 1):])
        B = int(p[3][(p[3].find('=') + 1):])

        return (R, G, B)
    
    # <summary>
    # Receive Command From TCP Client
    # </summary>
    # <param name="sender">Sender object</param>
    # <param name="args">Event arguments</param>
    #
    # [GRUPO] Protocolo recebido (cmd já vem quebrado por ";"):
    #   "o"            -> observações. cmd[1] = "breeze,flash,enemy#3"...
    #                     vazio = nenhuma observação -> GetObservationsClean()
    #                     NOTA: com observações, o GameAI NÃO recebe um
    #                     Clean antes; a limpeza deve ser feita dentro de
    #                     GetObservations (ver docs/IMPLEMENTACAO.md).
    #   "s"            -> status do jogador:
    #                     x ; y ; dir(north/east/south/west) ; state ; score ; energy
    #                     state ∈ {ready, game, dead, gameover}
    #   "g"            -> estado do jogo ; tempo (Ready / Game / Gameover)
    #   "u"            -> placar: nome#connected#score#energy[#cor] ...
    #   "h" ; nome     -> NOSSO tiro acertou "nome" -> GetObservations(["hit"])
    #   "d" ; nome     -> "nome" acertou NÓS        -> GetObservations(["damage"])
    #                     h/d chegam a qualquer momento (fora do ciclo).
    #                     O GameAI recebe só "hit"/"damage", SEM o nome.
    #   "player", "notification", "hello", "goodbye", "changename" -> só log.
    #
    # TODO(grupo) - semáforo: no fim do bloco "o", marcar que a observação
    #   chegou (ex.: self.received_observation = True). Ver docs.
    def ReceiveCommand(self, cmd):

        if len(cmd) > 0:
            try:
                    
                ######################################################        

                if cmd[0] ==  "o":
                    if len(cmd) > 1:
                    
                        if cmd[1].strip() == "":
                            self.gameAi.GetObservationsClean()

                        else:
                       
                            o = []

                            if cmd[1].find(",") > -1:
                            
                                os = cmd[1].split(',')
                                for i in range(0,len(os)):
                                    o.append(os[i])
                            
                            else:
                                o.append(cmd[1])

                            self.gameAi.GetObservations(o)
                        
                    else:
                        self.gameAi.GetObservationsClean()
                    
                ######################################################        

                elif cmd[0] ==  "s":
                    if len(cmd) > 1:
                    
                        self.gameAi.SetStatus(int(cmd[1]),
                                            int(cmd[2]),
                                            cmd[3],
                                            cmd[4],
                                            int(cmd[5]),
                                            int(cmd[6]))
                    
                ######################################################        

                elif cmd[0] == "player":
                    #lock (playerList)
                    
                    if len(cmd) == 8:
                        if int(cmd[1]) not in self.playerList:
                            self.playerList.append(int(cmd[1]), 
                                PlayerInfo(
                                    int(cmd[1]),
                                    cmd[2],
                                    int(cmd[3]),
                                    int(cmd[4]),
                                    int(cmd[5]),
                                    int(cmd[6]),
                                    self.convertFromString(cmd[7])))
                        else:
                            self.playerList[int(cmd[1])] = PlayerInfo(
                                int(cmd[1]),
                                cmd[2],
                                int(cmd[3]),
                                int(cmd[4]),
                                int(cmd[5]),
                                int(cmd[6]),
                                self.convertFromString(cmd[7]))
                    
                ######################################################        

                # "g": estado do jogo. Uma troca de estado (ex.: Gameover ->
                # Ready -> Game) indica NOVA PARTIDA.
                # TODO(grupo): avisar o GameAI aqui para zerar a knowledge
                # base (ex.: self.gameAi.OnGameStatus(cmd[1])). A memória
                # NÃO pode persistir entre partidas (regra do professor).
                elif cmd[0] == "g":
                    if len(cmd) == 3:
                        if self.gameStatus != cmd[1]:
                            self.playerList.clear()

                        if self.gameStatus != cmd[1]:
                            print("New Game Status: " + cmd[1])
                            self.client.sendRequestUserStatus()
                            self.client.sendRequestObservation()
                        elif self.time > int(cmd[2]):
                            self.client.sendRequestUserStatus()

                        self.gameStatus = cmd[1]
                        self.time = int(cmd[2])
                    
                ######################################################        

                elif cmd[0] == "u":
                    if len(cmd) > 1:
                    
                        for i in range(1, len(cmd)):
                        
                            a = cmd[i].split('#')

                            if len(a) == 4:
                                self.scoreList.append(
                                    ScoreBoard(
                                    a[0],
                                    (a[1] == "connected"),
                                    int(a[2]),
                                    int(a[3]), (0, 0, 0)))
                            
                            elif len(a) == 5:
                                self.scoreList.append(
                                    ScoreBoard(
                                    a[0],
                                    (a[1] == "connected"),
                                    int(a[2]),
                                    int(a[3]), self.convertFromString(a[4])))
                        

                        self.sscoreList = ""
                        for sb in self.scoreList:
                            self.sscoreList += sb.name + "\n"
                            self.sscoreList += ("connected" if sb.connected else "offline") + "\n"
                            self.sscoreList += str(sb.energy) + "\n"
                            self.sscoreList += str(sb.score) + "\n"
                            self.sscoreList += "---\n"
                        
                        self.scoreList.clear()
                    
                    
                ######################################################        

                elif cmd[0] == "notification":
                    if len(cmd) > 1:

                        if len(self.msg) == 0:
                            self.msgSeconds = 0
                        
                        self.msg.append(cmd[1])
                    
                ######################################################        

                elif cmd[0] == "hello":
                    if len(cmd) > 1:

                        if len(self.msg) == 0:
                            self.msgSeconds = 0

                        self.msg.append(cmd[1] + " has entered the game!")
                    
                ######################################################        

                elif cmd[0] == "goodbye":
                    if len(cmd) > 1:

                        if len(self.msg) == 0:
                            self.msgSeconds = 0

                        self.msg.append(cmd[1] + " has left the game!")
                    
                ######################################################        

                elif cmd[0] == "changename":
                    if len(cmd) > 1:
                        if len(self.msg) == 0:
                            self.msgSeconds = 0

                        self.msg.append(cmd[1] + " is now known as " + cmd[2] + ".")
                   
                    
                ######################################################        

                elif cmd[0] == "h":
                    if len(cmd) > 1:
                        o = []
                        o.append("hit")
                        self.gameAi.GetObservations(o)
                        self.msg.append("you hit " + cmd[1])                    
                    
                ######################################################        

                elif cmd[0] == "d":
                    if len(cmd) > 1:
                        o = []
                        o.append("damage")
                        self.gameAi.GetObservations(o)
                        self.msg.append(cmd[1] + " hit you")                    
                    
                ######################################################        

            except Exception as ex:
                print(ex)


    # <summary>
    # send a message to other users
    # </summary>
    # <param name="msg">message string</param>
    def sendMsg(self, msg):
        if len(msg.strip()) > 0:
            self.client.sendSay(msg)

    
    # <summary>
    # Get current game time as string
    # </summary>
    # <returns>current time as string</returns>
    def GetTime(self):
        return str(datetime.timedelta(seconds=self.time))
    

    # <summary>
    # Send decision command
    # </summary>
    #
    # [GRUPO] Strings que GameAI.GetDecision() pode retornar:
    #   "virar_direita"  -> d (vira 90° à direita)       custo -1
    #   "virar_esquerda" -> a (vira 90° à esquerda)      custo -1
    #   "andar"          -> w (frente)                   custo -1
    #   "andar_re"       -> s (ré, sem virar)            custo -1
    #   "atacar"         -> e (atira em linha reta)      custo -10
    #   "pegar_ouro" / "pegar_anel" / "pegar_powerup"
    #                    -> t (os 3 são o MESMO comando) custo -5 (+ item)
    # Qualquer outra string (ex.: "") não envia ação nenhuma: o bot só
    # pede status/observação nesse ciclo (útil como "esperar").
    def sendDecision(self, decision):
        if decision == "virar_direita":
            self.client.sendTurnRight()
        elif decision == "virar_esquerda":
            self.client.sendTurnLeft()
        elif decision == "andar":
            self.client.sendForward()
        elif decision ==  "atacar":
            self.client.sendShoot()
        elif decision ==  "pegar_ouro":
            self.client.sendGetItem()
        elif decision == "pegar_anel":
            self.client.sendGetItem()
        elif decision == "pegar_powerup":
            self.client.sendGetItem()
        elif decision ==  "andar_re":
            self.client.sendBackward()
    
    # <summary>
    # Execute some decision
    # </summary>
    #
    # TODO(grupo) - SEMÁFORO (recomendado pelo professor):
    #   Se o ciclo for rápido demais, GetDecision() roda ANTES da resposta
    #   do "o" chegar e o bot decide com observação velha (ex.: cai num
    #   poço que já estava "sentido"). Solução:
    #     - só decidir se self.received_observation == True;
    #     - após pedir observação, pôr self.received_observation = False;
    #     - ReceiveCommand("o") volta a pôr True.
    #   Também é aqui o lugar natural para o LOG em tela de cada ação
    #   (requisito do enunciado), se não for feito dentro do GameAI.
    def DoDecision(self):

        decision = self.gameAi.GetDecision()
        self.sendDecision(decision)
        self.client.sendRequestUserStatus()
        self.client.sendRequestObservation()


    #
    # [GRUPO] "Game loop": roda a cada thread_interval numa thread do Timer
    # e se reagenda no final. Se uma exceção escapar daqui, o reagendamento
    # não acontece e o bot para (sem reconectar). Fora do estado "Game",
    # imprime status/placar a cada 5 s.
    def timer1_Tick(self):

        if self.client.connected:
            if self.sayhello == 0:
                self.sayhello = 1
                self.client.sendName(self.name)
                if hasattr(self, 'botcolor'):
                    self.client.sendRGB(self.botcolor[0],self.botcolor[1],self.botcolor[2]) 
                
            
        self.msgSeconds += self.timer1.interval * 1000 # KEEP THIS AS IS - 1000 miliseconds = 1 second
        #self.gamestatus_interval += self.timer1.interval * 1000 # KEEP THIS AS IS - 1000 miliseconds = 1 second

        #if self.gamestatus_interval >= 1000:
        #    self.gamestatus_interval = 0
        #    self.client.sendRequestGameStatus()
        self.client.sendRequestGameStatus()
        
        if self.gameStatus == "Game":
            self.DoDecision()

        elif self.msgSeconds >= 5000: # 5 SECONDS

            print(self.gameStatus)
            print(self.GetTime())
            print("-----------------")
            print(self.sscoreList)

            self.client.sendRequestScoreboard()
        

        if self.msgSeconds  >= 5000: # 5 SECONDS

            if len(self.msg) > 0:

                for s in self.msg:
                    print(s)

                self.msg.clear()

            self.msgSeconds  = 0
        
        if self.running:
            self.timer1 = Timer(self.thread_interval, self.timer1_Tick)
            self.timer1.start()


    def SocketStatusChange(self):
    
        if self.client.connected:

            print("Connected")
            if self.sayHello == 0:
                self.sayhello = 1
                self.client.sendName(self.name)
                if hasattr(self, 'botcolor'):
                    self.client.sendRGB(self.botcolor[0],self.botcolor[1],self.botcolor[2]) 
            self.client.sendRequestGameStatus()
            self.client.sendRequestUserStatus()
            self.client.sendRequestObservation()

        else:
            print("Disconnected")
            # [BUG] "running" não existe como variável local/global: o
            # correto seria "self.running". Ao desconectar, isto levanta
            # NameError e o bot NÃO reconecta sozinho -> reiniciar o
            # programa. Corrigir antes da competição (Wi-Fi pode cair).
            if running:
                self.sayhello = 0
            
                print("Connecting again...")
                while(not self.client.connect(self.host, self.port)):
                    print("Connection failed... Trying to connect in 5 seconds...")
                    time.sleep(5)
