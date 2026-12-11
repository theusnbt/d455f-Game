"""Leitura da Intel RealSense D455f.

A ponte usa dois fluxos do mesmo sensor:
  - a imagem infravermelha da câmera esquerda, em que a fita refletiva aparece
    como uma mancha muito clara (ela devolve a luz do projetor da própria câmera);
  - a profundidade, para saber a que distância cada mancha está.

A profundidade é calculada no ponto de vista da câmera esquerda, então o pixel
(u, v) é o mesmo ponto nas duas imagens: não é preciso alinhar nada.
"""
from dataclasses import dataclass

import numpy as np

LARGURA, ALTURA, FPS = 848, 480, 30   # resolução de profundidade recomendada para a D455


@dataclass
class Quadro:
    ir: np.ndarray   # (ALTURA, LARGURA) uint8: brilho infravermelho
    z: np.ndarray    # (ALTURA, LARGURA) float32: profundidade em metros (0 = sem medida)
    fx: float        # parâmetros intrínsecos da câmera (pixels)
    fy: float
    cx: float
    cy: float


class Camera:
    """Lê a D455f, ou um arquivo .bag gravado antes, e devolve Quadros."""

    def __init__(self, bag=None, gravar=None):
        import pyrealsense2 as rs  # importado aqui: o simulador e os testes rodam sem o SDK

        self.pipe = rs.pipeline()
        cfg = rs.config()
        if bag:
            cfg.enable_device_from_file(bag, repeat_playback=True)
            cfg.enable_stream(rs.stream.depth)
            cfg.enable_stream(rs.stream.infrared, 1)
        else:
            cfg.enable_stream(rs.stream.depth, LARGURA, ALTURA, rs.format.z16, FPS)
            cfg.enable_stream(rs.stream.infrared, 1, LARGURA, ALTURA, rs.format.y8, FPS)
            if gravar:
                cfg.enable_record_to_file(gravar)
        perfil = self.pipe.start(cfg)

        sensor = perfil.get_device().first_depth_sensor()
        self.escala = sensor.get_depth_scale()
        if not bag and sensor.supports(rs.option.emitter_enabled):
            sensor.set_option(rs.option.emitter_enabled, 1)  # o projetor é a luz que a fita reflete
        k = perfil.get_stream(rs.stream.depth).as_video_stream_profile().get_intrinsics()
        self.intrinsecos = (k.fx, k.fy, k.ppx, k.ppy)

    def ler(self):
        quadros = self.pipe.wait_for_frames()
        prof, ir = quadros.get_depth_frame(), quadros.get_infrared_frame(1)
        if not prof or not ir:
            return None
        z = np.asanyarray(prof.get_data()).astype(np.float32) * self.escala
        return Quadro(np.asanyarray(ir.get_data()).copy(), z, *self.intrinsecos)

    def parar(self):
        self.pipe.stop()
