"""Câmera simulada: imagens infravermelha e de profundidade de um paciente com os
quatro marcadores refletivos. Serve para testar a ponte e o jogo sem a D455f
(opção --simular) e para os testes automatizados.

Como na câmera real, a fita aparece saturada no infravermelho e sem
profundidade; em volta dela fica o corpo, à mesma distância.

Mundo: X = direita da câmera, Y = para a frente da câmera, Z = para cima.
O paciente olha para a câmera, então a direita dele fica em X negativo.
"""
import time
from dataclasses import dataclass

import numpy as np

from camera import ALTURA, FPS, LARGURA, Quadro
from deteccao import NOMES

FX = FY = 430.0                       # ~ campo de visão de 89° na horizontal
CX, CY = LARGURA / 2, ALTURA / 2
CAMERA_ALTURA = 0.85                  # m
CAMERA_INCLINACAO = 10.0              # graus para baixo
DISTANCIA = 2.0                       # da câmera até a pelve do paciente (m)
FUNDO = 3.5                           # parede atrás do paciente (m)
RAIO_FITA = 0.02                      # fita de 4 cm
RAIO_CORPO = 0.07                     # superfície do corpo em volta da fita

PE = dict(afastamento=0.11, altura=0.06, frente=0.06)  # metatarso: um pouco à frente da pelve
EIAS = dict(afastamento=0.12, altura=0.95)


@dataclass
class Pose:
    """Postura do paciente em metros. Lados do ponto de vista do paciente."""

    lateral: float = 0.0              # deslocamento do corpo todo (+ = direita do paciente)
    quadril_lateral: float = 0.0      # deslocamento extra só da pelve
    agachamento: float = 0.0          # quanto a pelve desce
    obliquidade: float = 0.0          # quanto a EIAS direita fica acima da esquerda (m)
    pe_altura: tuple = (0.0, 0.0)     # elevação de cada pé (esquerdo, direito)
    pe_frente: tuple = (0.0, 0.0)     # avanço de cada pé em direção à câmera
    ocultos: tuple = ()               # marcadores escondidos (nomes de NOMES)
    reflexos: tuple = ()              # outros objetos refletivos: (x, y, z) no mundo


def marcadores_mundo(pose):
    """Posição dos 4 marcadores no mundo, na ordem de NOMES."""
    pts = []
    for i, lado in enumerate((-1, 1)):  # esquerdo, direito
        x = -(pose.lateral + lado * PE["afastamento"])
        pts.append((x, DISTANCIA - PE["frente"] - pose.pe_frente[i], PE["altura"] + pose.pe_altura[i]))
    for lado in (-1, 1):
        x = -(pose.lateral + pose.quadril_lateral + lado * EIAS["afastamento"])
        pts.append((x, DISTANCIA, EIAS["altura"] - pose.agachamento + lado * pose.obliquidade / 2))
    return np.array(pts)


def para_camera(pontos):
    """Do mundo para o sistema da câmera: x direita, y baixo, z frente."""
    t = np.radians(CAMERA_INCLINACAO)
    eixo_x = np.array([1.0, 0.0, 0.0])
    eixo_z = np.array([0.0, np.cos(t), -np.sin(t)])
    eixo_y = np.cross(eixo_z, eixo_x)
    v = np.asarray(pontos, dtype=float).reshape(-1, 3) - (0.0, 0.0, CAMERA_ALTURA)
    return np.column_stack([v @ eixo_x, v @ eixo_y, v @ eixo_z])


def _disco(img, p, raio, valor):
    """Pinta na imagem o disco de raio (m) em volta do ponto p da câmera."""
    u, v = CX + FX * p[0] / p[2], CY + FY * p[1] / p[2]
    r = FX * raio / p[2]
    u0, u1 = max(0, int(u - r)), min(LARGURA, int(u + r) + 2)
    v0, v1 = max(0, int(v - r)), min(ALTURA, int(v + r) + 2)
    if u0 >= u1 or v0 >= v1:
        return
    vv, uu = np.ogrid[v0:v1, u0:u1]
    img[v0:v1, u0:u1][(uu - u) ** 2 + (vv - v) ** 2 <= r * r] = valor


def gerar(pose, rng=None):
    """Quadro simulado para a postura dada."""
    rng = rng or np.random.default_rng()
    ir = rng.integers(0, 90, (ALTURA, LARGURA), dtype=np.uint8)   # padrão do projetor
    z = np.full((ALTURA, LARGURA), FUNDO, dtype=np.float32)
    marc = marcadores_mundo(pose) + rng.normal(0, 0.0015, (4, 3))
    mundo = [p for p, nome in zip(marc, NOMES) if nome not in pose.ocultos] + list(pose.reflexos)
    pontos = para_camera(mundo)
    for p in pontos:
        _disco(z, p, RAIO_CORPO, p[2])
    for p in pontos:
        _disco(ir, p, RAIO_FITA, 255)
        _disco(z, p, RAIO_FITA, 0.0)   # a fita satura o sensor: sem profundidade
    return Quadro(ir, z, FX, FY, CX, CY)


def roteiro(t):
    """Sequência de demonstração (ciclo de 24 s) para --simular."""
    t = t % 24
    pose = Pose()
    if 3 <= t < 10:      # marcha no lugar, ~1,6 passo/s
        fase = np.sin(2 * np.pi * 0.8 * (t - 3))
        pose.pe_altura = (max(0.0, 0.07 * fase), max(0.0, -0.07 * fase))
    elif 10 <= t < 13:   # pelve para a direita
        pose.quadril_lateral = 0.10
    elif 13 <= t < 15:   # pelve para a esquerda
        pose.quadril_lateral = -0.10
    elif 15 <= t < 17:   # joelho alto
        pose.pe_altura = (0.16 * np.sin(np.pi * (t - 15) / 2), 0.0)
    elif 17 <= t < 20:   # mini-agachamento
        pose.agachamento = 0.10
    return pose


class CameraSimulada:
    """Mesma interface da Camera real: ler() devolve um Quadro a ~30 Hz."""

    def __init__(self):
        self.inicio = self._proximo = time.monotonic()
        self.rng = np.random.default_rng()
        print("Usando câmera SIMULADA. Roteiro de 24 s em repetição.")

    def ler(self):
        self._proximo += 1 / FPS
        espera = self._proximo - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        else:
            self._proximo = time.monotonic()
        return gerar(roteiro(time.monotonic() - self.inicio), self.rng)

    def parar(self):
        pass
