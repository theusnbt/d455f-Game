"""Ponte D455f -> jogo.html — VERSÃO OFICIAL: movimento dos PÉS.

A câmera fica num tripé baixo, de frente para o paciente e inclinada para os
pés (cerca de 40–60 cm de altura, a ~1 m dos pés, 30–45° para baixo). Funciona
com o paciente sentado ou em pé.

Movimentos e ações no jogo (mesmo protocolo da ponte original):
  levantar os pés alternadamente (marcha no lugar)  -> caminhar (leve / ativo)
  deslocar os pés para um lado                      -> trocar de faixa
  levantar bem um pé (joelho alto)                  -> elevar (passa sobre troncos)
  levar um pé à frente                              -> abaixar (passa sob galhos)

Rodar:  python ponte_pes.py              (câmera)
        python ponte_pes.py --simular    (sem câmera, movimentos simulados)
        python ponte_pes.py --bag sessao.bag --debug
"""
from nucleo_d455f import ContadorPassos, Detector, Pulso, RastreadorPes, argumentos, executar, faixa

# Limites em metros. São pontos de partida: ajuste conforme o paciente.
PASSO_SOBE = 0.035     # o pé conta como "no ar" acima desta altura...
PASSO_DESCE = 0.020    # ...e volta ao chão abaixo desta (histerese)
LEVANTAR_ALTO = 0.10   # pé acima disto = elevar
FRENTE_M = 0.15        # pé à frente mais que isto = abaixar
LANE_M = 0.08          # deslocamento lateral dos pés para trocar de faixa
CAD_ATIVA = 1.4        # passos por segundo a partir dos quais o movimento é "ativo"
IDLE_ACT = 0.006       # abaixo disto, sem passos, o paciente está em repouso


class DetectorPes(Detector):
    modo = "pes"

    def reiniciar(self):
        super().reiniciar()
        self.pes = RastreadorPes(altura_max=0.45)
        self.passos = ContadorPassos(PASSO_SOBE, PASSO_DESCE)
        self.elevar = Pulso()

    def dica_calibracao(self):
        return ("Calibração falhou: os pés não foram encontrados. Verifique se os dois pés "
                "aparecem na imagem, a 0,6–1,5 m da câmera, e fique parado.")

    def calibrar(self, amostras):
        return self.pes.calibrar(amostras)

    def medir(self, x, dist, h, t):
        medida = self.pes.medir(x, dist, h)
        if medida is None:
            return None
        esq, dir_ = medida
        self.passos.atualizar(t, esq.altura, dir_.altura)

        cad, ativ = self.passos.cadencia, self.passos.atividade
        if cad == 0 and ativ < IDLE_ACT:
            state = "idle"
        elif cad >= CAD_ATIVA:
            state = "active"
        else:
            state = "gentle"

        centro = (esq.dx + dir_.dx) / 2
        frente = max(esq.frente, dir_.frente)
        altura = max(esq.altura, dir_.altura)
        crouch = frente > FRENTE_M
        # Sentado, estender o joelho também tira o pé do chão: o pé à frente tem prioridade
        jump = self.elevar(t, altura > LEVANTAR_ALTO and not crouch)

        return {
            "modo": self.modo,
            "state": state,
            "lane": faixa(centro, LANE_M),
            "jump": jump,
            "crouch": crouch,
            "dx": round(centro, 4),
            "dy": round(altura, 4),
            "dz": round(frente, 4),
            "activity": round(ativ, 5),
            "cadencia": round(cad, 2),
            "passos": {"esq": self.passos.total[0], "dir": self.passos.total[1]},
            "pes": {
                "esq": {"dx": round(esq.dx, 4), "frente": round(esq.frente, 4), "altura": round(esq.altura, 4)},
                "dir": {"dx": round(dir_.dx, 4), "frente": round(dir_.frente, 4), "altura": round(dir_.altura, 4)},
            },
        }

    def resumo(self, m):
        e, d = m["pes"]["esq"], m["pes"]["dir"]
        return (f"[{m['state']:>6}] faixa {m['lane']:+d}  pé E {e['altura'] * 100:5.1f} cm  "
                f"pé D {d['altura'] * 100:5.1f} cm  frente {m['dz'] * 100:5.1f} cm  "
                f"lateral {m['dx'] * 100:+5.1f} cm  passos {m['passos']['esq']}/{m['passos']['dir']}  "
                f"cad {m['cadencia']:.1f}/s  {'ELEVAR ' if m['jump'] else ''}{'ABAIXAR' if m['crouch'] else ''}")


if __name__ == "__main__":
    executar(DetectorPes(), argumentos("Ponte D455f (pés) -> jogo"), cena="pes")
