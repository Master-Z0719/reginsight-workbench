"""Storage for the Pyodide worker's private, non-persistent MEMFS only."""
from pathlib import Path
import sys
import zlib

if sys.platform != "emscripten":
    raise RuntimeError("Session storage requires the in-browser WebAssembly worker.")


def private_dir():
    return Path("/session/current")


class WorkspaceBackend:
    def _init_backend(self):
        if self.folder != private_dir():
            raise RuntimeError("The worker cannot use a persistent folder.")

    @staticmethod
    def _seal(data):
        return zlib.compress(data, 1)

    @staticmethod
    def _unseal(data):
        return zlib.decompress(data)

    @staticmethod
    def _sync_file(file):
        pass
