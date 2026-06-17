"""
ONIX — Network & Infrastructure Intelligence Models
===================================================

A pure (no-network) model family that synthesizes ONIX's IP/domain collection
(ip-api, RIPEstat, Shodan InternetDB, RDAP, DNS, reverse-DNS, …) into
infrastructure intelligence: the ASN(s) an entity sits on, the hosting/cloud
provider, exposed services (ports), CDN, mail infrastructure and DNS provider —
the attribution layer an analyst reads off a domain/IP search.

Payload: ``{"results": [...], "target": ...}`` (a bare list/string also work).
Extraction is generic over result text + ``raw_data`` so it works regardless of
which source produced the row.
"""
from __future__ import annotations

import re
from collections import Counter

from core.ai.analyzers import BaseAnalyzer

_HOSTING = {
    "amazonaws": "AWS", "amazon": "AWS", " aws": "AWS", "ec2": "AWS",
    "google cloud": "Google Cloud", "1e100": "Google Cloud", "gce": "Google Cloud",
    "microsoft": "Azure", "azure": "Azure", "cloudflare": "Cloudflare", "ovh": "OVH",
    "digitalocean": "DigitalOcean", "hetzner": "Hetzner", "linode": "Linode/Akamai",
    "akamai": "Akamai", "fastly": "Fastly", "godaddy": "GoDaddy", "namecheap": "Namecheap",
    "oracle": "Oracle Cloud", "alibaba": "Alibaba Cloud", "vultr": "Vultr",
    "leaseweb": "Leaseweb", "contabo": "Contabo", "scaleway": "Scaleway",
    "digital ocean": "DigitalOcean",
}
_CDN = {
    "cloudflare": "Cloudflare", "akamai": "Akamai", "fastly": "Fastly",
    "cloudfront": "Amazon CloudFront", "incapsula": "Imperva Incapsula",
    "sucuri": "Sucuri", "stackpath": "StackPath", "bunnycdn": "BunnyCDN",
    "keycdn": "KeyCDN", "edgecast": "Edgecast",
}
_DNS_PROV = {
    "cloudflare": "Cloudflare", "awsdns": "AWS Route 53", "googledomains": "Google",
    "domaincontrol": "GoDaddy", "nsone": "NS1", "dnsmadeeasy": "DNS Made Easy",
    "registrar-servers": "Namecheap", "azure-dns": "Azure DNS", "dnsimple": "DNSimple",
}
_MAIL_PROV = {
    "aspmx.l.google": "Google Workspace", "googlemail": "Google Workspace",
    "protection.outlook": "Microsoft 365", "outlook": "Microsoft 365",
    "pphosted": "Proofpoint", "mimecast": "Mimecast", "zoho": "Zoho",
    "mailgun": "Mailgun", "sendgrid": "SendGrid", "amazonses": "Amazon SES",
    "messagelabs": "Symantec.cloud",
}
_PORT_SVC = {
    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 80: "HTTP", 110: "POP3",
    143: "IMAP", 443: "HTTPS", 445: "SMB", 587: "SMTP", 993: "IMAPS", 995: "POP3S",
    1433: "MSSQL", 3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL", 5900: "VNC",
    6379: "Redis", 8080: "HTTP-alt", 8443: "HTTPS-alt", 27017: "MongoDB",
    9200: "Elasticsearch", 11211: "Memcached", 2375: "Docker",
}
_ASN = re.compile(r"\bAS(\d{2,6})\b")
_NS = re.compile(r"\b((?:ns\d*|dns\d*|nameserver)[.\-][a-z0-9.\-]+\.[a-z]{2,})\b", re.I)


def _results(payload):
    if isinstance(payload, dict):
        r = payload.get("results")
        return r if isinstance(r, list) else [payload]
    if isinstance(payload, list):
        return payload
    return [{"description": str(payload or "")}]


def _blob(results) -> str:
    parts = []
    for r in results:
        if isinstance(r, dict):
            parts += [str(r.get(k, "")) for k in ("title", "description", "value", "url", "source")]
            rd = r.get("raw_data")
            if isinstance(rd, dict):
                parts += [f"{k}={v}" for k, v in rd.items()]
    return " ".join(parts)


def _raw_dicts(results):
    return [r.get("raw_data") for r in results
            if isinstance(r, dict) and isinstance(r.get("raw_data"), dict)]


def _match_map(blob_low: str, mapping: dict) -> Counter:
    hits: Counter = Counter()
    for needle, name in mapping.items():
        if needle in blob_low:
            hits[name] += 1
    return hits


def _ports(results) -> set:
    ports: set[int] = set()
    for rd in _raw_dicts(results):
        v = rd.get("ports")
        if isinstance(v, (list, tuple)):
            for p in v:
                try:
                    ports.add(int(p))
                except Exception:
                    pass
    for m in re.finditer(r"\b(?:port|tcp|udp)[ /:]*?(\d{1,5})\b", _blob(results), re.I):
        p = int(m.group(1))
        if 0 < p <= 65535:
            ports.add(p)
    return ports


class InfraBase(BaseAnalyzer):
    task = "infrastructure"
    category = "infrastructure"


class ASNProfile(InfraBase):
    id = "asn_profile"
    name_en = "ASN Profile"
    name_ar = "تحليل الـ ASN"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        asns = Counter(f"AS{m}" for m in _ASN.findall(_blob(results)))
        for rd in _raw_dicts(results):
            for k in ("asn", "as", "as_number"):
                if rd.get(k):
                    val = str(rd[k]).upper()
                    asns[val if val.startswith("AS") else f"AS{re.sub(r'[^0-9]', '', val)}"] += 1
        asns.pop("AS", None)
        if not asns:
            return self._result("No ASN detected", "No autonomous-system number in the results.",
                                {"asns": []}, status="not_found")
        ranked = asns.most_common(10)
        return self._result(
            f"{len(asns)} ASN(s); primary {ranked[0][0]}",
            ", ".join(f"{a} ({n})" for a, n in ranked[:6]),
            {"asns": [{"asn": a, "mentions": n} for a, n in ranked]},
        )


class HostingProvider(InfraBase):
    id = "hosting_provider"
    name_en = "Hosting Provider"
    name_ar = "مزوّد الاستضافة"

    def analyze(self, payload) -> dict:
        hits = _match_map(_blob(_results(payload)).lower(), _HOSTING)
        if not hits:
            return self._result("No hosting provider identified", "No known cloud/host signature.",
                                {"providers": []}, status="not_found")
        ranked = hits.most_common(6)
        return self._result(
            f"Hosting: {ranked[0][0]}" + (f" (+{len(ranked) - 1})" if len(ranked) > 1 else ""),
            ", ".join(f"{p} ({n})" for p, n in ranked),
            {"providers": [{"provider": p, "signals": n} for p, n in ranked]},
        )


class OpenServices(InfraBase):
    id = "open_services"
    name_en = "Open Services / Ports"
    name_ar = "المنافذ والخدمات المكشوفة"

    def analyze(self, payload) -> dict:
        ports = sorted(_ports(_results(payload)))
        if not ports:
            return self._result("No exposed ports found", "No port/service data in the results.",
                                {"ports": []}, status="not_found")
        services = [{"port": p, "service": _PORT_SVC.get(p, "unknown")} for p in ports]
        risky = [s for s in services if s["service"] in
                 ("Telnet", "RDP", "VNC", "Redis", "MongoDB", "Elasticsearch", "Memcached", "Docker", "MSSQL")]
        desc = ", ".join(f"{s['port']}/{s['service']}" for s in services[:12])
        if risky:
            desc += " | RISKY: " + ", ".join(f"{s['port']}/{s['service']}" for s in risky[:6])
        return self._result(
            f"{len(ports)} exposed port(s)" + (f", {len(risky)} sensitive" if risky else ""),
            desc,
            {"ports": services, "sensitive": risky},
        )


class CDNDetection(InfraBase):
    id = "cdn_detection"
    name_en = "CDN Detection"
    name_ar = "كشف الـ CDN"

    def analyze(self, payload) -> dict:
        hits = _match_map(_blob(_results(payload)).lower(), _CDN)
        if not hits:
            return self._result("No CDN detected", "No CDN signature in the results.",
                                {"cdn": []}, status="not_found")
        ranked = hits.most_common(4)
        return self._result(
            f"CDN: {ranked[0][0]}",
            ", ".join(p for p, _ in ranked),
            {"cdn": [p for p, _ in ranked]},
        )


class MailInfrastructure(InfraBase):
    id = "mail_infrastructure"
    name_en = "Mail Infrastructure"
    name_ar = "بنية البريد"

    def analyze(self, payload) -> dict:
        blob = _blob(_results(payload))
        low = blob.lower()
        provider = _match_map(low, _MAIL_PROV)
        auth = []
        for tok, label in (("v=spf1", "SPF"), ("dmarc", "DMARC"), ("dkim", "DKIM"), ("mx ", "MX")):
            if tok in low:
                auth.append(label)
        if not provider and not auth:
            return self._result("No mail infrastructure found", "No MX/SPF/DMARC/provider signal.",
                                {"provider": [], "auth": []}, status="not_found")
        prov = [p for p, _ in provider.most_common(4)]
        return self._result(
            f"Mail: {prov[0] if prov else 'unknown provider'}; auth: {', '.join(auth) or 'none'}",
            f"Provider(s): {', '.join(prov) or 'n/a'}. Authentication present: {', '.join(auth) or 'none'}.",
            {"provider": prov, "auth": auth},
        )


class NameserverAnalysis(InfraBase):
    id = "nameserver_analysis"
    name_en = "Nameserver Analysis"
    name_ar = "تحليل خوادم الأسماء"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        ns = set()
        for rd in _raw_dicts(results):
            for k in ("ns", "nameservers", "name_servers"):
                v = rd.get(k)
                if isinstance(v, (list, tuple)):
                    ns.update(str(x).lower().rstrip(".") for x in v)
                elif isinstance(v, str):
                    ns.add(v.lower().rstrip("."))
        ns.update(m.lower() for m in _NS.findall(_blob(results)))
        ns = {n for n in ns if "." in n}
        if not ns:
            return self._result("No nameservers found", "No NS records in the results.",
                                {"nameservers": []}, status="not_found")
        prov = _match_map(" ".join(ns), _DNS_PROV)
        provider = prov.most_common(1)[0][0] if prov else "unknown"
        return self._result(
            f"{len(ns)} nameserver(s); DNS provider: {provider}",
            ", ".join(sorted(ns)[:6]),
            {"nameservers": sorted(ns)[:20], "dns_provider": provider},
        )


class InfraSummary(InfraBase):
    id = "infra_summary"
    name_en = "Infrastructure Summary"
    name_ar = "ملخّص البنية التحتية"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        blob_low = _blob(results).lower()
        asns = Counter(f"AS{m}" for m in _ASN.findall(_blob(results)))
        host = _match_map(blob_low, _HOSTING)
        cdn = _match_map(blob_low, _CDN)
        ports = _ports(results)
        if not (asns or host or cdn or ports):
            return self._result("No infrastructure signal", "No ASN/host/CDN/port data found.",
                                {}, status="not_found")
        host_name = host.most_common(1)[0][0] if host else "unknown"
        return self._result(
            f"Infra: {len(asns)} ASN(s), host {host_name}, "
            f"{'CDN ' + cdn.most_common(1)[0][0] if cdn else 'no CDN'}, {len(ports)} port(s)",
            f"Primary ASN {asns.most_common(1)[0][0] if asns else 'n/a'}; "
            f"hosting {host_name}; exposed ports {len(ports)}.",
            {"asns": [a for a, _ in asns.most_common(5)], "hosting": host_name,
             "cdn": [c for c, _ in cdn.most_common(3)], "ports": sorted(ports)[:20]},
        )


ANALYZERS = [
    ASNProfile,
    HostingProvider,
    OpenServices,
    CDNDetection,
    MailInfrastructure,
    NameserverAnalysis,
    InfraSummary,
]
