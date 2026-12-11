"""Detecção dos movimentos pelos quatro marcadores refletivos.

Marcadores (fita 3M Scotchlite), um de cada lado do corpo:
  pe_esq,   pe_dir     sobre o metatarso (dorso do pé)
  eias_esq, eias_dir   sobre a espinha ilíaca anterossuperior (EIAS)

Fases, a cada quadro da câmera:
  1. encontrar_marcadores()  manchas claras no infravermelho -> pontos 3D da câmera
  2. Detector (calibração)   com o paciente parado: dá nome a cada marcador, guarda
                             a postura de repouso e define o sistema do paciente
  3. Detector (seguimento)   dá nome aos pontos de cada quadro e segue cada marcador
  4. Detector (movimentos)   passos, faixa, elevar e abaixar -> mensagem para o jogo

Sistema do paciente (metros, relativo à postura de repouso):
  lateral  + = para a direita do paciente
  cima     + = para cima
  frente   + = em direção à câmera
"""
import collections
import math

import cv2
import numpy as np

NOMES = ("pe_esq", "pe_dir", "eias_esq", "eias_dir")

# 1. Visão dos marcadores
LIMIAR_IR = 200              # brilho mínimo (0–255) da fita na imagem infravermelha
AREA_MIN, AREA_MAX = 8, 3000  # área aceita para uma mancha (pixels)
DIST_MIN, DIST_MAX = 0.5, 4.0  # profundidade aceita (m)

# 2. Calibração
QUADROS_CALIBRACAO = 45      # ~1,5 s parado na posição neutra
TOLERANCIA_PARADO = 0.02     # desvio-padrão máximo de cada marcador na calibração (m)

# 3. Seguimento
PORTAO = 0.25                # distância máxima entre a última posição e a nova (m)
TEMPO_PERDIDO = 0.5          # s sem ver um marcador até considerá-lo perdido
SUAVIZACAO = 0.6             # peso da medida nova (0–1)

# 4. Movimentos (pontos de partida: ajuste conforme o paciente)
PASSO_SOBE = 0.03            # o pé conta como "no ar" acima desta altura...
PASSO_DESCE = 0.015          # ...e volta ao chão abaixo desta (histerese)
JANELA_CADENCIA = 2.5        # s usados para calcular a cadência
CAD_ATIVA = 1.4              # passos/s a partir dos quais o movimento é "ativo"
JOELHO_ALTO = 0.12           # pé acima disto = elevar
AGACHAR = 0.07               # pelve desce mais que isto = abaixar
FAIXA_ENTRA = 0.06           # deslocamento lateral da pelve para trocar de faixa...
FAIXA_SAI = 0.035            # ...e para voltar ao centro (histerese)
ELEVAR_DURACAO = 0.7         # s que o comando "elevar" fica ativo
ELEVAR_INTERVALO = 0.4       # s mínimos entre dois "elevar"


# ---------------------------------------------------------------- 1. marcadores

def encontrar_marcadores(quadro):
    """Devolve os pontos 3D (N, 3), no sistema da câmera (x direita, y baixo,
    z frente), das manchas claras do infravermelho."""
    mascara = (quadro.ir >= LIMIAR_IR).astype(np.uint8)
    _, _, caixas, centros = cv2.connectedComponentsWithStats(mascara, connectivity=8)
    pontos = []
    for (x, y, w, h, area), (u, v) in zip(caixas[1:], centros[1:]):
        if not AREA_MIN <= area <= AREA_MAX:
            continue
        # A fita costuma saturar o sensor e ficar sem profundidade: mede-se a
        # pele ou o tecido logo em volta dela, onde o marcador está colado.
        m = max(3, max(w, h) // 3)
        viz = quadro.z[max(0, y - m):y + h + m, max(0, x - m):x + w + m]
        viz = viz[(viz > DIST_MIN) & (viz < DIST_MAX)]
        if viz.size < 10:
            continue
        d = float(np.median(viz))
        pontos.append(((u - quadro.cx) / quadro.fx * d, (v - quadro.cy) / quadro.fy * d, d))
    return np.array(pontos, dtype=float).reshape(-1, 3)


# ---------------------------------------------------------------- 2. calibração

def identificar(pontos, altura, direita):
    """Ordena 4 pontos como NOMES pela geometria: os 2 mais baixos são os pés e,
    em cada par, o esquerdo vem primeiro. altura e direita trazem um valor por
    ponto (maior = mais alto / mais à direita do paciente)."""
    ordem = np.argsort(altura)
    par = lambda i: i[np.argsort(direita[i])]
    return pontos[np.concatenate([par(ordem[:2]), par(ordem[2:])])]


def _unitario(v):
    return v / np.linalg.norm(v)


def eixos_do_paciente(repouso):
    """Eixos (lateral, cima, frente) no sistema da câmera, a partir dos marcadores
    em repouso. Lateral: média das linhas pé–pé e EIAS–EIAS; cima: dos pés para a
    pelve. Dispensa achar o chão e funciona com qualquer inclinação da câmera."""
    pe_e, pe_d, eias_e, eias_d = repouso
    lateral = _unitario(_unitario(pe_d - pe_e) + _unitario(eias_d - eias_e))
    cima = (eias_e + eias_d - pe_e - pe_d) / 2
    cima = _unitario(cima - (cima @ lateral) * lateral)
    frente = np.cross(lateral, cima)
    if frente @ (eias_e + eias_d) > 0:  # deve apontar para a câmera (a origem)
        frente = -frente
    return np.array([lateral, cima, frente])


# ---------------------------------------------------------------- 3. seguimento

def associar(pontos, previstos):
    """Liga cada marcador ao ponto mais próximo da sua posição prevista, até
    PORTAO, sem repetir pontos. Devolve um ponto ou None para cada marcador.
    Reflexos que não estão perto de nenhum marcador são ignorados."""
    achados = [None] * len(previstos)
    if len(pontos) == 0:
        return achados
    d = np.linalg.norm(previstos[:, None] - pontos[None], axis=2)
    while True:
        i, j = np.unravel_index(np.argmin(d), d.shape)
        if d[i, j] > PORTAO:
            return achados
        achados[i] = pontos[j]
        d[i, :] = d[:, j] = np.inf


def _r(v):
    return round(float(v), 4)


# ---------------------------------------------------------------- detector

class Detector:
    """Transforma os pontos de cada quadro em mensagens para o jogo."""

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        """Recomeça a calibração (botão "Calibrar posição" do jogo)."""
        self.calibrado = False
        self._amostras = []
        self._erro = None

    def processar(self, pontos, t):
        """Recebe os pontos de um quadro e o instante (s). Devolve a mensagem."""
        if not self.calibrado:
            return self._calibrar(pontos, t)
        return self._medir(pontos, t)

    # -- calibração

    def _calibrar(self, pontos, t):
        n = len(pontos)
        if n == 4:
            # Câmera: y cresce para baixo; a direita do paciente é a esquerda da câmera
            self._amostras.append(identificar(pontos, -pontos[:, 1], -pontos[:, 0]))
            if len(self._amostras) >= QUADROS_CALIBRACAO:
                self._erro = self._concluir(np.array(self._amostras), t)
                self._amostras = []
                if self._erro is None:
                    return self._medir(pontos, t)
        if n < 4:
            aviso = f"{n} de 4 marcadores visíveis"
        elif n > 4:
            aviso = f"{n} reflexos: retire outros objetos refletivos"
        else:
            aviso = self._erro
        return {
            "fase": "calibrando",
            "progresso": round(len(self._amostras) / QUADROS_CALIBRACAO, 2),
            "aviso": aviso,
        }

    def _concluir(self, amostras, t):
        """Fecha a calibração. Devolve None, ou o motivo da falha."""
        if amostras.std(axis=0).max() > TOLERANCIA_PARADO:
            return "Fique parado durante a calibração"
        repouso = np.median(amostras, axis=0)
        pe_e, pe_d, eias_e, eias_d = repouso
        largura_pelve = np.linalg.norm(eias_d - eias_e)
        altura_pelve = np.linalg.norm((eias_e + eias_d - pe_e - pe_d) / 2)
        if not (0.12 < largura_pelve < 0.5 and altura_pelve > 0.4):
            return "Confira a posição dos marcadores"

        self._eixos = eixos_do_paciente(repouso)
        self._origem = (pe_e + pe_d) / 2
        self._repouso_camera = repouso
        self._repouso = self._no_paciente(repouso)
        self._camera = repouso.copy()          # última posição de cada marcador (câmera)
        self._corpo = self._repouso.copy()     # posição suavizada (paciente)
        self._visto = np.full(4, t)
        self._no_ar = [False, False]
        self._passos = [0, 0]
        self._instantes = collections.deque()
        self._faixa = 0
        self._elevar_ate = -math.inf
        self.calibrado = True
        return None

    def _no_paciente(self, p):
        return (p - self._origem) @ self._eixos.T

    # -- seguimento e movimentos

    def _nomear(self, pontos):
        """Com os 4 marcadores à vista, a geometria diz quem é quem mesmo em
        movimentos bruscos; com algum faltando ou sobrando, vale a proximidade."""
        if len(pontos) == 4:
            q = self._no_paciente(pontos)
            nomeados = identificar(pontos, q[:, 1], q[:, 0])
            if (np.linalg.norm(nomeados - self._camera, axis=1) < PORTAO).all():
                return list(nomeados)
        return associar(pontos, self._camera)

    def _seguir(self, pontos, t):
        for i, p in enumerate(self._nomear(pontos)):
            if p is not None:
                q = self._no_paciente(p)
                reapareceu = t - self._visto[i] > TEMPO_PERDIDO
                self._corpo[i] = q if reapareceu else SUAVIZACAO * q + (1 - SUAVIZACAO) * self._corpo[i]
                self._camera[i] = p
                self._visto[i] = t
            elif t - self._visto[i] > TEMPO_PERDIDO:
                # Perdido: volta ao repouso, para uma medida velha não disparar ações
                self._corpo[i] = self._repouso[i]
                self._camera[i] = self._repouso_camera[i]
        return t - self._visto <= TEMPO_PERDIDO

    def _cadencia(self, t, alturas):
        for i, a in enumerate(alturas):
            if not self._no_ar[i] and a > PASSO_SOBE:
                self._no_ar[i] = True
                self._passos[i] += 1
                self._instantes.append(t)
            elif self._no_ar[i] and a < PASSO_DESCE:
                self._no_ar[i] = False
        while self._instantes and t - self._instantes[0] > JANELA_CADENCIA:
            self._instantes.popleft()
        return len(self._instantes) / JANELA_CADENCIA

    def _medir(self, pontos, t):
        visiveis = self._seguir(pontos, t)
        rel = self._corpo - self._repouso
        pes, pelve = rel[:2], rel[2:].mean(axis=0)
        alturas = pes[:, 1]

        cadencia = self._cadencia(t, alturas)
        state = "idle" if cadencia == 0 else "active" if cadencia >= CAD_ATIVA else "gentle"

        if abs(pelve[0]) > FAIXA_ENTRA:
            self._faixa = 1 if pelve[0] > 0 else -1
        elif abs(pelve[0]) < FAIXA_SAI:
            self._faixa = 0

        crouch = bool(pelve[1] < -AGACHAR)
        if not crouch and alturas.max() > JOELHO_ALTO and t > self._elevar_ate + ELEVAR_INTERVALO:
            self._elevar_ate = t + ELEVAR_DURACAO

        # Inclinação da linha EIAS–EIAS em relação ao repouso (para análise)
        agora, antes = self._corpo[3] - self._corpo[2], self._repouso[3] - self._repouso[2]
        angulo = lambda eixo: math.degrees(math.atan2(agora[eixo], agora[0]) - math.atan2(antes[eixo], antes[0]))

        return {
            "fase": "jogo",
            "state": state,
            "lane": self._faixa,
            "jump": t < self._elevar_ate,
            "crouch": crouch,
            "dx": _r(pelve[0]),
            "dy": _r(pelve[1]),
            "dz": _r(pelve[2]),
            "cadencia": round(cadencia, 2),
            "passos": {"esq": self._passos[0], "dir": self._passos[1]},
            "pes": {
                lado: {"lateral": _r(p[0]), "altura": _r(p[1]), "frente": _r(p[2])}
                for lado, p in zip(("esq", "dir"), pes)
            },
            # + = lado direito mais alto / mais à frente
            "pelve": {"obliquidade": round(angulo(1), 1), "rotacao": round(angulo(2), 1)},
            "visiveis": {nome: bool(v) for nome, v in zip(NOMES, visiveis)},
        }
