"""SkillDeck desktop launcher (PyWebView + embedded FastAPI server)."""

from __future__ import annotations

import argparse
import socket
import threading
import time
import webbrowser

import uvicorn

from app.main import create_app


def find_free_port(preferred: int = 8765) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return 8765


def main() -> None:
    parser = argparse.ArgumentParser(description="SkillDeck — AI Agent Skills & Token Budget Manager")
    parser.add_argument("--web", action="store_true", help="Open in default web browser instead of desktop window")
    parser.add_argument("--port", type=int, default=8765, help="Preferred local port (default: 8765)")
    args = parser.parse_args()

    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    app = create_app()

    server_config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(server_config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait briefly until the local HTTP server starts accepting connections
    for _ in range(40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.05)

    if args.web:
        print(f"SkillDeck running at {url} (Press Ctrl+C to stop)")
        webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server.should_exit = True
        return

    import webview

    webview.create_window(
        title="SkillDeck — AI Agent Skills & Token Budget",
        url=url,
        width=1360,
        height=860,
        min_size=(960, 640),
    )
    webview.start()
    server.should_exit = True


if __name__ == "__main__":
    main()
