# Esteira Runner · Intel RealSense D455f

Jogo de corrida controlado pelo corpo. Uma câmera **Intel RealSense D455f**, acoplada a uma esteira, detecta se a pessoa está **andando, correndo, pulando ou agachando** e se ela se **inclina para os lados**. O jogo, feito em HTML, CSS e JavaScript, reage a esses movimentos em tempo real.

---

## Sumário

1. [Visão geral](#visão-geral)
2. [Arquitetura](#arquitetura)
3. [Requisitos](#requisitos)
4. [Instalação](#instalação)
5. [Como executar](#como-executar)
6. [Como jogar](#como-jogar)
7. [Os três eixos](#os-três-eixos)
8. [Detecção de movimentos](#detecção-de-movimentos)
9. [Configuração e calibração](#configuração-e-calibração)
10. [Protocolo de comunicação](#protocolo-de-comunicação)
11. [Estrutura do projeto](#estrutura-do-projeto)
12. [Solução de problemas](#solução-de-problemas)
13. [Limitações conhecidas](#limitações-conhecidas)
14. [Próximos passos](#próximos-passos)
15. [Licença](#licença)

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

# 2. (Opcional) Crie um ambiente virtual
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Instale as dependências
pip install pyrealsense2 numpy websockets
```

## Como executar

1. **Posicione a câmera.** Ela deve ficar fixa, voltada para o usuário, com o corpo inteiro (da cabeça aos quadris, no mínimo) no campo de visão, a 1,0 m a 3,0 m de distância.
2. **Inicie a ponte:**
   ```bash
   python ponte_d455f.py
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

**Jogo → ponte:** a string `"calibrate"` reinicia a calibração.

Qualquer cliente WebSocket pode consumir esse fluxo, então a ponte também serve para outros jogos ou aplicações.

## Estrutura do projeto

```
esteira-runner/
├── jogo.html          # Jogo, interface e painel (HTML + CSS + JS em um arquivo)
├── ponte_d455f.py     # Leitura da D455f, detecção e servidor WebSocket
└── README.md          # Esta documentação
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
