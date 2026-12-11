"""Ponte D455f -> jogo (WebSocket em ws://localhost:8765).

Lê a câmera, encontra os quatro marcadores refletivos (metatarsos e EIAS),
detecta os movimentos e envia o estado ao jogo cerca de 30 vezes por segundo.

Rodar:  python ponte.py                       câmera
        python ponte.py --simular             sem câmera, paciente simulado
        python ponte.py --gravar sessao.bag   câmera, gravando a sessão
        python ponte.py --bag sessao.bag      reproduz uma gravação
        (qualquer uma com --debug mostra as medidas no terminal)
"""
import argparse
import asyncio
import json
import time

import websockets

from deteccao import Detector, encontrar_marcadores

PORTA = 8765


def argumentos():
    p = argparse.ArgumentParser(description="Ponte D455f (marcadores refletivos) -> jogo")
    origem = p.add_mutually_exclusive_group()
    origem.add_argument("--simular", action="store_true", help="usa um paciente simulado, sem câmera")
    origem.add_argument("--bag", metavar="ARQUIVO.bag", help="reproduz uma sessão gravada")
    p.add_argument("--gravar", metavar="ARQUIVO.bag", help="grava a sessão da câmera")
    p.add_argument("--debug", action="store_true", help="mostra as medidas no terminal")
    return p.parse_args()


def abrir_camera(args):
    if args.simular:
        from simulador import CameraSimulada
        return CameraSimulada()
    from camera import Camera
    return Camera(bag=args.bag, gravar=args.gravar)


def resumo(m):
    """Linha de diagnóstico para --debug."""
    if m["fase"] == "calibrando":
        return f"calibrando {m['progresso']:4.0%}  {m['aviso'] or ''}"
    e, d = m["pes"]["esq"], m["pes"]["dir"]
    faltam = [nome for nome, visto in m["visiveis"].items() if not visto]
    return (f"[{m['state']:>6}] faixa {m['lane']:+d}  "
            f"pelve {m['dx'] * 100:+5.1f}/{m['dy'] * 100:+5.1f} cm  "
            f"pé E {e['altura'] * 100:4.1f} cm  pé D {d['altura'] * 100:4.1f} cm  "
            f"cad {m['cadencia']:.1f}/s  passos {m['passos']['esq']}/{m['passos']['dir']}"
            + ("  ELEVAR" if m["jump"] else "") + ("  ABAIXAR" if m["crouch"] else "")
            + (f"  SEM {', '.join(faltam)}" if faltam else ""))


async def servir(camera, detector, debug):
    clientes = set()
    recalibrar = False

    async def conexao(ws):
        nonlocal recalibrar
        clientes.add(ws)
        try:
            async for msg in ws:
                if msg == "calibrate":
                    recalibrar = True
        finally:
            clientes.discard(ws)

    def passo():
        quadro = camera.ler()
        if quadro is None:
            return None
        return detector.processar(encontrar_marcadores(quadro), time.monotonic())

    loop = asyncio.get_running_loop()
    async with websockets.serve(conexao, "localhost", PORTA):
        print(f"Ponte ativa em ws://localhost:{PORTA}. Fique parado na posição neutra para calibrar.")
        fase = aviso = None
        ultimo_debug = 0.0
        while True:
            if recalibrar:  # aqui, e não em conexao(), para não mexer no detector durante passo()
                recalibrar = False
                detector.reiniciar()
            msg = await loop.run_in_executor(None, passo)
            if msg is None:
                continue
            websockets.broadcast(clientes, json.dumps(msg))

            if msg["fase"] != fase:
                fase = msg["fase"]
                print("Calibrado." if fase == "jogo" else "Calibrando: fique parado na posição neutra…")
            if msg.get("aviso") != aviso:
                aviso = msg.get("aviso")
                if aviso:
                    print(f"Aviso: {aviso}")
            agora = time.monotonic()
            if debug and agora - ultimo_debug > 0.5:
                ultimo_debug = agora
                print(resumo(msg))


def main():
    args = argumentos()
    camera = abrir_camera(args)
    try:
        asyncio.run(servir(camera, Detector(), args.debug))
    except KeyboardInterrupt:
        print("\nPonte encerrada.")
    finally:
        camera.parar()


if __name__ == "__main__":
    main()
