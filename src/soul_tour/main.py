"""Main entry point: starts Soul Tour LAN web server and opens the browser client."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import webbrowser

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from soul_tour.server import SoulTourServer, detect_lan_ip


async def _run_smoke_test() -> int:
    server = SoulTourServer(persist_save=False)
    app = server.build_app()
    async with TestServer(app) as ts:
        async with TestClient(ts) as client:
            r_idx = await client.get("/")
            assert r_idx.status == 200, f"GET / returned {r_idx.status}"
            r_boot = await client.get("/api/bootstrap")
            assert r_boot.status == 200, f"GET /api/bootstrap returned {r_boot.status}"
            boot = await r_boot.json()
            assert "worlds" in boot and "weapons" in boot

            async with client.ws_connect("/ws") as ws:
                first = json.loads(await ws.receive_str())
                assert first["type"] == "state"
                assert first["you_id"] == "p1"
                await ws.send_str(json.dumps({"type": "action", "action": "start_run", "world_id": "lyon"}))
                # Wait briefly for a RUN state broadcast
                for _ in range(10):
                    pkt = json.loads(await ws.receive_str())
                    if pkt.get("screen") == "RUN":
                        await ws.send_str(json.dumps({"type": "input", "move_x": 1.0, "move_y": 0.0, "aim_x": 700, "aim_y": 600}))
                        return 0
                raise AssertionError("Did not receive RUN state snapshot during smoke test")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Soul Tour — Serveur Web & Multijoueur LAN")
    parser.add_argument("--host", default="0.0.0.0", help="Interface réseau (défaut: 0.0.0.0 pour LAN)")
    parser.add_argument("--port", type=int, default=8000, help="Port HTTP/WebSocket (défaut: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Ne pas ouvrir automatiquement le navigateur")
    parser.add_argument("--dev", action="store_true", help="Active les contrôles dev (bouton Tout débloquer)")
    parser.add_argument("--dev-unlock-all", action="store_true", help="Débloque toutes les villes + Ossuaire (sans écraser save_state.json)")
    parser.add_argument("--dev-god", action="store_true", help="Active le mode dev avec Mode Dieu (5000 PV, dégâts x8, dash 1s)")
    parser.add_argument("--smoke-test", action="store_true", help="Exécute un test serveur/WS éphémère et quitte")
    args = parser.parse_args(argv)

    if args.smoke_test:
        return asyncio.run(_run_smoke_test())

    lan_ip = detect_lan_ip()
    local_url = f"http://localhost:{args.port}"
    lan_url = f"http://{lan_ip}:{args.port}"

    persist = not args.dev_unlock_all
    server = SoulTourServer(
        persist_save=persist,
        dev_mode=args.dev or args.dev_unlock_all or args.dev_god,
        dev_unlock_all=args.dev_unlock_all,
        dev_god_mode=args.dev_god,
    )
    server.lan_url = lan_url
    app = server.build_app()

    print("=" * 60)
    print("  Soul Tour — Serveur Web Multijoueur LAN (1 à 4 joueurs)")
    print(f"  Hôte (ce PC) : {local_url}")
    print(f"  Lien LAN     : {lan_url}")
    if args.dev_unlock_all:
        print("  MODE DEV     : Tout débloqué + 99 999 âmes (sauvegarde non écrasée)")
    elif args.dev or args.dev_god:
        print("  MODE DEV     : Boutons [DEV] actifs (Tout débloquer / Mode Dieu)")
    if args.dev_god:
        print("  MODE DIEU    : ACTIF (5000 PV, dégâts x8, dash 1s)")
    print("  Ctrl+C pour arrêter le serveur.")
    print("=" * 60)

    if not args.no_browser:
        try:
            webbrowser.open(local_url)
        except Exception:
            pass

    web.run_app(app, host=args.host, port=args.port, print=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
