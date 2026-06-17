"""
ONIX — Authentication & Security
Password hashing, session management, and access control
"""
import hashlib
import json
from pathlib import Path
from core.config.settings import DATA_DIR


class Auth:
    _creds_file = DATA_DIR / ".credentials"

    def is_configured(self) -> bool:
        return self._creds_file.exists()

    def setup_password(self, password: str) -> bool:
        try:
            import bcrypt
            hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
            self._creds_file.write_bytes(hashed)
            return True
        except ImportError:
            h = hashlib.sha256(password.encode()).hexdigest()
            self._creds_file.write_text(h)
            return True

    def verify_password(self, password: str) -> bool:
        if not self.is_configured():
            return True
        try:
            import bcrypt
            stored = self._creds_file.read_bytes()
            return bcrypt.checkpw(password.encode(), stored)
        except ImportError:
            h = hashlib.sha256(password.encode()).hexdigest()
            return self._creds_file.read_text() == h
