"""Ponte D455f -> jogo.html — VERSÃO DE TESTE: do ABDÔMEN para baixo.

Apenas para testes e comparação com a versão oficial (ponte_pes.py).

A câmera fica à altura do quadril (~70–80 cm), de frente para o paciente em pé,
a cerca de 1,5–2,5 m, quase na horizontal. Pontos acima de ALTURA_MAX são
ignorados: a análise usa só do abdômen para baixo (e o tronco e o rosto não
entram nos dados).

Movimentos e ações no jogo (mesmo protocolo da ponte original):
  marcha no lugar                   -> caminhar (leve / ativo)
  deslocar o quadril para um lado   -> trocar de faixa
  levantar bem o joelho             -> elevar (passa sobre troncos)
  mini-agachamento                  -> abaixar (passa sob galhos)

Para o agachamento ser medido, o paciente fica com os pés afastados na largura
do quadril: a ponte acompanha a altura do vão entre as pernas.

Rodar:  python ponte_abdomen.py              (câmera)
        python ponte_abdomen.py --simular    (sem câmera, movimentos simulados)
"""
import numpy as np

from nucleo_d455f import (
    ContadorPassos, Detector, Pulso, RastreadorPes, argumentos, executar, faixa, janela_mais_proxima,
)

# Limites em metros. São pontos de partida: ajuste conforme o paciente.
ALTURA_MAX = 1.10      # nada acima disto é usado (só do abdômen para baixo)
QUADRIL_MIN = 0.60     # faixa de altura usada para a posição do quadril
PASSO_SOBE = 0.035
PASSO_DESCE = 0.020
LEVANTAR_ALTO = 0.12   # pé acima disto (joelho alto) = elevar
AGACHAR_M = 0.07       # quadril desce mais que isto = abaixar
LANE_M = 0.06          # deslocamento lateral do quadril para trocar de faixa
CAD_ATIVA = 1.4
IDLE_ACT = 0.006
FAIXA_CENTRAL = 0.04   # meia largura da faixa entre as pernas usada no vão


class DetectorAbdomen(Detector):
    modo = "abdomen"

    def reiniciar(self):
        super().reiniciar()
        self.pes = RastreadorPes(altura_max=0.45)
        self.passos = ContadorPassos(PASSO_SOBE, PASSO_DESCE)
        self.elevar = Pulso()
        self.base = None

    def dica_calibracao(self):
        return ("Calibração falhou. Fique em pé, parado, de frente para a câmera, a 1,5–2,5 m, "
                "com os pés afastados na largura do quadril.")

    def _corpo(self, x, dist, h, janela):
        m = (h > self.pes.corte) & (h < ALTURA_MAX) & (dist > janela[0]) & (dist < janela[1])
        return x[m], h[m]

    def _quadril(self, x, h):
        sel = h > QUADRIL_MIN
        return float(np.median(x[sel])) if sel.sum() > 50 else None

    def _vao(self, x, h, centro):
        """Altura do vão entre as pernas: o ponto mais baixo do corpo na faixa
        entre os pés, acima das canelas. Desce quando o paciente agacha. A faixa
        segue os pés, e não o quadril, para que deslocar o peso para um lado
        não seja confundido com agachar."""
        sel = (np.abs(x - centro) < FAIXA_CENTRAL) & (h > 0.30)
        return float(np.percentile(h[sel], 5)) if sel.sum() > 20 else None

    def calibrar(self, amostras):
        if not self.pes.calibrar(amostras):
            return False
        regs = []
        for x, dist, h in amostras:
            m = (h > 0.3) & (h < ALTURA_MAX)
            if m.sum() < 200:
                continue
            janela = janela_mais_proxima(dist[m], 0.25, 0.5)
            xc, hc = self._corpo(x, dist, h, janela)
            q = self._quadril(xc, hc)
            v = self._vao(xc, hc, float(self.pes.base["x"].mean()))
            if q is not None and v is not None:
                regs.append((q, v, *janela))
        if len(regs) < len(amostras) // 2:
            return False
        q, v, j0, j1 = map(float, np.median(regs, axis=0))
        self.base = {"quadril": q, "vao": v, "janela": (j0, j1)}
        if v < 0.45:
            print("Aviso: o vão entre as pernas não apareceu (pés juntos?). "
                  "O agachamento pode não ser detectado.")
        return True

    def medir(self, x, dist, h, t):
        medida = self.pes.medir(x, dist, h)
        xc, hc = self._corpo(x, dist, h, self.base["janela"])
        q = self._quadril(xc, hc)
        if medida is None or q is None:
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

        dx = q - self.base["quadril"]
        entre_pes = float(self.pes.base["x"].mean()) + (esq.dx + dir_.dx) / 2
        v = self._vao(xc, hc, entre_pes)
        queda = self.base["vao"] - v if v is not None else 0.0
        altura = max(esq.altura, dir_.altura)
        crouch = queda > AGACHAR_M
        jump = self.elevar(t, altura > LEVANTAR_ALTO and not crouch)

        return {
            "modo": self.modo,
            "state": state,
            "lane": faixa(dx, LANE_M),
            "jump": jump,
            "crouch": crouch,
            "dx": round(dx, 4),
            # Y positivo = pé levantado; negativo = quadril abaixado
            "dy": round(-queda if crouch else altura, 4),
            "dz": round(max(esq.frente, dir_.frente), 4),
            "activity": round(ativ, 5),
            "cadencia": round(cad, 2),
            "passos": {"esq": self.passos.total[0], "dir": self.passos.total[1]},
            "agachamento": round(max(0.0, queda), 4),
            "pes": {
                "esq": {"dx": round(esq.dx, 4), "frente": round(esq.frente, 4), "altura": round(esq.altura, 4)},
                "dir": {"dx": round(dir_.dx, 4), "frente": round(dir_.frente, 4), "altura": round(dir_.altura, 4)},
            },
        }

    def resumo(self, m):
        e, d = m["pes"]["esq"], m["pes"]["dir"]
        return (f"[{m['state']:>6}] faixa {m['lane']:+d}  quadril {m['dx'] * 100:+5.1f} cm  "
                f"agach. {m['agachamento'] * 100:4.1f} cm  pé E {e['altura'] * 100:5.1f} cm  "
                f"pé D {d['altura'] * 100:5.1f} cm  passos {m['passos']['esq']}/{m['passos']['dir']}  "
                f"cad {m['cadencia']:.1f}/s  {'ELEVAR ' if m['jump'] else ''}{'ABAIXAR' if m['crouch'] else ''}")


if __name__ == "__main__":
    print("*** VERSÃO DE TESTE (abdômen para baixo). A versão oficial é ponte_pes.py. ***")
    executar(DetectorAbdomen(), argumentos("Ponte D455f (abdômen para baixo, TESTE) -> jogo"), cena="abdomen")
