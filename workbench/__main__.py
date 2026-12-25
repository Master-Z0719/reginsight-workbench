"""RegInsight 单用户私有工作区。"""

import argparse
import os
from pathlib import Path

from filelock import FileLock, Timeout

from .server import Server
from .storage import private_dir
from .studio import Studio
from .util import UserError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8786)
    parser.add_argument("--data-dir", type=Path, default=private_dir())
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口无效。")
    os.umask(0o077)
    directory = args.data_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with FileLock(str(directory / "session.lock"), timeout=0):
        studio = Studio(directory, area="isolated")
        with Server(studio, args.port) as server:
            print("RegInsight", server.url, flush=True)
            server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except Timeout:
        raise SystemExit("该工作区已经启动。")
    except UserError as exc:
        raise SystemExit(exc.message)
    except KeyboardInterrupt:
        pass
