"""Núcleo compartilhado das pontes D455f -> jogo.

Contém o que as versões da ponte têm em comum:
  - leitura da câmera (ou de um arquivo .bag, ou do simulador) como nuvem de pontos;
  - detecção do plano do chão e conversão dos pontos para coordenadas do chão;
  - rastreamento dos dois pés e contagem de passos;
  - servidor WebSocket (ws://localhost:8765) no mesmo protocolo da ponte original.

Cada ponte (ponte_pes.py, ponte_abdomen.py) define um Detector que transforma
as medidas em comandos do jogo.

Coordenadas usadas pelos detectores, em metros, do ponto de vista do paciente
(que está de frente para a câmera):
  x       lateral: positivo = direita do paciente
  dist    distância da câmera ao longo do chão: diminui quando o paciente avança
  h       altura acima do chão
"""
import argparse
import asyncio
import collections
import json
import time
from dataclasses import dataclass

import numpy as np
import websockets

PORT = 8765
H_MIN = 0.015   # corte mínimo: pontos abaixo disso são chão (ajustado ao ruído na calibração)
H_MIN_MAX = 0.04
LARGURA_LATERAL = 0.6   # só pontos até esta distância lateral do centro entre os pés


# ---------------------------------------------------------------- câmera

_grades = {}


def profundidade_para_pontos(z, fx, fy, cx, cy, zmin=0.3, zmax=4.0):
    """Converte uma imagem de profundidade (metros) em pontos 3D (N, 3) no
    sistema da câmera: x para a direita, y para baixo, z para a frente."""
    h, w = z.shape
    chave = (h, w, fx, fy, cx, cy)
    if chave not in _grades:
        u, v = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        _grades.clear()
        _grades[chave] = ((u - cx) / fx, (v - cy) / fy)
    gx, gy = _grades[chave]
    ok = (z > zmin) & (z < zmax)
    zz = z[ok]
    return np.column_stack((gx[ok] * zz, gy[ok] * zz, zz))


class Camera:
    """Lê a D455f, ou um arquivo .bag gravado antes, e devolve nuvens de pontos."""

    def __init__(self, bag=None, gravar=None, decimacao=2):
        import pyrealsense2 as rs  # importado aqui para os testes rodarem sem o SDK

        self.pipe = rs.pipeline()
        cfg = rs.config()
        if bag:
            cfg.enable_device_from_file(bag, repeat_playback=True)
            cfg.enable_stream(rs.stream.depth)
        else:
            cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
            if gravar:
                cfg.enable_record_to_file(gravar)
        perfil = self.pipe.start(cfg)
        self.escala = perfil.get_device().first_depth_sensor().get_depth_scale()
        # Reduz a resolução (mais rápido) e suaviza a profundidade
        self.decimacao = rs.decimation_filter()
        self.decimacao.set_option(rs.option.filter_magnitude, decimacao)
        self.espacial = rs.spatial_filter()

    def ler(self):
        quadro = self.pipe.wait_for_frames().get_depth_frame()
        if not quadro:
            return None
        quadro = self.espacial.process(self.decimacao.process(quadro)).as_depth_frame()
        k = quadro.profile.as_video_stream_profile().get_intrinsics()
        z = np.asanyarray(quadro.get_data()).astype(np.float32) * self.escala
        return profundidade_para_pontos(z, k.fx, k.fy, k.ppx, k.ppy)

    def parar(self):
        self.pipe.stop()


# ---------------------------------------------------------------- chão

@dataclass
class Chao:
    normal: np.ndarray   # vetor unitário apontando para cima
    d: float             # altura da câmera: h = p · normal + d
    frente: np.ndarray   # direção da câmera projetada no chão
    lateral: np.ndarray  # direita da câmera, no plano do chão

    @property
    def altura_camera(self):
        return float(self.d)

    @property
    def inclinacao_graus(self):
        """Quanto a câmera está apontada para baixo."""
        return float(np.degrees(np.arcsin(np.clip(-self.normal[2], -1, 1))))

    def coordenadas(self, p):
        """Converte pontos da câmera para (x, dist, h) do ponto de vista do paciente."""
        x = -(p @ self.lateral)  # a direita da câmera é a esquerda do paciente
        dist = p @ self.frente
        h = p @ self.normal + self.d
        return x, dist, h


def ajustar_chao(pontos, iteracoes=250, tolerancia=0.015, inclinacao_max=75, rng=None):
    """Encontra o plano do chão por RANSAC. Aceita só planos quase horizontais
    (descarta paredes) e abaixo da câmera. Devolve None se não encontrar."""
    if len(pontos) < 500:
        return None
    rng = rng or np.random.default_rng(0)
    amostra = pontos[rng.choice(len(pontos), min(len(pontos), 5000), replace=False)]
    cima = np.array([0.0, -1.0, 0.0])  # "para cima" aproximado no sistema da câmera
    cos_max = np.cos(np.radians(inclinacao_max))

    melhor, melhor_qtd = None, 0
    for _ in range(iteracoes):
        a, b, c = amostra[rng.choice(len(amostra), 3, replace=False)]
        n = np.cross(b - a, c - a)
        norma = np.linalg.norm(n)
        if norma < 1e-9:
            continue
        n /= norma
        if n @ cima < 0:
            n = -n
        if n @ cima < cos_max:
            continue
        dentro = np.abs(amostra @ n - n @ a) < tolerancia
        qtd = int(dentro.sum())
        if qtd > melhor_qtd:
            melhor, melhor_qtd = dentro, qtd
    if melhor is None or melhor_qtd < 0.15 * len(amostra):
        return None

    # Refina por mínimos quadrados com os pontos do plano
    plano = amostra[melhor]
    centro = plano.mean(axis=0)
    n = np.linalg.svd(plano - centro)[2][2]
    if n @ cima < 0:
        n = -n
    d = float(-n @ centro)
    if d <= 0.05:  # a câmera precisa estar acima do chão
        return None
    frente = np.array([0.0, 0.0, 1.0]) - n[2] * n
    frente /= np.linalg.norm(frente)
    lateral = np.cross(frente, n)
    return Chao(n, d, frente, lateral)


# ---------------------------------------------------------------- pés

def janela_mais_proxima(dist, largura_antes=0.25, largura_depois=0.5):
    """Janela de distância em torno do objeto mais próximo da câmera (o paciente)."""
    ref = float(np.percentile(dist, 5))
    return ref - largura_antes, ref + largura_depois


def _dividir_em_dois(x, centros):
    """k-médias em 1D com dois grupos. Devolve (é_direita, centros ordenados)."""
    c = np.array(centros, dtype=float)
    lado = np.abs(x - c[0]) > np.abs(x - c[1])
    for _ in range(6):
        if lado.all() or not lado.any():
            break
        c = np.array([x[~lado].mean(), x[lado].mean()])
        novo = np.abs(x - c[0]) > np.abs(x - c[1])
        if (novo == lado).all():
            break
        lado = novo
    if c[0] > c[1]:  # mantém esquerda < direita
        c, lado = c[::-1], ~lado
    return lado, c


def _elevacao(bruta, corte):
    """Corrige a elevação da sola. Em repouso, a parte de baixo do pé fica abaixo
    do corte do chão e é descartada, então a sola de referência sai mais alta.
    Com o pé no ar, nada é descartado: soma-se o corte de volta, com uma rampa
    para não criar um salto perto do repouso."""
    bruta = max(0.0, float(bruta))
    return bruta + corte * min(1.0, bruta / corte)


def ruido_do_chao(h):
    """Desvio-padrão robusto (MAD) das alturas de pontos que são quase todos chão."""
    h = h[np.abs(h) < 0.04]
    if len(h) < 50:
        return 0.0
    return float(1.4826 * np.median(np.abs(h - np.median(h))))


@dataclass
class MedidaPe:
    dx: float       # deslocamento lateral (m), positivo = para a direita do paciente
    frente: float   # avanço em direção à câmera (m)
    altura: float   # elevação da sola em relação ao repouso (m)


class RastreadorPes:
    """Separa os pontos próximos ao chão em pé esquerdo e direito e mede cada um."""

    def __init__(self, altura_max=0.45, min_pontos=60, suavizacao=0.5):
        self.altura_max = altura_max
        self.min_pontos = min_pontos
        self.alfa = suavizacao
        self.base = None
        self.corte = H_MIN

    def _candidatos(self, x, dist, h, janela, centro):
        m = ((h > self.corte) & (h < self.altura_max) & (dist > janela[0]) & (dist < janela[1])
             & (np.abs(x - centro) < LARGURA_LATERAL))
        return x[m], dist[m], h[m]

    def calibrar(self, amostras):
        """amostras: lista de (x, dist, h) com os pés parados. Devolve True se deu certo."""
        # 1) Ruído do chão perto dos pés, para separar o pé do chão com segurança
        ruidos, janelas = [], []
        for x, dist, h in amostras:
            # Corte alto aqui: pontos de ruído do chão não podem decidir onde estão os pés
            m = (h > H_MIN_MAX) & (h < self.altura_max)
            if m.sum() < self.min_pontos:
                janelas.append(None)
                continue
            janela = janela_mais_proxima(dist[m])
            janelas.append(janela)
            ruidos.append(ruido_do_chao(h[(dist > janela[0]) & (dist < janela[1])]))
        if not ruidos:
            return False
        self.corte = float(np.clip(4 * np.median(ruidos), H_MIN, H_MIN_MAX))

        # 2) Posição de repouso de cada pé
        regs = []
        for (x, dist, h), janela in zip(amostras, janelas):
            if janela is None:
                continue
            m = (h > self.corte) & (h < self.altura_max) & (dist > janela[0]) & (dist < janela[1])
            if m.sum() < self.min_pontos:
                continue
            xs, ds, hs = self._candidatos(x, dist, h, janela, float(np.median(x[m])))
            if len(xs) < self.min_pontos:
                continue
            lado, c = _dividir_em_dois(xs, np.percentile(xs, [25, 75]))
            if lado.sum() < 10 or (~lado).sum() < 10:
                continue
            regs.append((
                c,
                [np.percentile(hs[~lado], 5), np.percentile(hs[lado], 5)],
                [np.median(ds[~lado]), np.median(ds[lado])],
                janela,
            ))
        if len(regs) < len(amostras) // 2:
            return False
        self.base = {
            "x": np.median([r[0] for r in regs], axis=0),
            "sola": np.median([r[1] for r in regs], axis=0),
            "dist": np.median([r[2] for r in regs], axis=0),
            "janela": tuple(np.median([r[3] for r in regs], axis=0)),
        }
        self._centros = self.base["x"].copy()
        self._suave = None
        return True

    def medir(self, x, dist, h):
        """Devolve (pé esquerdo, pé direito) como MedidaPe, ou None sem pés visíveis."""
        xs, ds, hs = self._candidatos(x, dist, h, self.base["janela"], float(self._centros.mean()))
        if len(xs) < self.min_pontos:
            return None
        lado, c = _dividir_em_dois(xs, self._centros)
        if lado.sum() < 10 or (~lado).sum() < 10:
            # Os pés se moveram muito desde o último quadro: recomeça pela posição atual
            lado, c = _dividir_em_dois(xs, np.percentile(xs, [25, 75]))
        valores = []
        for i, sel in enumerate((~lado, lado)):
            if sel.sum() < 10:  # pé escondido: repete a última medida
                if self._suave is None:
                    return None
                valores.append(self._suave[i])
                continue
            valores.append([
                float(np.median(xs[sel]) - self.base["x"][i]),
                float(self.base["dist"][i] - np.median(ds[sel])),
                _elevacao(np.percentile(hs[sel], 5) - self.base["sola"][i], self.corte),
            ])
        valores = np.array(valores)
        self._suave = valores if self._suave is None else self.alfa * valores + (1 - self.alfa) * self._suave
        self._centros = 0.7 * self._centros + 0.3 * c
        return tuple(MedidaPe(*map(float, v)) for v in self._suave)


class ContadorPassos:
    """Conta passos (pé sobe e desce) com histerese e calcula cadência e atividade."""

    def __init__(self, sobe=0.035, desce=0.02, janela_cadencia=2.5, janela_atividade=1.5):
        self.sobe, self.desce = sobe, desce
        self.janela_cad = janela_cadencia
        self.janela_ativ = janela_atividade
        self.no_ar = [False, False]
        self.total = [0, 0]
        self.instantes = collections.deque()
        self.alturas = collections.deque()

    def atualizar(self, t, altura_esq, altura_dir):
        for i, a in enumerate((altura_esq, altura_dir)):
            if not self.no_ar[i] and a > self.sobe:
                self.no_ar[i] = True
                self.total[i] += 1
                self.instantes.append(t)
            elif self.no_ar[i] and a < self.desce:
                self.no_ar[i] = False
        while self.instantes and t - self.instantes[0] > self.janela_cad:
            self.instantes.popleft()
        self.alturas.append((t, altura_esq, altura_dir))
        while self.alturas and t - self.alturas[0][0] > self.janela_ativ:
            self.alturas.popleft()

    @property
    def cadencia(self):
        """Passos por segundo na janela recente."""
        return len(self.instantes) / self.janela_cad

    @property
    def atividade(self):
        """Oscilação dos pés (m): média dos desvios-padrão das alturas."""
        if len(self.alturas) < 10:
            return 0.0
        a = np.array(self.alturas)[:, 1:]
        return float(a.std(axis=0).mean())


class Pulso:
    """Transforma uma condição em um pulso de duração fixa, com intervalo mínimo
    entre pulsos (como a "elevação" da ponte original)."""

    def __init__(self, duracao=0.7, intervalo=0.4):
        self.duracao, self.intervalo = duracao, intervalo
        self.ate = 0.0

    def __call__(self, t, condicao):
        if condicao and t > self.ate + self.intervalo:
            self.ate = t + self.duracao
        return t < self.ate


def _para_json(valor):
    """Converte tipos do NumPy (que o json não aceita) em tipos do Python."""
    if isinstance(valor, np.generic):
        return valor.item()
    raise TypeError(f"{type(valor).__name__} não é serializável em JSON")


def faixa(dx, limite):
    return 1 if dx > limite else (-1 if dx < -limite else 0)


# ---------------------------------------------------------------- detector base

class Detector:
    """Base dos detectores: calibra o chão e a postura neutra e depois mede."""

    modo = "base"
    QUADROS_CHAO = 5
    QUADROS_CALIBRACAO = 45

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.chao = None
        self.pronto = False
        self._acumulado = []

    def alimentar(self, pontos, t):
        """Recebe uma nuvem de pontos da câmera. Devolve a mensagem para o jogo,
        ou None enquanto calibra."""
        if self.chao is None:
            self._acumulado.append(pontos[::4])
            if len(self._acumulado) >= self.QUADROS_CHAO:
                self.chao = ajustar_chao(np.concatenate(self._acumulado))
                self._acumulado = []
                if self.chao is None:
                    print("Chão não encontrado. Verifique se ele aparece na imagem da câmera.")
                else:
                    print(f"Chão encontrado: câmera a {self.chao.altura_camera:.2f} m de altura, "
                          f"inclinada {self.chao.inclinacao_graus:.0f}° para baixo. "
                          "Fique parado na posição neutra…")
            return None

        x, dist, h = self.chao.coordenadas(pontos)
        if not self.pronto:
            self._acumulado.append((x, dist, h))
            if len(self._acumulado) >= self.QUADROS_CALIBRACAO:
                self.pronto = self.calibrar(self._acumulado)
                self._acumulado = []
                print("Calibrado com sucesso." if self.pronto else self.dica_calibracao())
            return None
        return self.medir(x, dist, h, t)

    def dica_calibracao(self):
        return "Calibração falhou. Ajuste o enquadramento e fique parado."

    def calibrar(self, amostras):
        raise NotImplementedError

    def medir(self, x, dist, h, t):
        raise NotImplementedError


# ---------------------------------------------------------------- servidor

def argumentos(descricao):
    p = argparse.ArgumentParser(description=descricao)
    origem = p.add_mutually_exclusive_group()
    origem.add_argument("--bag", help="reproduz um arquivo .bag gravado em vez de usar a câmera")
    origem.add_argument("--simular", action="store_true", help="usa movimentos simulados, sem câmera")
    p.add_argument("--gravar", metavar="ARQUIVO.bag", help="grava a sessão da câmera num arquivo .bag")
    p.add_argument("--debug", action="store_true", help="mostra as medidas no terminal")
    return p.parse_args()


def abrir_camera(args, cena):
    if args.simular:
        from simulador import CameraSimulada
        return CameraSimulada(cena)
    return Camera(bag=args.bag, gravar=args.gravar)


async def servir(detector, camera, debug=False):
    clientes = set()

    async def conexao(ws):
        clientes.add(ws)
        try:
            async for msg in ws:
                if msg == "calibrate":
                    detector.reiniciar()
                    print("Recalibrando…")
        finally:
            clientes.discard(ws)

    loop = asyncio.get_running_loop()
    async with websockets.serve(conexao, "localhost", PORT):
        print(f"Ponte ({detector.modo}) ativa em ws://localhost:{PORT}. Aguarde a calibração.")
        ultimo_debug = 0.0
        while True:
            pontos = await loop.run_in_executor(None, camera.ler)
            if pontos is None:
                continue
            t = time.time()
            msg = detector.alimentar(pontos, t)
            if msg is None:
                continue
            websockets.broadcast(clientes, json.dumps(msg, default=_para_json))
            if debug and t - ultimo_debug > 0.5:
                ultimo_debug = t
                print(detector.resumo(msg))


def executar(detector, args, cena):
    camera = abrir_camera(args, cena)
    try:
        asyncio.run(servir(detector, camera, args.debug))
    except KeyboardInterrupt:
        print("\nPonte encerrada.")
    finally:
        camera.parar()
