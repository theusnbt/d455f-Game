"""Câmera simulada: gera nuvens de pontos de uma pessoa de frente para a câmera.

Serve para testar as pontes e o jogo sem a D455f (opção --simular) e para os
testes automatizados. A geometria é simplificada (caixas), mas segue as mesmas
coordenadas da câmera real: x para a direita, y para baixo, z para a frente.

Mundo: X = direita da câmera, Y = para a frente da câmera, Z = para cima.
O paciente olha para a câmera, então o pé direito dele fica em X negativo.
"""
import time
from dataclasses import dataclass, field

import numpy as np

# Posição da câmera em cada cena (altura em m, inclinação para baixo em graus,
# distância até os pés em m)
CENAS = {
    "pes": dict(altura=0.50, inclinacao=35.0, distancia=1.0),
    "abdomen": dict(altura=0.75, inclinacao=12.0, distancia=1.8),
}


@dataclass
class Pose:
    """Postura do paciente em metros. Lados do ponto de vista do paciente."""

    lateral: float = 0.0                    # deslocamento do corpo todo (+ = direita do paciente)
    pe_altura: tuple = (0.0, 0.0)           # elevação de cada pé (esquerdo, direito)
    pe_frente: tuple = (0.0, 0.0)           # avanço de cada pé em direção à câmera
    agachamento: float = 0.0                # quanto o quadril desce
    quadril_lateral: float = 0.0            # deslocamento extra só do quadril
    afastamento: float = 0.12               # distância de cada pé ao centro


def _caixa(rng, n, x, y, z):
    """n pontos uniformes dentro de uma caixa: x, y, z são (mín, máx)."""
    return np.column_stack([rng.uniform(*x, n), rng.uniform(*y, n), rng.uniform(*z, n)])


def cena_mundo(pose, distancia, corpo_inteiro, rng):
    partes = [_caixa(rng, 9000, (-1.6, 1.6), (0.3, 3.5), (0.0, 0.0))]  # chão
    y0 = distancia
    for i, lado in enumerate((-1, 1)):  # esquerdo, direito do paciente
        # Visto da câmera, a direita do paciente fica em X negativo
        cx = -(pose.lateral + lado * pose.afastamento)
        elev = pose.pe_altura[i]
        yp = y0 - pose.pe_frente[i]
        partes.append(_caixa(rng, 500, (cx - 0.05, cx + 0.05), (yp - 0.13, yp + 0.13), (elev, elev + 0.08)))
        topo_perna = (0.85 - pose.agachamento) if corpo_inteiro else 0.5
        partes.append(_caixa(rng, 700, (cx - 0.05, cx + 0.05), (yp + 0.03, yp + 0.13), (elev + 0.08, topo_perna)))
    if corpo_inteiro:
        q = -(pose.lateral + pose.quadril_lateral)
        base = 0.85 - pose.agachamento
        partes.append(_caixa(rng, 2500, (q - 0.18, q + 0.18), (y0 - 0.02, y0 + 0.18), (base, base + 0.7)))
    return np.concatenate(partes)


def para_camera(pontos, altura, inclinacao, rng, ruido=0.002):
    """Converte do mundo para o sistema da câmera, recorta o campo de visão da
    D455 (~87° × 58°) e adiciona ruído proporcional à distância."""
    t = np.radians(inclinacao)
    eixo_x = np.array([1.0, 0.0, 0.0])
    eixo_z = np.array([0.0, np.cos(t), -np.sin(t)])
    eixo_y = np.cross(eixo_z, eixo_x)
    v = pontos - np.array([0.0, 0.0, altura])
    p = np.column_stack([v @ eixo_x, v @ eixo_y, v @ eixo_z])
    z = p[:, 2]
    ok = (z > 0.3) & (z < 4.0) & (np.abs(p[:, 0] / np.maximum(z, 1e-6)) < np.tan(np.radians(43.5))) \
        & (np.abs(p[:, 1] / np.maximum(z, 1e-6)) < np.tan(np.radians(29)))
    p = p[ok]
    return p + rng.normal(0, 1, p.shape) * (ruido * p[:, 2:3] ** 2)


def gerar(cena, pose, rng=None):
    """Nuvem de pontos da câmera para a cena ('pes' ou 'abdomen') e a postura dadas."""
    rng = rng or np.random.default_rng()
    c = CENAS[cena]
    mundo = cena_mundo(pose, c["distancia"], cena == "abdomen", rng)
    return para_camera(mundo, c["altura"], c["inclinacao"], rng)


def roteiro(t):
    """Sequência de demonstração (ciclo de 24 s) para --simular."""
    t = t % 24
    pose = Pose()
    if 3 <= t < 10:  # marcha no lugar, ~1,6 passo/s
        fase = np.sin(2 * np.pi * 0.8 * (t - 3))
        pose.pe_altura = (max(0.0, 0.07 * fase), max(0.0, -0.07 * fase))
    elif 10 <= t < 13:  # passo para a direita
        pose.lateral = 0.15
    elif 13 <= t < 15:  # passo para a esquerda
        pose.lateral = -0.15
    elif 15 <= t < 17:  # levantar bem o pé (joelho alto)
        pose.pe_altura = (0.16 * np.sin(np.pi * (t - 15) / 2), 0.0)
    elif 17 <= t < 20:  # pé à frente (abdômen: agachamento)
        pose.pe_frente = (0.0, 0.22)
        pose.agachamento = 0.12
    return pose


class CameraSimulada:
    """Mesma interface da Camera real: ler() devolve uma nuvem de pontos a ~30 Hz."""

    def __init__(self, cena):
        self.cena = cena
        self.inicio = time.time()
        self.rng = np.random.default_rng()
        self._proximo = time.time()
        print(f"Usando câmera SIMULADA (cena: {cena}). Roteiro de 24 s em repetição.")

    def ler(self):
        self._proximo += 1 / 30
        espera = self._proximo - time.time()
        if espera > 0:
            time.sleep(espera)
        else:
            self._proximo = time.time()
        return gerar(self.cena, roteiro(time.time() - self.inicio), self.rng)

    def parar(self):
        pass
