import socket
from typing import Dict, Any


class DNSLeakResolver:
    def resolve(self, hostname: str) -> Dict[str, Any]:
        result = {"hostname": hostname, "addresses": [], "leak_risk": "unknown", "status": "error"}
        if not hostname:
            result["message"] = "missing hostname"
            return result
        try:
            infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
            addresses = sorted({item[4][0] for item in infos})
            result.update({
                "addresses": addresses,
                "status": "resolved",
                "leak_risk": "local_resolver_used",
            })
            return result
        except Exception as e:
            result["message"] = str(e)
            return result
