"""Testes da detecção com a câmera simulada (rodam sem a D455f)."""
import json

import numpy as np
import pytest

from deteccao import QUADROS_CALIBRACAO, Detector, encontrar_marcadores
from simulador import Pose, gerar, marcadores_mundo, para_camera

FPS = 30


class Sessao:
    """Alimenta um detector com quadros simulados, avançando o tempo a 30 Hz."""

    def __init__(self, calibrar=True, semente=0):
        self.d = Detector()
        self.rng = np.random.default_rng(semente)
        self.t = 0.0
        if calibrar:
            self.manter(Pose(), QUADROS_CALIBRACAO)
            assert self.d.calibrado, "a calibração deveria terminar com o paciente parado"

    def quadro(self, pose):
        msg = self.d.processar(encontrar_marcadores(gerar(pose, self.rng)), self.t)
        self.t += 1 / FPS
        return msg

    def manter(self, pose, quadros=20):
        for _ in range(quadros):
            msg = self.quadro(pose)
        return msg

    def marcha(self, passos_por_segundo, segundos, altura=0.07):
        for k in range(int(FPS * segundos)):
            fase = np.sin(np.pi * passos_por_segundo * k / FPS)
            msg = self.quadro(Pose(pe_altura=(max(0.0, altura * fase), max(0.0, -altura * fase))))
        return msg


@pytest.fixture
def sessao():
    return Sessao()


# ---------------------------------------------------------------- 1. marcadores

def test_encontra_os_quatro_marcadores_mesmo_sem_profundidade_na_fita():
    pontos = encontrar_marcadores(gerar(Pose(), np.random.default_rng(1)))
    reais = para_camera(marcadores_mundo(Pose()))
    assert len(pontos) == 4
    for r in reais:
        assert np.linalg.norm(pontos - r, axis=1).min() < 0.02


# ---------------------------------------------------------------- 2. calibração

def test_calibracao_mostra_progresso():
    s = Sessao(calibrar=False)
    m = s.manter(Pose(), 10)
    assert m["fase"] == "calibrando" and 0 < m["progresso"] < 1 and m["aviso"] is None


def test_calibracao_espera_os_quatro_marcadores():
    s = Sessao(calibrar=False)
    m = s.manter(Pose(ocultos=("eias_dir",)), QUADROS_CALIBRACAO + 5)
    assert not s.d.calibrado
    assert m["aviso"] == "3 de 4 marcadores visíveis"


def test_calibracao_avisa_reflexos_a_mais():
    s = Sessao(calibrar=False)
    m = s.manter(Pose(reflexos=((0.6, 2.2, 1.2),)), QUADROS_CALIBRACAO + 5)
    assert not s.d.calibrado and "reflexos" in m["aviso"]


def test_calibracao_falha_se_o_paciente_se_mexe():
    s = Sessao(calibrar=False)
    s.marcha(1.6, QUADROS_CALIBRACAO / FPS, altura=0.10)
    assert not s.d.calibrado
    assert s.quadro(Pose())["aviso"] == "Fique parado durante a calibração"


def test_recalibrar(sessao):
    sessao.d.reiniciar()
    assert sessao.quadro(Pose())["fase"] == "calibrando"
    assert sessao.manter(Pose(), QUADROS_CALIBRACAO)["fase"] == "jogo"


# ---------------------------------------------------------------- 3. seguimento

def test_parado(sessao):
    m = sessao.manter(Pose())
    assert m["state"] == "idle" and m["lane"] == 0
    assert not m["jump"] and not m["crouch"]
    assert all(m["visiveis"].values())
    assert abs(m["dx"]) < 0.01 and abs(m["dy"]) < 0.01


def test_marcador_escondido_e_avisado_e_recuperado(sessao):
    m = sessao.manter(Pose(ocultos=("pe_dir",)), 30)
    assert m["visiveis"]["pe_dir"] is False
    assert m["visiveis"]["pe_esq"] is True
    assert not m["jump"] and not m["crouch"]
    assert sessao.manter(Pose())["visiveis"]["pe_dir"] is True


def test_reflexo_estranho_e_ignorado(sessao):
    m = sessao.manter(Pose(reflexos=((0.7, 2.3, 1.4),)))
    assert m["lane"] == 0 and not m["jump"] and not m["crouch"]


# ---------------------------------------------------------------- 4. movimentos

@pytest.mark.parametrize("lado,altura", [(0, 0.06), (1, 0.06), (0, 0.13), (1, 0.13)])
def test_mede_a_altura_de_cada_pe(sessao, lado, altura):
    alturas = [0.0, 0.0]
    alturas[lado] = altura
    m = sessao.manter(Pose(pe_altura=tuple(alturas)))
    nome, outro = ("esq", "dir")[lado], ("esq", "dir")[1 - lado]
    assert m["pes"][nome]["altura"] == pytest.approx(altura, abs=0.01)
    assert abs(m["pes"][outro]["altura"]) < 0.01


def test_joelho_alto_eleva(sessao):
    assert sessao.manter(Pose(pe_altura=(0.0, 0.15)))["jump"] is True


def test_pe_pouco_levantado_nao_eleva(sessao):
    assert sessao.manter(Pose(pe_altura=(0.06, 0.0)))["jump"] is False


def test_agachamento_abaixa(sessao):
    m = sessao.manter(Pose(agachamento=0.10))
    assert m["crouch"] is True and m["jump"] is False
    assert m["dy"] == pytest.approx(-0.10, abs=0.01)


def test_mini_agachamento_nao_conta(sessao):
    assert sessao.manter(Pose(agachamento=0.03))["crouch"] is False


@pytest.mark.parametrize("pose,faixa", [
    (Pose(quadril_lateral=0.10), 1),
    (Pose(quadril_lateral=-0.10), -1),
    (Pose(lateral=0.10), 1),
])
def test_deslocar_a_pelve_troca_de_faixa(sessao, pose, faixa):
    m = sessao.manter(pose)
    assert m["lane"] == faixa and m["crouch"] is False
    assert m["dx"] == pytest.approx(0.10 * faixa, abs=0.01)


def test_faixas_alternadas_e_volta_ao_centro(sessao):
    assert sessao.manter(Pose(quadril_lateral=0.10))["lane"] == 1
    assert sessao.manter(Pose(quadril_lateral=-0.10))["lane"] == -1
    assert sessao.manter(Pose())["lane"] == 0


def test_obliquidade_da_pelve(sessao):
    # EIAS direita 4 cm acima da esquerda, que estão a 24 cm uma da outra: ~9,5°
    m = sessao.manter(Pose(obliquidade=0.04))
    assert m["pelve"]["obliquidade"] == pytest.approx(9.5, abs=1.5)
    assert m["crouch"] is False and m["lane"] == 0


def test_marcha_rapida_conta_passos_e_fica_ativa(sessao):
    m = sessao.marcha(1.6, 5)
    total = m["passos"]["esq"] + m["passos"]["dir"]
    assert 7 <= total <= 9
    assert abs(m["passos"]["esq"] - m["passos"]["dir"]) <= 1
    assert m["state"] == "active"


def test_marcha_lenta_e_leve(sessao):
    assert sessao.marcha(0.8, 5)["state"] == "gentle"


def test_mensagem_e_json_valido(sessao):
    json.dumps(sessao.manter(Pose(pe_altura=(0.05, 0.0), agachamento=0.02)))
