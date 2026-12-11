# Caminhada no Vale · Intel RealSense D455f

Jogo de reabilitação controlado pelo corpo. Uma câmera **Intel RealSense D455f** acompanha **quatro marcadores refletivos** colados no paciente e transforma a marcha no lugar, o deslocamento da pelve, o joelho alto e o mini-agachamento em ações do jogo, feito em HTML, CSS e JavaScript.

---

## Sumário

1. [Visão geral](#visão-geral)
2. [Marcadores](#marcadores)
3. [Posição da câmera](#posição-da-câmera)
4. [Instalação](#instalação)
5. [Como executar](#como-executar)
6. [Como jogar](#como-jogar)
7. [Como a detecção funciona](#como-a-detecção-funciona)
8. [Ajustes](#ajustes)
9. [Protocolo de comunicação](#protocolo-de-comunicação)
10. [Estrutura do projeto](#estrutura-do-projeto)
11. [Testes](#testes)
12. [Solução de problemas](#solução-de-problemas)
13. [Limitações conhecidas](#limitações-conhecidas)

---

## Visão geral

```
┌──────────────┐  USB 3  ┌──────────────────────┐  WebSocket (JSON)  ┌──────────────┐
│ D455f        │ ──────► │ ponte.py             │ ─────────────────► │ web/jogo.html│
│ infravermelho│         │ marcadores, calibra- │ ws://localhost:8765│ (navegador)  │
│ + profundid. │         │ ção e movimentos     │ ◄───── "calibrate" └──────────────┘
└──────────────┘         └──────────────────────┘
```

| Item | Descrição |
|---|---|
| Sensor | Intel RealSense D455f: infravermelho + profundidade, 848×480 a 30 FPS |
| Referências no corpo | 4 fitas refletivas 3M Scotchlite: metatarsos e EIAS, uma de cada lado |
| Movimentos | repouso, marcha leve, marcha ativa, deslocamento lateral da pelve, joelho alto, mini-agachamento |
| Jogo | HTML + CSS + JavaScript puro (sem frameworks, sem build) |
| Sem câmera | `--simular` (paciente simulado) ou teclado |

O navegador não acessa a RealSense diretamente: o script Python faz a ponte entre a câmera e a página.

## Marcadores

| Marcador | Onde colar |
|---|---|
| `pe_esq`, `pe_dir` | Dorso do pé, sobre os metatarsos (meio do peito do pé), um em cada pé |
| `eias_esq`, `eias_dir` | Sobre a espinha ilíaca anterossuperior (EIAS) de cada lado; palpe a proeminência óssea na frente da pelve |

- Use quadrados de **3 a 5 cm** de fita 3M Scotchlite, com a face refletiva **voltada para a câmera**.
- Cole sobre a pele ou sobre roupa justa e calçado firme, para a fita não balançar nem dobrar.
- Os marcadores devem ser os **únicos objetos refletivos** na cena. Faixas refletivas de tênis e roupas esportivas, relógios, óculos, fivelas e peças metálicas da esteira podem aparecer como marcadores extras: cubra-os ou tire-os do enquadramento.

A fita devolve a luz infravermelha do projetor da própria câmera e aparece como uma mancha saturada na imagem infravermelha. Por isso não é preciso nenhuma iluminação extra, e o projetor da câmera fica sempre ligado.

## Posição da câmera

- De frente para o paciente, a **1,5–2,5 m**, a cerca de **0,8 m de altura**, levemente inclinada para baixo.
- Os quatro marcadores precisam aparecer ao mesmo tempo, dos pés à pelve. Teste com `python ponte.py --debug`: a calibração só avança quando os 4 são vistos.
- Fixe a câmera num tripé estável. Ela não precisa estar nivelada: o sistema de coordenadas do paciente é calculado pelos próprios marcadores.

## Instalação

```bash
python -m venv .venv
.venv\Scripts\activate           # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Requisitos: Python 3.10 ou superior, porta e cabo **USB 3**, navegador moderno. Se o `pyrealsense2` não reconhecer a câmera, instale o SDK da Intel RealSense e teste no `realsense-viewer`.

## Como executar

1. Cole os marcadores e posicione a câmera.
2. Inicie a ponte:
   ```bash
   python ponte.py
   ```
3. Abra `web/jogo.html` no navegador. O indicador fica verde: **Câmera D455f conectada**.
4. **Calibre.** O paciente fica em pé, parado, na posição neutra, com os pés afastados na largura do quadril, por cerca de 1,5 s. O jogo mostra o progresso e, se algo impedir a calibração, o motivo.
5. Jogue. Se o paciente mudar de lugar, clique em **Calibrar posição**.

| Opção | Para quê |
|---|---|
| `--simular` | Sem câmera: um paciente simulado repete um roteiro de 24 s (marcha, pelve para os lados, joelho alto e agachamento) |
| `--debug` | Mostra no terminal, duas vezes por segundo, a pelve, a altura de cada pé, a cadência, os comandos e os marcadores perdidos |
| `--gravar sessao.bag` | Grava infravermelho e profundidade num arquivo `.bag` |
| `--bag sessao.bag` | Reproduz uma gravação, para ajustar a detecção sem o paciente |

## Como jogar

Caminhada tranquila por uma trilha no campo. Não há vidas nem "fim de jogo": a sessão segue no ritmo do paciente.

| Movimento | Medido por | Ação no jogo |
|---|---|---|
| Ficar parado | sem passos há 2,5 s | O personagem descansa (sem penalidade) |
| Marcha no lugar lenta | menos de 1,4 passo/s | Caminhada calma |
| Marcha no lugar rápida | 1,4 passo/s ou mais | Caminhada mais rápida |
| Deslocar a pelve para um lado | ponto médio das EIAS, mais de 6 cm | Troca de faixa, para pegar estrelas |
| Levantar bem o joelho | um metatarso sobe mais de 12 cm | Passa sobre troncos |
| Mini-agachamento | ponto médio das EIAS desce mais de 7 cm | Passa sob galhos |

Ao superar um obstáculo, aparece um incentivo; ao errar, apenas "Quase!". O painel lateral mostra o estado, a cadência, quais marcadores a câmera está vendo, o deslocamento da pelve e a altura de cada pé.

**Ajustes da sessão** (lembrados no navegador): **Obstáculos** liga ou desliga troncos e galhos; **Ritmo** escolhe *Calmo* (70% da velocidade) ou *Normal*.

**Teclado** (quando a ponte não está conectada): ← → trocam de faixa, espaço ou ↑ eleva, ↓ (segurar) abaixa, 1 / 2 / 3 escolhem repouso / leve / ativo.

## Como a detecção funciona

Cada fase está em uma parte de `deteccao.py`:

1. **Marcadores.** Na imagem infravermelha, pixels acima de `LIMIAR_IR` formam manchas; manchas com área fora de `AREA_MIN`–`AREA_MAX` são descartadas. A fita costuma saturar o sensor e ficar sem profundidade, então a distância é a mediana da profundidade logo em volta da mancha, onde está a pele ou o tecido. Com a distância, cada mancha vira um ponto 3D.
2. **Calibração.** Com exatamente 4 pontos, os 2 mais baixos são os pés e, em cada par, o lado vem da posição na imagem. Depois de 45 quadros (~1,5 s), a postura de repouso é a mediana de cada marcador. A calibração é recusada se o paciente se mexeu ou se a geometria não confere (largura da pelve, distância entre pés e pelve). Os marcadores definem os eixos do paciente: **lateral** pela média das linhas pé–pé e EIAS–EIAS, **cima** dos pés para a pelve e **frente** em direção à câmera. Assim não é preciso detectar o chão nem nivelar a câmera.
3. **Seguimento.** Com os 4 marcadores à vista, cada um é nomeado pela geometria, o que resiste a movimentos bruscos. Se algum falta ou sobra, cada marcador fica com o ponto mais próximo da sua última posição (até 25 cm), e reflexos estranhos são ignorados. Um marcador sumido por mais de 0,5 s volta à posição de repouso, para não disparar ações com uma medida velha, e o jogo avisa qual está faltando.
4. **Movimentos.** Um passo conta quando o metatarso sobe mais de 3 cm e volta abaixo de 1,5 cm. A cadência vem dos passos dos últimos 2,5 s. A faixa usa o deslocamento lateral da pelve com histerese (entra a 6 cm, volta ao centro abaixo de 3,5 cm). Elevar é um pulso de 0,7 s; abaixar dura enquanto a pelve estiver baixa e tem prioridade sobre elevar.

## Ajustes

Os limites ficam no topo de `deteccao.py`. São pontos de partida: ajuste com pacientes reais, usando `--debug`.

| Sintoma | Ajuste |
|---|---|
| Marcador não é encontrado | Diminua `LIMIAR_IR` ou use um pedaço de fita maior |
| Aparecem reflexos a mais | Aumente `LIMIAR_IR` ou `AREA_MIN`; retire objetos refletivos |
| Passos pequenos não contam | Diminua `PASSO_SOBE` e `PASSO_DESCE` |
| Marcha lida como "leve" demais | Diminua `CAD_ATIVA` |
| Troca de faixa com o balanço da marcha | Aumente `FAIXA_ENTRA` |
| Troca de faixa difícil | Diminua `FAIXA_ENTRA` (e `FAIXA_SAI`) |
| Joelho alto não é detectado | Diminua `JOELHO_ALTO` |
| Agacha sem querer / não agacha | Aumente / diminua `AGACHAR` |
| Calibração recusa por movimento | Aumente `TOLERANCIA_PARADO` |

## Protocolo de comunicação

**Ponte → jogo**, ~30 mensagens JSON por segundo. Durante a calibração:

```json
{"fase": "calibrando", "progresso": 0.4, "aviso": "3 de 4 marcadores visíveis"}
```

Depois:

```json
{
  "fase": "jogo",
  "state": "gentle", "lane": 0, "jump": false, "crouch": false,
  "dx": 0.012, "dy": -0.004, "dz": 0.002,
  "cadencia": 1.2,
  "passos": {"esq": 12, "dir": 11},
  "pes": {"esq": {"lateral": 0.01, "altura": 0.05, "frente": 0.02},
          "dir": {"lateral": 0.0, "altura": 0.0, "frente": 0.0}},
  "pelve": {"obliquidade": 1.5, "rotacao": -0.8},
  "visiveis": {"pe_esq": true, "pe_dir": true, "eias_esq": true, "eias_dir": true}
}
```

| Campo | Descrição |
|---|---|
| `state` | `idle`, `gentle` ou `active`, pela cadência |
| `lane` | `-1` esquerda, `0` centro, `1` direita do paciente |
| `jump` / `crouch` | Elevar (pulso de 0,7 s) / abaixar (enquanto agachado) |
| `dx`, `dy`, `dz` | Deslocamento da pelve (ponto médio das EIAS) em metros: lateral (+ direita), vertical (+ cima) e para a frente (+ em direção à câmera) |
| `cadencia` | Passos por segundo nos últimos 2,5 s |
| `passos` | Passos de cada pé desde a calibração |
| `pes` | Deslocamento de cada metatarso em relação ao repouso, em metros |
| `pelve` | Em graus, em relação ao repouso: `obliquidade` (+ = EIAS direita mais alta) e `rotacao` (+ = EIAS direita mais à frente) |
| `visiveis` | Se cada marcador foi visto nos últimos 0,5 s |

**Jogo → ponte:** a string `"calibrate"` reinicia a calibração.

## Estrutura do projeto

```
d455f-Game/
├── ponte.py          # Ponte: linha de comando e servidor WebSocket
├── deteccao.py       # Marcadores, calibração, seguimento e movimentos (sem hardware)
├── camera.py         # Leitura da D455f (infravermelho + profundidade) e gravação .bag
├── simulador.py      # Câmera simulada (--simular e testes)
├── tests/            # Testes da detecção (pytest)
├── web/
│   ├── jogo.html     # Jogo e painel lateral
│   └── src/          # CSS e JavaScript
├── requirements.txt
└── requirements-dev.txt
```

## Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Os testes usam a câmera simulada, que desenha as fitas saturadas e sem profundidade, como na câmera real. Eles cobrem cada fase: encontrar os marcadores, calibração (progresso, marcador faltando, reflexo a mais, paciente se mexendo, recalibrar), seguimento (marcador escondido e recuperado, reflexo estranho) e movimentos (altura de cada pé, joelho alto, agachamento, faixas, obliquidade da pelve, cadência e mensagem JSON válida).

## Solução de problemas

| Problema | Causa provável e solução |
|---|---|
| `No device connected` | Verifique o cabo e a porta USB 3; teste no `realsense-viewer` |
| Jogo mostra "Modo simulação (teclado)" | A ponte não está rodando ou a porta 8765 está ocupada |
| Calibração parada em "3 de 4 marcadores visíveis" | Um marcador está fora do enquadramento, virado ou coberto pela roupa ou pela mão |
| "N reflexos: retire outros objetos refletivos" | Há algo refletivo além das fitas na cena (veja [Marcadores](#marcadores)) |
| "Fique parado durante a calibração" | O paciente se mexeu nos ~1,5 s de calibração |
| "Confira a posição dos marcadores" | As fitas não estão nos pés e nas EIAS, ou a câmera está perto demais |
| "Marcador não visto" durante o jogo | Braço ou mão na frente da pelve, ou pé saindo do enquadramento |
| Faixa trocando para o lado errado | Confirme que a câmera está de frente para o paciente, e não atrás |

## Limitações conhecidas

- **Um paciente por vez**, de frente para a câmera e em pé.
- O eixo "cima" vem da linha pés–pelve na postura neutra. Isso dispensa detectar o chão, mas uma postura neutra muito inclinada inclina também os eixos.
- Com um marcador escondido e outro reflexo por perto, o reflexo pode ser tomado pelo marcador até ele reaparecer.
- Os limites padrão precisam de ajuste fino com pacientes reais.
- O jogo precisa rodar no mesmo computador da ponte (`localhost`).
