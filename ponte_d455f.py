"""Ponte D455f -> jogo.html (WebSocket em ws://localhost:8765)
Adaptado para pacientes com mobilidade reduzida / deficiência nas pernas.
Detecta movimentos de tronco, braços ou pequenas variações posturais.

Instalar:  pip install pyrealsense2 numpy websockets
Rodar:     python ponte_d455f.py
"""
import asyncio
import json
import time
import collections
import numpy as np
import pyrealsense2 as rs
import websockets

PORT = 8765
LIFT_M = 0.06       # Movimento vertical para cima (ex: elevar tronco/ombros/braços)
CROUCH_M = -0.08    # Movimento vertical para baixo
LANE_M = 0.08       # Deslocamento lateral menor para trocar de faixa
UPPER_FRAC = 0.3    # Fração superior do corpo usada para medir o deslocamento lateral
IDLE_ACT = 0.003
ACTIVE_ACT = 0.015

pipe = rs.pipeline()
cfg = rs.config()
cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
prof = pipe.start(cfg)
scale = prof.get_device().first_depth_sensor().get_depth_scale()
K = prof.get_stream(rs.stream.depth).as_video_stream_profile().get_intrinsics()

clients, calib, base = set(), [], None
hist = collections.deque()
action_until = 0.0


def track(depth):
    """Retorna (x, altura, z) do ponto mais próximo detectado."""
    d = depth * scale
    valid = (d > 0.4) & (d < 3.0)
    if valid.sum() < 1500:
        return None
    mask = valid & (np.abs(d - np.percentile(d[valid], 10)) < 0.5)
    rows = np.where(mask.sum(1) >= 10)[0]
    if len(rows) < 15:
        return None
    z = float(np.median(d[mask]))
    # x pela parte de cima do corpo (cabeça/ombros): é o que mais se desloca ao
    # inclinar o tronco. A média do corpo todo (com cadeira e chão) quase não muda.
    top = rows[0] + max(10, int((rows[-1] - rows[0]) * UPPER_FRAC))
    xs = np.nonzero(mask[rows[0]:top])[1]
    x = (float(np.median(xs)) - K.ppx) * z / K.fx
    h = (K.ppy - rows[0]) * z / K.fy
    return x, h, z


async def handler(ws):
    global calib, base
    clients.add(ws)
    try:
        async for msg in ws:
            if msg == "calibrate":
                calib, base = [], None
    finally:
        clients.discard(ws)


async def main():
    global base, calib, action_until
    loop = asyncio.get_running_loop()
    async with websockets.serve(handler, "localhost", PORT):
        print(f"Ponte ativa em ws://localhost:{PORT} - Aguarde calibração inicial.")
        while True:
            fr = await loop.run_in_executor(None, pipe.wait_for_frames)
            df = fr.get_depth_frame()
            r = track(np.asanyarray(df.get_data())) if df else None
            if r is None:
                continue
            x, h, z = r
            t = time.time()
            if base is None:
                calib.append(r)
                if len(calib) >= 45:
                    base = np.median(np.array(calib), axis=0)
                    hist.clear()
                    print("Calibrado com sucesso.")
                continue
            
            # float() evita tipos NumPy (ex.: numpy.bool_), que o json não serializa
            dx, dy, dz = float(x - base[0]), float(h - base[1]), float(z - base[2])

            hist.append((t, h))
            while hist and t - hist[0][0] > 1.5:
                hist.popleft()
            hs = np.array([p[1] for p in hist])
            activity = float(hs.std()) if len(hs) > 10 else 0.0

            if dy > LIFT_M and t > action_until + 0.4:
                action_until = t + 0.7
            crouch = dy < CROUCH_M

            if activity < IDLE_ACT:
                state = "idle"
            elif activity > ACTIVE_ACT:
                state = "active"
            else:
                state = "gentle"

            lane = 1 if dx < -LANE_M else (-1 if dx > LANE_M else 0)

            websockets.broadcast(clients, json.dumps({
                "state": state,
                "lane": lane,
                "jump": t < action_until,
                "crouch": crouch,
                "dx": -dx,
                "dy": dy,
                "dz": dz,
                "activity": activity
            }))


asyncio.run(main())