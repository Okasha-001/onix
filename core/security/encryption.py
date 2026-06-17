import base64
import os
from pathlib import Path


class Encryption:
    def __init__(self):
        self._key = None

    def _get_key(self) -> bytes | None:
        if self._key:
            return self._key
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            from core.config.settings import ENCRYPTION_KEY_FILE
            path = Path(ENCRYPTION_KEY_FILE)
            if path.exists():
                raw = path.read_bytes()
                try:
                    decoded = base64.urlsafe_b64decode(raw)
                    if len(decoded) == 32:
                        self._key = decoded
                        return self._key
                except Exception:
                    pass
                if len(raw) == 32:
                    self._key = raw
                    return self._key
            self._key = AESGCM.generate_key(bit_length=256)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.urlsafe_b64encode(self._key))
            return self._key
        except ImportError:
            return None

    def encrypt(self, data: str) -> str:
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            key = self._get_key()
            if not key:
                return data
            nonce = os.urandom(12)
            cipher = AESGCM(key).encrypt(nonce, data.encode("utf-8"), None)
            return "gcm:" + base64.urlsafe_b64encode(nonce + cipher).decode("ascii")
        except Exception:
            return data

    def decrypt(self, data: str) -> str:
        try:
            if not data.startswith("gcm:"):
                return data
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            key = self._get_key()
            if not key:
                return data
            raw = base64.urlsafe_b64decode(data[4:].encode("ascii"))
            nonce, cipher = raw[:12], raw[12:]
            return AESGCM(key).decrypt(nonce, cipher, None).decode("utf-8")
        except Exception:
            return data
