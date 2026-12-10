# Donk666

**Bot:** Donk666

**Aluno:** João Pedro de Oliveira Andrade Paiva
**Matrícula:** 2110569

INF1771 Inteligência Artificial, Trabalho Final (Desafio dos Drones, 2025.2)

Bot para o desafio final de Inteligência Artificial: um drone que explora um mapa desconhecido de 59×34, coleta tesouros, evita poços e teleportes e enfrenta os drones dos outros grupos. Ele se conecta ao servidor da disciplina pela porta 8888 usando o devkit em Python do professor.

## Técnica de IA

O bot tem três camadas, e cada uma usa uma técnica vista na disciplina:

```
observações ──► percepção ──────► decisão ──────────► execução ──► comando
(o, s, d, h)    base de           máquina de          busca BFS/A*
                conhecimento      estados com          em (x, y, direção),
                + inferência      prioridades          só por casas
                lógica            + lógica fuzzy       provadas seguras
                + probabilidade
```

### 1. Base de conhecimento e inferência lógica (`ai/knowledge_base.py`)

O bot monta um mapa 59×34 em memória durante a partida e apaga tudo quando começa uma partida nova, porque não pode guardar nada de uma partida para outra. Cada casa guarda se já foi visitada, se é parede, se está provado que não é poço/teleporte, se é poço/teleporte com certeza, o que foi sentido nela e se tem item.

As regras são as do Mundo de Wumpus:

1. a casa onde o bot está é segura;
2. sem `breeze`, nenhuma vizinha é poço; sem `flash`, nenhuma vizinha é teleporte;
3. com `breeze`/`flash`, as vizinhas que ainda não foram provadas viram risco;
4. se uma casa com brisa só tem uma vizinha que ainda pode ser poço, essa vizinha é o poço (o mesmo vale para flash). Isso se repete até não descobrir mais nada;
5. andou, veio `blocked` e não saiu do lugar: a casa da frente é parede. Se tinha `steps` junto, não marca, porque pode ter sido um inimigo no caminho;
6. andou uma casa e apareceu longe (mais de 2 casas): a casa era teleporte;
7. morreu andando sem ter levado tiro: a casa onde morreu é poço;
8. `blueLight`/`redLight` marcam tesouro/power-up. Se a luz sumiu, o item foi pego. Se voltou, os itens reaparecem;
9. `enemy#N` dá a posição estimada do inimigo (N casas à frente), que vale por alguns segundos.

### 2. Risco probabilístico (`ai/risco.py`)

Quando não sobra nenhuma casa provada segura, o bot precisa arriscar. A chance de poço de cada casa da fronteira é calculada como no Wumpus probabilístico do AIMA. Cada brisa exige pelo menos um poço entre as vizinhas possíveis. Para cada grupo de casas ligadas por brisas, o código enumera todas as combinações de poço/sem poço que explicam as brisas e pesa cada uma pela densidade de poços no mapa (cerca de 2%). Com duas brisas que dividem uma casa, por exemplo, essa casa fica com 93% e as outras com 5,5%. A conta simples daria 33% para todas.

### 3. Máquina de estados (`ai/fsm.py`)

A cada ciclo os estados são testados nesta ordem, e o primeiro que se aplica decide:

| # | Estado | Quando | O que faz |
|---|---|---|---|
| 1 | PEGAR | luz azul, ou luz vermelha com energia < 100 | pega o item |
| 2 | ATACAR | `enemy#N` na frente e agressividade ≥ 0,30 | atira |
| 3 | FUGIR | levou tiro sem ver quem foi, ou agressividade baixa com inimigo perto | sai de lado (perpendicular à linha de tiro); se apanhar de novo, foge no outro eixo |
| 4 | CAÇAR | `steps` e agressividade ≥ 0,55 | vira para onde viu o inimigo por último, ou gira procurando (até 3 vezes) |
| 5 | RECUPERAR | energia < 70 e power-up conhecido | vai até ele |
| 6 | COLETAR | tesouro conhecido | vai até ele |
| 7 | EXPLORAR | existe casa segura não visitada | vai até a mais perto |
| 8 | RONDA | nada para explorar | volta onde já pegou item para ver se reapareceu (a espera dobra a cada tentativa sem sucesso; desiste se os itens claramente não voltam) |
| 9 | ARRISCAR | nada seguro | entra na casa de menor risco, se a chance de poço for ≤ 34% e faltarem pelo menos 45 s de partida; prefere risco de teleporte a risco de poço |
| — | ESPERAR | nada se aplica | não faz nada (custo 0) |

Tem também um anti-loop: se o bot ficar rodando nas mesmas poucas casas, o alvo atual é ignorado por um tempo.

### 4. Lógica fuzzy para lutar ou fugir (`ai/fuzzy.py`)

A agressividade (0 a 1) que a máquina de estados usa vem de um sistema fuzzy com quatro entradas: energia (baixa/média/alta), distância do inimigo (perto/médio/longe), tempo desde o último tiro levado e quantas vezes já acertamos o alvo. São 9 regras (ex.: "energia alta e inimigo perto, então alta"; "pouca energia e apanhando, então baixa"; "alvo quase morto, então alta"). O resultado sai por Sugeno de ordem zero (média ponderada das saídas das regras). Na prática, com o inimigo na frente o bot troca tiro até uns 30 de energia, e continua com menos que isso se o alvo já estiver quase morto.

### 5. Busca (`ai/pathfinding.py`)

O estado da busca é `(x, y, direção)`, porque virar custa o mesmo que andar (−1). As ações são andar, andar de ré, virar à esquerda e virar à direita, todas com custo 1. Para explorar, usamos BFS até a casa segura não visitada mais perto. Para ir a um ponto específico, A* com heurística de Manhattan + 1 quando o alvo não está na linha da frente/trás (é admissível). Só se passa por casa provada sem poço e sem teleporte. O caminho é recalculado a cada ciclo.

### Outros detalhes

- **Semáforo de observação:** o bot só decide depois que a observação pedida chega, para não agir com informação velha.
- **Reação no combate:** quando aparece um inimigo na mira, o bot decide na hora em vez de esperar o próximo tick, respeitando um mínimo de 0,05 s entre decisões.
- **Reconexão:** o cliente do devkit não percebe quando o servidor cai. Se o bot ficar mais de 5 s sem receber nada, ele cria um cliente novo e reconecta.

## Como rodar

Precisa do **Python 3.11** (os `.pyc` do devkit só carregam nessa versão). Não há dependências externas.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
cd py3.11.9
python Program.py
```

No Windows: `py -3.11 -m venv .venv`, `.venv\Scripts\activate`, e depois `run.bat` dentro de `py3.11.9`. No macOS/Linux também tem o `run.sh`.

Configuração em `py3.11.9/Bot.py` (nome `Donk666`, cor branca) e em `py3.11.9/ai/config.py` (limiares). Dá para trocar algumas coisas sem mexer no código:

| Variável | Padrão | Para quê |
|---|---|---|
| `BOT_HOST` | `atari.icad.puc-rio.br` | endereço do servidor |
| `BOT_PORT` | `8888` | porta |
| `BOT_INTERVAL` | `0.1` | segundos entre decisões |
| `BOT_LOG` | `1` | 0 = só eventos, 1 = uma linha por decisão, 2 = debug |
| `BOT_DURACAO` | `300` | duração da partida (usada para decidir se vale arriscar) |

## Log

Cada decisão vira uma linha (trechos de uma partida no servidor de treino):

```
[04:45] (48,18) E en=100 pt=    +0 | blueLight | pegar_ouro | PEGAR: tesouro aqui
[04:45] (48,18) E en=100 pt=  +495 | - | andar | EXPLORAR: explorar (49, 18)
[01:17] (58,33) N en=100 pt= +5272 | enemy#5 | atacar | ATACAR: inimigo a 5 na frente (agressividade 0.90)
```

Os campos são: tempo da partida, posição, direção, energia e pontos antes da ação, observações do ciclo, ação enviada e o estado com o motivo. Linhas com `!!` são eventos (nova partida, poço/teleporte descoberto, tiro levado, acerto, item que reapareceu, morte). No fim de cada partida o bot imprime o mapa que montou:

```
# parede  P poço  T teleporte  p/t talvez  $ tesouro  + power-up  : visitada  . segura
```

## Resultados

No servidor de treino, com outros bots conectados, foram 5 partidas completas de 5 minutos: média de cerca de +9800 pontos, nenhuma morte, 3 inimigos abatidos e só 5 tiros levados no total. O bot explora quase o mapa inteiro em uma partida (cerca de 1700 das 2006 casas).

## Limitações

- O combate depende de ver o inimigo na linha de tiro. Se alguém atira de longe, pela lateral, o bot só consegue fugir.
- As probabilidades de poço partem de uma densidade fixa (2%). Num mapa com muito mais poços, o risco é subestimado.
- A ronda de itens não sabe o tempo exato de reaparecimento; ela vai aprendendo pela espera crescente.
- Se a conexão cair no meio da partida, ao reconectar o bot zera a memória do mapa.
