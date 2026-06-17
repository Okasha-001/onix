"""
ONIX — Hash Analyzer
Analyze file hashes and detect hash types:
  VirusTotal lookup, hash type identification, malware check
"""
import time
import re
import hashlib
import httpx


class HashAnalyzer:
    """File hash analysis and reputation checking."""

    HASH_TYPES = {
        32: "MD5",
        40: "SHA-1",
        64: "SHA-256",
        128: "SHA-512",
    }

    def analyze(self, hash_input: str, api_keys: dict = None, callback=None) -> list[dict]:
        hash_input = hash_input.strip().lower()
        api_keys = api_keys or {}
        results = []
        steps = [
            ("Hash Identification", lambda: self._identify(hash_input)),
            ("VirusTotal", lambda: self._virustotal(hash_input, api_keys.get("virustotal"))),
            ("Hash Generation", lambda: self._generate_info(hash_input)),
            ("Known Hash DBs", lambda: self._known_db_links(hash_input)),
        ]
        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, len(steps))
            try:
                result = func()
                if result:
                    if isinstance(result, list):
                        results.extend(result)
                    else:
                        results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e), "response_time": "error",
                })
        return results

    def _identify(self, hash_input: str) -> dict:
        # Check if it's actually a hash
        if not re.match(r'^[a-f0-9]+$', hash_input):
            # Maybe it's a plaintext to hash
            hashes = {
                "MD5": hashlib.md5(hash_input.encode()).hexdigest(),
                "SHA-1": hashlib.sha1(hash_input.encode()).hexdigest(),
                "SHA-256": hashlib.sha256(hash_input.encode()).hexdigest(),
                "SHA-512": hashlib.sha512(hash_input.encode()).hexdigest(),
            }
            desc = " | ".join(f"{k}: {v[:16]}..." for k, v in hashes.items())
            return {
                "source": "Hash Generator", "url": "", "status": "found",
                "title": f"Generated hashes for: {hash_input[:30]}",
                "description": desc,
                "response_time": "0.01s",
                "extra": {"hashes": hashes, "input_type": "plaintext"},
            }

        hash_type = self.HASH_TYPES.get(len(hash_input), "Unknown")
        return {
            "source": "Hash Identification", "url": "", "status": "found",
            "title": f"Hash Type: {hash_type} ({len(hash_input)} chars)",
            "description": f"Hash: {hash_input}",
            "response_time": "0.01s",
            "extra": {"hash_type": hash_type, "length": len(hash_input)},
        }

    def _virustotal(self, hash_input: str, api_key: str = None) -> dict:
        if not re.match(r'^[a-f0-9]+$', hash_input):
            return None
        if not api_key:
            return {
                "source": "VirusTotal", "url": f"https://www.virustotal.com/gui/file/{hash_input}",
                "status": "unknown", "title": f"VirusTotal: Analyze hash",
                "description": "Add VirusTotal API key for automated hash analysis",
                "response_time": "N/A",
                "verification": "manual_review",
            }
        try:
            url = f"https://www.virustotal.com/api/v3/files/{hash_input}"
            headers = {"x-apikey": api_key, "accept": "application/json"}
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers=headers)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json().get("data", {}).get("attributes", {})
                stats = data.get("last_analysis_stats", {})
                malicious = stats.get("malicious", 0)
                suspicious = stats.get("suspicious", 0)
                harmless = stats.get("harmless", 0)
                undetected = stats.get("undetected", 0)
                total = malicious + suspicious + harmless + undetected
                names = data.get("meaningful_name", data.get("type_description", "N/A"))
                return {
                    "source": "VirusTotal", "url": f"https://www.virustotal.com/gui/file/{hash_input}",
                    "status": "found",
                    "title": f"VT: {malicious}/{total} malicious | {names}",
                    "description": (
                        f"Malicious: {malicious} | Suspicious: {suspicious} | "
                        f"Harmless: {harmless} | Undetected: {undetected} | "
                        f"Size: {data.get('size', 'N/A')} bytes | "
                        f"Type: {data.get('type_description', 'N/A')}"
                    ),
                    "response_time": f"{elapsed}s",
                    "extra": {"malicious": malicious, "total": total},
                }
            elif resp.status_code == 404:
                return {
                    "source": "VirusTotal", "url": f"https://www.virustotal.com/gui/file/{hash_input}",
                    "status": "not_found", "title": "Hash not found in VirusTotal",
                    "response_time": f"{elapsed}s",
                }
        except Exception as e:
            return {"source": "VirusTotal", "url": "", "status": "error",
                    "title": "VirusTotal check failed", "error": str(e), "response_time": "error"}

    def _generate_info(self, hash_input: str) -> dict:
        if re.match(r'^[a-f0-9]+$', hash_input):
            return None
        # Already handled in _identify for plaintext
        return None

    def _known_db_links(self, hash_input: str) -> list:
        if not re.match(r'^[a-f0-9]+$', hash_input):
            return []
        return [
            {"source": "VirusTotal Link", "url": f"https://www.virustotal.com/gui/file/{hash_input}",
             "status": "unknown", "title": f"VirusTotal: {hash_input[:16]}...",
             "description": "Manual lookup link", "response_time": "N/A", "verification": "manual_review"},
            {"source": "Hybrid Analysis", "url": f"https://www.hybrid-analysis.com/search?query={hash_input}",
             "status": "unknown", "title": f"Hybrid Analysis: Search hash",
             "description": "Manual lookup link", "response_time": "N/A", "verification": "manual_review"},
            {"source": "MalwareBazaar", "url": f"https://bazaar.abuse.ch/browse.php?search=sha256:{hash_input}",
             "status": "unknown", "title": f"MalwareBazaar: Search hash",
             "description": "Manual lookup link", "response_time": "N/A", "verification": "manual_review"},
        ]
