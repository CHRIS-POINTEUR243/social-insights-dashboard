"""Inicia os dois serviços locais com o mesmo ambiente Python."""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser(description="Inicia o Social Insights")
    parser.add_argument("--porta-api", type=int, default=8000)
    parser.add_argument("--porta-painel", type=int, default=8501)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    api_url = f"http://127.0.0.1:{args.porta_api}"
    env = {**os.environ, "SOCIAL_INSIGHTS_API": api_url}
    api = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "backend.main:app",
        "--host", "127.0.0.1", "--port", str(args.porta_api),
    ], cwd=root, env=env)
    try:
        for _ in range(50):
            if api.poll() is not None:
                raise SystemExit("A API não iniciou. Confira a mensagem acima ou altere --porta-api.")
            try:
                if httpx.get(f"{api_url}/saude", timeout=0.5, trust_env=False).is_success:
                    break
            except httpx.RequestError:
                pass
            time.sleep(0.2)
        else:
            raise SystemExit("A API demorou para responder.")
        print(f"Painel: http://127.0.0.1:{args.porta_painel}", flush=True)
        return subprocess.call([
            sys.executable, "-m", "streamlit", "run", "dashboard/app.py",
            "--server.address", "127.0.0.1", "--server.port", str(args.porta_painel),
        ], cwd=root, env=env)
    except KeyboardInterrupt:
        return 0
    finally:
        if api.poll() is None:
            api.terminate()
            try:
                api.wait(timeout=5)
            except subprocess.TimeoutExpired:
                api.kill()
                api.wait()


if __name__ == "__main__":
    sys.exit(main())
