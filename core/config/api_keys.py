"""
API Keys Manager — secure, optional storage with graceful degradation support.
"""
import base64
import json
import logging
import os
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# Legacy / UI names map to canonical service ids
SERVICE_ALIASES = {
    "hibp": "haveibeenpwned",
    "haveibeenpwned": "haveibeenpwned",
}


class APIKeyManager:
    """Manages optional API keys; all features work without them."""

    SERVICES = {
        "virustotal": {
            "name": "VirusTotal",
            "url": "https://www.virustotal.com/gui/my-apikey",
            "free_tier": "500 requests/day",
            "used_for": ["ip", "domain", "url", "hash"],
            "alternative": "URLhaus (free, no key)",
            "optional": True,
        },
        "shodan": {
            "name": "Shodan",
            "url": "https://account.shodan.io/",
            "free_tier": "100 queries/month",
            "used_for": ["ip", "domain"],
            "alternative": "Shodan InternetDB (free, no key)",
            "optional": True,
        },
        "abuseipdb": {
            "name": "AbuseIPDB",
            "url": "https://www.abuseipdb.com/api",
            "free_tier": "1,000 checks/day",
            "used_for": ["ip"],
            "alternative": "Shodan InternetDB (free, no key)",
            "optional": True,
        },
        "haveibeenpwned": {
            "name": "HaveIBeenPwned",
            "url": "https://haveibeenpwned.com/API/Key",
            "free_tier": "Paid API key",
            "used_for": ["email"],
            "alternative": "XposedOrNot API (free, no key)",
            "optional": True,
        },
        "hunter": {
            "name": "Hunter.io",
            "url": "https://hunter.io/api-keys",
            "free_tier": "25 requests/month",
            "used_for": ["email", "domain"],
            "alternative": "Email format guessing",
            "optional": True,
        },
        "numverify": {
            "name": "NumVerify",
            "url": "https://numverify.com/product",
            "free_tier": "100 requests/month",
            "used_for": ["phone"],
            "alternative": "phonenumbers library (local)",
            "optional": True,
        },
        "newsapi": {
            "name": "NewsAPI",
            "url": "https://newsapi.org/register",
            "free_tier": "100 requests/day",
            "used_for": ["keyword"],
            "alternative": "DuckDuckGo search (free)",
            "optional": True,
        },
        "intelx": {
            "name": "Intelligence X",
            "url": "https://intelx.io/account?tab=developer",
            "free_tier": "Limited free tier",
            "used_for": ["keyword", "email", "domain"],
            "alternative": "Public search engines",
            "optional": True,
        },
        "censys": {
            "name": "Censys",
            "url": "https://search.censys.io/account/api",
            "free_tier": "250 queries/month",
            "used_for": ["ip", "domain"],
            "alternative": "Shodan InternetDB (free, no key)",
            "optional": True,
        },
        "etherscan": {
            "name": "Etherscan",
            "url": "https://etherscan.io/apis",
            "free_tier": "5 calls/second",
            "used_for": ["crypto"],
            "alternative": "Public blockchain explorers",
            "optional": True,
        },
        "github": {
            "name": "GitHub",
            "url": "https://github.com/settings/tokens",
            "free_tier": "Rate limits apply",
            "used_for": ["email", "username"],
            "alternative": "Unauthenticated API (lower limits)",
            "optional": True,
        },
        "openai": {
            "name": "OpenAI",
            "url": "https://platform.openai.com/api-keys",
            "free_tier": "Pay per use",
            "used_for": ["keyword"],
            "alternative": "spaCy / Ollama (local)",
            "optional": True,
        },
    }

    def __init__(self, keys_file: str = None, encryption_key: bytes = None):
        self._file = Path(keys_file or os.path.join(
            os.path.expanduser("~"), ".onix", "api_keys.json"
        ))
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._encryption_key = encryption_key or self._load_or_generate_encryption_key()
        self._keys = self._load()

    def _canonical_service(self, service: str) -> str:
        return SERVICE_ALIASES.get(service, service)

    def _load_or_generate_encryption_key(self) -> bytes:
        key_file = self._file.parent / ".encryption_key"
        if key_file.exists():
            try:
                return key_file.read_bytes()
            except Exception as exc:
                logger.warning("Failed to load encryption key: %s", exc)

        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            key = AESGCM.generate_key(bit_length=256)
            key_file.write_bytes(key)
            try:
                key_file.chmod(0o600)
            except OSError:
                pass
            logger.info("Generated encryption key for API key storage")
            return key
        except ImportError:
            logger.warning("cryptography not installed; API keys use base64 encoding only")
            return base64.b64encode(os.urandom(32))

    def _encrypt(self, data: str) -> bytes:
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            aesgcm = AESGCM(self._encryption_key)
            nonce = os.urandom(12)
            ciphertext = aesgcm.encrypt(nonce, data.encode("utf-8"), None)
            return b"ENC1" + nonce + ciphertext
        except ImportError:
            return b"B64:" + base64.b64encode(data.encode("utf-8"))

    def _decrypt(self, data: bytes) -> str:
        if data.startswith(b"ENC1"):
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            payload = data[4:]
            nonce, ciphertext = payload[:12], payload[12:]
            aesgcm = AESGCM(self._encryption_key)
            return aesgcm.decrypt(nonce, ciphertext, None).decode("utf-8")
        if data.startswith(b"B64:"):
            return base64.b64decode(data[4:]).decode("utf-8")
        raise ValueError("Unknown encryption format")

    def _load(self) -> Dict[str, str]:
        if not self._file.exists():
            return {}

        raw = self._file.read_bytes()
        if not raw.strip():
            return {}

        try:
            return json.loads(self._decrypt(raw))
        except Exception:
            pass

        try:
            keys = json.loads(raw.decode("utf-8"))
            if isinstance(keys, dict):
                self._keys = {k: str(v) for k, v in keys.items() if v}
                self._save()
                logger.info("Migrated plaintext API keys to encrypted storage")
                return dict(self._keys)
        except Exception as exc:
            logger.error("Failed to load API keys: %s", exc)
        return {}

    def _save(self):
        try:
            payload = json.dumps(self._keys, indent=2)
            encrypted = self._encrypt(payload)
            self._file.write_bytes(encrypted)
            try:
                self._file.chmod(0o600)
            except OSError:
                pass
        except Exception as exc:
            logger.error("Failed to save API keys: %s", exc)

    def save(self, service: str, key: str):
        service = self._canonical_service(service)
        if not key or not str(key).strip():
            self._keys.pop(service, None)
        else:
            self._keys[service] = str(key).strip()
        self._save()

    def get(self, service: str) -> str:
        service = self._canonical_service(service)
        env_key = os.environ.get(f"ONIX_{service.upper()}_KEY")
        if env_key:
            return env_key.strip()
        if service == "haveibeenpwned":
            return self._keys.get("haveibeenpwned", "") or self._keys.get("hibp", "")
        return self._keys.get(service, "")

    def get_all(self) -> Dict[str, str]:
        keys = {k: v for k, v in self._keys.items() if v}
        for service in self.SERVICES:
            value = self.get(service)
            if value:
                keys[service] = value
        if keys.get("haveibeenpwned") and "hibp" not in keys:
            keys["hibp"] = keys["haveibeenpwned"]
        return keys

    def get_for_search_type(self, search_type: str) -> Dict[str, str]:
        result = {}
        for service, info in self.SERVICES.items():
            if search_type in info["used_for"]:
                key = self.get(service)
                if key:
                    result[service] = key
        if result.get("haveibeenpwned"):
            result.setdefault("hibp", result["haveibeenpwned"])
        return result

    def get_missing_keys(self, search_type: str) -> list:
        missing = []
        for service, info in self.SERVICES.items():
            if search_type in info["used_for"] and not self.get(service):
                missing.append({
                    "service": service,
                    "name": info["name"],
                    "url": info["url"],
                    "free_tier": info["free_tier"],
                    "alternative": info.get("alternative", ""),
                    "optional": info.get("optional", True),
                })
        return missing

    def get_service_info(self, service: str) -> Optional[Dict]:
        return self.SERVICES.get(self._canonical_service(service))

    def is_configured(self, service: str) -> bool:
        return bool(self.get(service))

    def clear(self, service: str):
        service = self._canonical_service(service)
        self._keys.pop(service, None)
        if service == "haveibeenpwned":
            self._keys.pop("hibp", None)
        self._save()

    def clear_all(self):
        self._keys.clear()
        self._save()


api_key_manager = APIKeyManager()
