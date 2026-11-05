# Esteira Runner · Intel RealSense D455f

Jogo de corrida controlado pelo corpo. Uma câmera **Intel RealSense D455f**, acoplada a uma esteira, detecta se a pessoa está **andando, correndo, pulando ou agachando** e se ela se **inclina para os lados**. O jogo, feito em HTML, CSS e JavaScript, reage a esses movimentos em tempo real.

---

## Sumário

1. [Visão geral](#visão-geral)
2. [Versões da ponte: pés e abdômen](#versões-da-ponte-pés-e-abdômen)
3. [Arquitetura](#arquitetura)
4. [Requisitos](#requisitos)
5. [Instalação](#instalação)
6. [Como executar](#como-executar)
7. [Como jogar](#como-jogar)
8. [Os três eixos](#os-três-eixos)
9. [Detecção de movimentos](#detecção-de-movimentos)
10. [Configuração e calibração](#configuração-e-calibração)
11. [Protocolo de comunicação](#protocolo-de-comunicação)
12. [Estrutura do projeto](#estrutura-do-projeto)
13. [Solução de problemas](#solução-de-problemas)
14. [Limitações conhecidas](#limitações-conhecidas)
15. [Próximos passos](#próximos-passos)
16. [Licença](#licença)

---

## Visão geral

| Item | Descrição |
|---|---|
| Sensor | Intel RealSense D455f (stream de profundidade 640×480 @ 30 FPS) |
| Movimentos reconhecidos | parado, andar, correr, pular, agachar, deslocamento lateral |
| Interface do jogo | HTML + CSS + JavaScript puro (sem frameworks, sem build) |
| Comunicação | WebSocket local (`ws://localhost:8765`) |
| Modo de teste | Teclado, quando a câmera não está conectada |

A câmera fica **fixa na esteira**, então o IMU embutido (acelerômetro e giroscópio) mediria só a vibração da esteira, não o corpo do usuário. Por isso o projeto usa o **mapa de profundidade** para localizar o corpo e acompanhar sua posição nos três eixos.

## Versões da ponte: pés e abdômen

O jogo é o mesmo nas duas versões. Muda só a ponte, ou seja, **qual parte do corpo a câmera observa**. As duas falam o mesmo protocolo da ponte original, e o jogo adapta os avisos (por exemplo, "↑ Levante bem o pé" em vez de "↑ Eleve o corpo") pelo campo `modo` da mensagem.

| | **Pés** (`ponte_pes.py`) | **Abdômen para baixo** (`ponte_abdomen.py`) |
|---|---|---|
| Status | **Versão principal e oficial** | **Apenas para testes** |
| Posição da câmera | Tripé baixo (40–60 cm), a ~1 m dos pés, inclinada 30–45° para baixo | Altura do quadril (70–80 cm), a 1,5–2,5 m, quase horizontal |
| Paciente | Sentado ou em pé | Em pé, pés afastados na largura do quadril |
| Caminhar (leve / ativo) | Marcha no lugar: levantar os pés alternadamente | Marcha no lugar |
| Trocar de faixa | Deslocar os pés para o lado | Deslocar o quadril para o lado |
| Elevar (passa sobre troncos) | Levantar bem um pé (> 10 cm) | Levantar o joelho (pé > 12 cm) |
| Abaixar (passa sob galhos) | Levar um pé à frente (> 15 cm) | Mini-agachamento (quadril desce > 7 cm) |
| O que a câmera usa | Só pés e canelas (até 45 cm do chão) | Só o que está abaixo de 1,10 m: tronco e rosto ficam de fora |

A ponte antiga, que acompanha o tronco (`ponte_d455f.py`), continua no projeto para pacientes que não movem as pernas.

### Como as versões novas detectam o movimento

1. **Chão.** Nos primeiros quadros, a ponte encontra o plano do chão (RANSAC) e, com ele, a altura e a inclinação da câmera. Planos inclinados, como paredes, são descartados.
2. **Ruído do chão.** Na calibração, mede o ruído da profundidade perto dos pés e só considera "acima do chão" o que passa de 4 vezes esse ruído (entre 1,5 e 4 cm).
3. **Postura neutra.** Com o paciente parado por ~1,5 s, guarda a posição de repouso de cada pé (e, no abdômen, do quadril e do vão entre as pernas).
4. **Pés.** A cada quadro, separa os pontos perto do chão em pé esquerdo e direito e mede o deslocamento lateral, o avanço e a **elevação da sola** de cada um.
5. **Passos.** Um passo conta quando o pé sobe mais de 3,5 cm e volta abaixo de 2 cm. A **cadência** (passos/s) define o estado: sem passos é repouso; abaixo de 1,4 passo/s, leve; acima, ativo.

Os limites ficam no topo de cada arquivo (`LEVANTAR_ALTO`, `FRENTE_M`, `LANE_M`, `CAD_ATIVA`…) e devem ser ajustados com pacientes reais.

### Executar

```bash
python ponte_pes.py                 # versão oficial, com a câmera
python ponte_abdomen.py             # versão de teste, com a câmera
```

Opções das duas versões:

| Opção | Para quê |
|---|---|
| `--simular` | Sem câmera: um paciente simulado repete um roteiro de 24 s (marcha, passos laterais, pé alto, pé à frente ou agachamento). Serve para testar o jogo. |
| `--debug` | Mostra no terminal, duas vezes por segundo, a altura de cada pé, os passos, a cadência e os comandos |
| `--gravar sessao.bag` | Grava a profundidade da câmera num arquivo `.bag` |
| `--bag sessao.bag` | Reproduz uma gravação em vez de usar a câmera, para ajustar a detecção sem ninguém na frente da câmera |

### Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes usam a câmera simulada (`simulador.py`) e verificam o chão, a altura de cada pé, as trocas de faixa, elevar, abaixar, a contagem de passos e se toda mensagem é um JSON válido.

## Arquitetura

```
┌──────────────┐   USB 3   ┌──────────────────┐  WebSocket (JSON)  ┌──────────────┐
│  D455f       │ ────────► │ ponte_d455f.py   │ ─────────────────► │  jogo.html   │
│ (profundidade)│          │ detecção de      │  ws://localhost:   │  (navegador) │
└──────────────┘           │ movimentos       │       8765         └──────────────┘
                           └──────────────────┘
```

1. O script Python lê os frames de profundidade, isola o corpo e calcula posição, altura e cadência.
2. Ele classifica o movimento e envia o estado em JSON, cerca de 30 vezes por segundo.
3. O jogo recebe o JSON, move o personagem e mostra os valores dos eixos no painel lateral.

O navegador não acessa a RealSense diretamente. Por isso o script Python faz a ponte entre a câmera e a página.

## Requisitos

**Hardware**
- Intel RealSense D455f
- Porta **USB 3.x** e cabo compatível (USB 2 reduz a taxa de quadros ou impede o stream)
- Esteira com suporte para fixar a câmera de forma estável, em frente ou atrás do usuário

**Software**
- Python 3.8 ou superior
- Navegador moderno (Chrome, Edge, Firefox)
- Bibliotecas Python: `pyrealsense2`, `numpy`, `websockets`
- Drivers/SDK da Intel RealSense, se o `pyrealsense2` não reconhecer a câmera (veja [Solução de problemas](#solução-de-problemas))

## Instalação

```bash
# 1. Clone ou copie a pasta do projeto
cd esteira-runner

# 2. Crie e ative um ambiente virtual
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Instale as dependências
pip install -r requirements.txt
```

## Como executar

1. **Posicione a câmera.** Ela deve ficar fixa, voltada para o usuário, com o corpo inteiro (da cabeça aos quadris, no mínimo) no campo de visão, a 1,0 m a 3,0 m de distância.
2. **Inicie a ponte** (veja [Versões da ponte](#versões-da-ponte-pés-e-abdômen)):
   ```bash
   python ponte_pes.py
   ```
   O terminal mostrará `Ponte ativa em ws://localhost:8765`.
3. **Calibre.** Suba na esteira, fique em pé, parado e na posição neutra, e aguarde cerca de 1,5 s até aparecer `Calibrado.`
4. **Abra o jogo.** Dê dois cliques em `jogo.html`. O indicador do painel lateral ficará verde e mostrará **Câmera conectada**.
5. **Ligue a esteira** e jogue.

Se você mudar de posição, clique em **Calibrar posição** no jogo para refazer a calibração sem reiniciar o script.

## Como jogar

**Caminhada no Vale** é uma caminhada tranquila por uma trilha no campo, pensada para pacientes com dificuldade para andar ou mover partes do corpo. Não há vidas nem "fim de jogo": a sessão segue no ritmo do paciente.

| Movimento real | Ação no jogo |
|---|---|
| Parado | O personagem descansa (sem penalidade) |
| Movimento leve | Caminhada calma |
| Movimento ativo | Caminhada mais rápida |
| Inclinar o tronco para a esquerda ou direita | Troca de faixa (3 faixas) para pegar estrelas |
| Elevar o tronco, ombros ou braços | Personagem se eleva sobre troncos |
| Abaixar o corpo | Personagem passa sob galhos |

**Estrelas e desafios**

| Elemento | Como pegar ou superar |
|---|---|
| Estrelas (fileiras de 3) | Inclinar o tronco até a faixa delas |
| Tronco no chão | Elevar o corpo (aviso "↑ Eleve o corpo" antes de chegar) |
| Galho suspenso | Abaixar o corpo (aviso "↓ Abaixe o corpo" antes de chegar) |

Os obstáculos ocupam a trilha inteira, para que o exercício seja o próprio movimento. Ao superar um obstáculo, aparece uma mensagem de incentivo; ao errar, apenas um "Quase!", sem perder nada.

**Ajustes da sessão** (painel lateral, lembrados no navegador)
- **Obstáculos:** desligue para pacientes que não conseguem elevar ou abaixar o corpo; ficam só as estrelas.
- **Ritmo:** *Calmo* (70% da velocidade) ou *Normal*.

O painel mostra metros percorridos, estrelas e desafios superados, além dos eixos X, Y e Z em tempo real. **Reiniciar sessão** zera os contadores.

### Modo teclado (sem câmera)

Quando o WebSocket não conecta, o jogo usa o teclado, o que é útil para testar a interface:

| Tecla | Ação |
|---|---|
| ← → | Trocar de faixa |
| Espaço ou ↑ | Elevar |
| ↓ (segurar) | Abaixar |
| 1 / 2 / 3 | Repouso / Movimento leve / Movimento ativo |

## Os três eixos

| Eixo | Medida | Usado para |
|---|---|---|
| **X** (lateral) | Deslocamento horizontal do centro do corpo | Troca de faixa |
| **Y** (vertical) | Altura do topo da cabeça | Pular, agachar e oscilação da passada |
| **Z** (profundidade) | Distância do corpo até a câmera | Exibido no painel (posição na esteira) |

Todos os valores são calculados em **metros**, relativos à posição calibrada. O painel lateral do jogo mostra os três em tempo real, o que ajuda a ajustar os limites.

## Detecção de movimentos

A cada frame de profundidade, a ponte executa estes passos:

1. **Isolamento do corpo.** Considera só pixels entre 0,5 m e 3,5 m e mantém os que estão a menos de 0,6 m do ponto mais próximo (percentil 10 da profundidade).
2. **Medidas.** Calcula o centro lateral (X), o topo da cabeça (Y) e a mediana da profundidade (Z), convertendo pixels em metros com os parâmetros intrínsecos da câmera.
3. **Calibração.** Os primeiros 45 frames (cerca de 1,5 s) definem a posição neutra. Todas as medidas seguintes são diferenças em relação a ela.
4. **Classificação:**

| Movimento | Regra |
|---|---|
| Pular | Cabeça sobe mais de `0,10 m` em relação à calibração (pulso de 0,6 s, com intervalo de 0,3 s entre pulos) |
| Agachar | Cabeça desce mais de `0,20 m` |
| Parado | Oscilação vertical (desvio-padrão, janela de 2 s) abaixo de `0,012 m` |
| Correr | Cadência acima de `2,3` passos/s **ou** oscilação acima de `0,035 m` |
| Andar | Oscilação entre os limites de parado e correr |
| Faixa | Deslocamento lateral superior a `0,15 m` para a esquerda ou direita |

A **cadência** é estimada pelos cruzamentos de zero do sinal de altura da cabeça numa janela de 2 s. Cada passo faz a cabeça oscilar uma vez.

## Configuração e calibração

Os parâmetros ficam no topo de `ponte_d455f.py`:

```python
PORT = 8765
JUMP_M, CROUCH_M = 0.10, -0.20      # limites de altura (m)
LANE_M = 0.15                       # deslocamento lateral p/ trocar de faixa (m)
IDLE_AMP, RUN_CAD, RUN_AMP = 0.012, 2.3, 0.035
```

Os valores são **pontos de partida**. Ajuste-os conforme o usuário e a esteira:

| Sintoma | Ajuste |
|---|---|
| Pula sem querer ao correr | Aumente `JUMP_M` |
| Pulo não é detectado | Diminua `JUMP_M` |
| Agacha sem querer | Aumente (em módulo) `CROUCH_M` |
| Troca de faixa com pequenos movimentos | Aumente `LANE_M` |
| Correndo é lido como andando | Diminua `RUN_CAD` ou `RUN_AMP` |
| Andando é lido como correndo | Aumente `RUN_CAD` ou `RUN_AMP` |
| Parado é lido como andando | Aumente `IDLE_AMP` |

**Câmera atrás do usuário.** O código assume a câmera de frente para o usuário, com o eixo lateral espelhado. Se ela ficar atrás, inverta o sinal na linha que calcula `lane` (e o `-dx` enviado no JSON) em `ponte_d455f.py`.

## Protocolo de comunicação

**Ponte → jogo** (JSON, ~30 mensagens/s):

```json
{
  "state": "run",
  "lane": -1,
  "jump": false,
  "crouch": false,
  "dx": 0.05,
  "dy": -0.01,
  "dz": 0.12,
  "cadence": 2.6
}
```

| Campo | Tipo | Descrição |
|---|---|---|
| `state` | string | `idle`, `walk` ou `run` |
| `lane` | int | `-1` esquerda, `0` centro, `1` direita (do ponto de vista do usuário) |
| `jump` | bool | `true` durante o pulso de pulo (0,6 s) |
| `crouch` | bool | `true` enquanto o usuário está agachado |
| `dx`, `dy`, `dz` | float | Deslocamento em metros nos eixos X, Y e Z em relação à calibração |
| `cadence` | float | Passos por segundo estimados |

As pontes novas (pés e abdômen) usam `state` com os valores `idle`, `gentle` e `active` e acrescentam campos que o jogo ignora, mas que servem para o painel e para análise:

| Campo | Descrição |
|---|---|
| `modo` | `pes` ou `abdomen` (o jogo usa para escolher os avisos) |
| `cadencia` | Passos por segundo nos últimos 2,5 s |
| `passos` | Total de passos de cada pé desde a calibração: `{"esq": 12, "dir": 11}` |
| `pes` | Para cada pé: `dx` (lateral), `frente` (avanço) e `altura` (elevação da sola), em metros |
| `agachamento` | Só no abdômen: quanto o quadril desceu, em metros |

**Jogo → ponte:** a string `"calibrate"` reinicia a calibração.

Qualquer cliente WebSocket pode consumir esse fluxo, então a ponte também serve para outros jogos ou aplicações.

## Estrutura do projeto

```
d455f-Game/
├── ponte_pes.py         # Ponte OFICIAL: movimento dos pés
├── ponte_abdomen.py     # Ponte de TESTE: do abdômen para baixo
├── ponte_d455f.py       # Ponte original: movimento do tronco
├── nucleo_d455f.py      # Comum às pontes novas: câmera, chão, pés, passos e WebSocket
├── simulador.py         # Câmera simulada (--simular e testes)
├── tests/               # Testes da detecção (pytest)
├── web/
│   ├── jogo.html        # Jogo e painel lateral
│   └── src/             # CSS e JavaScript do jogo
├── requirements.txt     # Dependências da ponte
├── requirements-dev.txt # + dependências de teste
└── README.md
```

## Solução de problemas

| Problema | Causa provável e solução |
|---|---|
| `No device connected` ao iniciar | Verifique cabo e porta USB 3. Teste no `realsense-viewer`. Instale o SDK da Intel se necessário. |
| Jogo mostra "Sem câmera · usando teclado" | A ponte não está rodando, ou a porta 8765 está bloqueada ou em uso. Inicie `ponte_d455f.py` e recarregue a página. |
| Calibração nunca termina | Nenhum corpo foi detectado. Aproxime-se, melhore o enquadramento e fique a 1–3 m da câmera. |
| Estado oscila entre andar e correr | Aumente a diferença entre `RUN_CAD`/`RUN_AMP` e os valores típicos do usuário. |
| Corrimão ou painel da esteira confundem a detecção | Reposicione a câmera ou recorte a região de interesse (veja [Próximos passos](#próximos-passos)). |
| Faixa trocando para o lado errado | Inverta o sinal lateral (veja [Configuração](#configuração-e-calibração)). |
| Profundidade com falhas (buracos) | Evite luz solar direta e superfícies muito refletivas ou escuras na cena. |

## Limitações conhecidas

- **Uma pessoa por vez.** A detecção assume que o objeto mais próximo da câmera é o usuário.
- **Sem esqueleto.** A altura vem do topo da silhueta, não de articulações. Isso é simples e rápido, mas menos preciso que um modelo de pose.
- **Limites estimados.** Os valores padrão precisam de ajuste fino com a esteira e os usuários reais.
- **Execução local.** O jogo precisa ser aberto no mesmo computador da ponte (`localhost`). Para usar outra máquina, altere o endereço em `jogo.html` e o host em `ponte_d455f.py`.

## Próximos passos

- Recortar uma região de interesse (ROI) para ignorar corrimões e o painel da esteira
- Calibração guiada na tela, com contagem regressiva
- Usar o eixo Z para acelerar ou frear o jogo conforme a posição na esteira
- Salvar pontuações máximas e perfis de usuário
- Integrar um modelo de pose (por exemplo, MediaPipe) para detectar também os braços

## Licença

Defina aqui a licença do projeto (por exemplo, MIT). O uso do SDK e da câmera RealSense segue os termos da Intel.
