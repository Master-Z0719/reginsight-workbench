"""Private Codespace storage. The Pages distribution has its own session backend."""
import os
import zlib
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .util import UserError, check


def private_dir():
    return Path.home() / ".local" / "share" / "reginsight" / "workspace"


def workspace_cipher(folder):
    # 与资料库分开保存，每个私有环境独立初始化。此密钥与模型 API Key 无关。
    key = folder.with_name("." + folder.name + ".key")
    if not key.exists():
        check(not (folder / "workspace.ri").exists() and not any(folder.glob("*.source")),
              "工作区缺少加密密钥，已停止读取。", 500)
        with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(Fernet.generate_key())
            out.flush()
            os.fsync(out.fileno())
    return Fernet(key.read_bytes())


class WorkspaceBackend:
    def _init_backend(self):
        self.cipher = workspace_cipher(self.folder)

    def _seal(self, data):
        return b"RIC1" + self.cipher.encrypt(zlib.compress(data, 3))

    def _unseal(self, data):
        check(data.startswith(b"RIC1"), "云端工作区文件格式不正确。", 500)
        try:
            return zlib.decompress(self.cipher.decrypt(data[4:]))
        except (InvalidToken, zlib.error):
            raise UserError("无法验证工作区数据，请检查资料与密钥是否来自同一工作区。", 500) from None

    @staticmethod
    def _sync_file(file):
        os.fsync(file.fileno())
