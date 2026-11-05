"""Testes da detecção com a câmera simulada (rodam sem a D455f)."""
import json

import numpy as np
import pytest

from nucleo_d455f import ajustar_chao
from ponte_abdomen import DetectorAbdomen
from ponte_pes import DetectorPes
from simulador import CENAS, Pose, gerar

QUADROS_CALIBRACAO = 50


class Sessao:
    """Alimenta um detector com quadros simulados, avançando o tempo a 30 Hz."""

    def __init__(self, detector, cena, semente=0):
        self.d, self.cena = detector, cena
        self.rng = np.random.default_rng(semente)
        self.t = 0.0
        for _ in range(QUADROS_CALIBRACAO):
            self.quadro(Pose())
        assert self.d.pronto, "a calibração deveria terminar com o paciente parado"

    def quadro(self, pose):
        msg = self.d.alimentar(gerar(self.cena, pose, self.rng), self.t)
        self.t += 1 / 30
        return msg

    def manter(self, pose, quadros=20):
        for _ in range(quadros):
            msg = self.quadro(pose)
        return msg


@pytest.mark.parametrize("cena", ["pes", "abdomen"])
def test_encontra_o_chao(cena):
    pontos = gerar(cena, Pose(), np.random.default_rng(1))
    chao = ajustar_chao(pontos)
    assert chao is not None
    assert chao.altura_camera == pytest.approx(CENAS[cena]["altura"], abs=0.02)
    assert chao.inclinacao_graus == pytest.approx(CENAS[cena]["inclinacao"], abs=2)


# ---------------------------------------------------------------- pés (oficial)

@pytest.fixture
def pes():
    return Sessao(DetectorPes(), "pes")


def test_pes_parado(pes):
    m = pes.manter(Pose())
    assert m["state"] == "idle" and m["lane"] == 0
    assert not m["jump"] and not m["crouch"]
    assert m["modo"] == "pes"


@pytest.mark.parametrize("lado,altura", [(0, 0.06), (1, 0.06), (0, 0.13), (1, 0.13)])
def test_pes_mede_altura_de_cada_pe(pes, lado, altura):
    alturas = [0.0, 0.0]
    alturas[lado] = altura
    m = pes.manter(Pose(pe_altura=tuple(alturas)))
    nome = ("esq", "dir")[lado]
    outro = ("esq", "dir")[1 - lado]
    assert m["pes"][nome]["altura"] == pytest.approx(altura, abs=0.015)
    assert m["pes"][outro]["altura"] < 0.01


def test_pes_levantar_alto_eleva(pes):
    assert pes.manter(Pose(pe_altura=(0.0, 0.14)))["jump"] is True


@pytest.mark.parametrize("lateral,faixa", [(0.15, 1), (-0.15, -1), (0.15, 1)])
def test_pes_passo_lateral_troca_de_faixa(pes, lateral, faixa):
    m = pes.manter(Pose(lateral=lateral))
    assert m["lane"] == faixa
    assert m["dx"] == pytest.approx(lateral, abs=0.02)


def test_pes_lados_alternados_seguidos(pes):
    """Passo para um lado e logo para o outro (caso que já falhou)."""
    assert pes.manter(Pose(lateral=0.15))["lane"] == 1
    assert pes.manter(Pose(lateral=-0.15))["lane"] == -1
    assert pes.manter(Pose())["lane"] == 0


def test_pes_pe_a_frente_abaixa_sem_elevar(pes):
    m = pes.manter(Pose(pe_frente=(0.0, 0.22)))
    assert m["crouch"] is True and m["jump"] is False


def test_pes_marcha_conta_passos_e_fica_ativa(pes):
    passos_por_segundo = 1.6
    for k in range(int(30 * 5)):
        fase = np.sin(np.pi * passos_por_segundo * k / 30)
        m = pes.quadro(Pose(pe_altura=(max(0.0, 0.07 * fase), max(0.0, -0.07 * fase))))
    total = m["passos"]["esq"] + m["passos"]["dir"]
    assert 7 <= total <= 9
    assert abs(m["passos"]["esq"] - m["passos"]["dir"]) <= 1
    assert m["state"] == "active"


def test_pes_mensagem_e_json_valido(pes):
    m = pes.manter(Pose(pe_altura=(0.05, 0.0)))
    json.dumps(m)  # tipos do NumPy quebrariam aqui


# ---------------------------------------------------------------- abdômen (teste)

@pytest.fixture
def abdomen():
    return Sessao(DetectorAbdomen(), "abdomen")


def test_abdomen_parado(abdomen):
    m = abdomen.manter(Pose())
    assert m["state"] == "idle" and m["lane"] == 0
    assert not m["jump"] and not m["crouch"]
    assert m["modo"] == "abdomen"


@pytest.mark.parametrize("deslocamento,faixa", [(0.10, 1), (-0.10, -1)])
def test_abdomen_quadril_troca_de_faixa_sem_agachar(abdomen, deslocamento, faixa):
    m = abdomen.manter(Pose(quadril_lateral=deslocamento))
    assert m["lane"] == faixa
    assert m["crouch"] is False


def test_abdomen_agachamento_abaixa(abdomen):
    m = abdomen.manter(Pose(agachamento=0.12))
    assert m["crouch"] is True
    assert m["agachamento"] == pytest.approx(0.12, abs=0.02)


def test_abdomen_mini_agachamento_nao_conta(abdomen):
    assert abdomen.manter(Pose(agachamento=0.03))["crouch"] is False


def test_abdomen_joelho_alto_eleva(abdomen):
    assert abdomen.manter(Pose(pe_altura=(0.16, 0.0)))["jump"] is True


def test_abdomen_mensagem_e_json_valido(abdomen):
    json.dumps(abdomen.manter(Pose(agachamento=0.1)))
