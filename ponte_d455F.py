"""Ponte D455f -> jogo.html (WebSocket em ws://localhost:8765)

Instalar:  pip install pyrealsense2 numpy websockets
Rodar:     python ponte_d455f.py   (depois abra jogo.html)

Eixos (usando a profundidade, pois a câmera fica fixa na esteira):
  X = deslocamento lateral do corpo  -> troca de faixa
  Y = altura do topo da cabeça       -> pular / agachar / amplitude da passada
  Z = distância até a câmera         -> posição na esteira
Caminhar x correr: vem da oscilação vertical da cabeça (amplitude e cadência).
"""
import asyncio, json, time, collections
import numpy as np
import pyrealsense2 as rs
import websockets

PORT = 8765
JUMP_M, CROUCH_M = 0.10, -0.20      # limites de altura (metros) vs. calibração
LANE_M = 0.15                       # deslocamento lateral para trocar de faixa
IDLE_AMP, RUN_CAD, RUN_AMP = 0.012, 2.3, 0.035

pipe = rs.pipeline()
cfg = rs.config()
cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
prof = pipe.start(cfg)
scale = prof.get_device().first_depth_sensor().get_depth_scale()
K = prof.get_stream(rs.stream.depth).as_video_stream_profile().get_intrinsics()

clients, calib, base = set(), [], None
hist = collections.deque()
jump_until = 0.0


def track(depth):
    """Retorna (x, altura, z) do corpo mais próximo, em metros."""
    d = depth * scale
    valid = (d > 0.5) & (d < 3.5)
    if valid.sum() < 2000:
        return None
    mask = valid & (np.abs(d - np.percentile(d[valid], 10)) < 0.6)
    rows = np.where(mask.sum(1) >= 12)[0]
    if len(rows) < 20:
        return None
    xs = np.nonzero(mask)[1]
    z = float(np.median(d[mask]))
    x = (xs.mean() - K.ppx) * z / K.fx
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
    global base, calib, jump_until
    loop = asyncio.get_running_loop()
    async with websockets.serve(handler, "localhost", PORT):
        print(f"Ponte ativa em ws://localhost:{PORT} - fique em pé na esteira, parado, para calibrar.")
        while True:
            fr = await loop.run_in_executor(None, pipe.wait_for_frames)
            df = fr.get_depth_frame()
            r = track(np.asanyarray(df.get_data())) if df else None
            if r is None:
                continue
            x, h, z = r
            t = time.time()
            if base is None:                      # calibração: ~1,5 s
                calib.append(r)
                if len(calib) >= 45:
                    base = np.median(np.array(calib), axis=0)
                    hist.clear()
                    print("Calibrado.")
                continue
            dx, dy, dz = x - base[0], h - base[1], z - base[2]

            hist.append((t, h))
            while hist and t - hist[0][0] > 2:
                hist.popleft()
            hs = np.array([p[1] for p in hist])
            amp = float(hs.std()) if len(hs) > 15 else 0.0
            sg = np.sign(hs - hs.mean()) if len(hs) > 15 else np.array([])
            span = (hist[-1][0] - hist[0][0]) if len(hist) > 1 else 1
            cad = float(np.sum(np.diff(sg) != 0)) / 2 / max(span, 0.1) if len(sg) else 0.0

            if dy > JUMP_M and t > jump_until + 0.3:
                jump_until = t + 0.6
            crouch = dy < CROUCH_M
            if amp < IDLE_AMP:
                state = "idle"
            elif cad > RUN_CAD or amp > RUN_AMP:
                state = "run"
            else:
                state = "walk"
            # câmera olha o usuário: movimento p/ direita dele = x da imagem diminui
            lane = 1 if dx < -LANE_M else (-1 if dx > LANE_M else 0)

            websockets.broadcast(clients, json.dumps({
                "state": state, "lane": lane, "jump": t < jump_until, "crouch": crouch,
                "dx": -dx, "dy": dy, "dz": dz, "cadence": cad}))


asyncio.run(main())