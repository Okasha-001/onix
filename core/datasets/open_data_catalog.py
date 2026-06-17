"""
ONIX — Open Data Catalog
========================

A catalog of genuinely free, legal, openly-licensed datasets the operator can
download into ``datasets/`` with one action. On download, the file is
registered as **authorized** in ``sources_manifest.json``, so it immediately
becomes searchable through the LocalDatasetEngine (and OpenSanctions data is
picked up by the sanctions screen).

ONIX bundles none of this data — it only fetches open datasets on demand. The
download function takes an injectable ``fetch`` so it is fully testable offline.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

# Each entry is free + openly licensed. ``search_types`` are hints only.
CATALOG: list[dict] = [
    {
        "id": "tor_exit_nodes",
        "name": "Tor Exit Nodes (live)",
        "url": "https://raw.githubusercontent.com/SecOps-Institute/Tor-IP-Addresses/master/tor-exit-nodes.lst",
        "filename": "Tor_Exit_Nodes_Live.txt",
        "category": "network",
        "license": "Tor Project data via SecOps-Institute mirror — freely redistributable",
        "search_types": ["ip"],
    },
    {
        "id": "disposable_email_domains",
        "name": "Disposable Email Domains",
        "url": "https://raw.githubusercontent.com/disposable-email-domains/disposable-email-domains/master/disposable_email_blocklist.conf",
        "filename": "Disposable_Email_Domains_Live.txt",
        "category": "email",
        "license": "CC0 / public list",
        "search_types": ["email", "domain"],
    },
    {
        "id": "sms_spam_collection",
        "name": "SMS Spam Collection (UCI, 5.5K labelled real messages)",
        "url": "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip",
        "filename": "SMS_Spam_Collection.zip",
        "category": "training",
        "license": "UCI ML Repository — research/open use",
        "search_types": ["keyword"],
    },
    {
        "id": "cisa_kev",
        "name": "CISA Known Exploited Vulnerabilities",
        "url": "https://www.cisa.gov/sites/default/files/csv/known_exploited_vulnerabilities.csv",
        "filename": "CISA_KEV.csv",
        "category": "vulnerability",
        "license": "US Government — public domain",
        "search_types": ["keyword"],
    },
    {
        "id": "firehol_level1",
        "name": "FireHOL Level 1 (malicious IP ranges)",
        "url": "https://raw.githubusercontent.com/firehol/blocklist-ipsets/master/firehol_level1.netset",
        "filename": "FireHOL_Level1.netset",
        "category": "threat_ip",
        "license": "FireHOL — free",
        "search_types": ["ip"],
    },
    {
        "id": "hibp_breaches",
        "name": "HaveIBeenPwned Breach Metadata",
        "url": "https://haveibeenpwned.com/api/v3/breaches",
        "filename": "HIBP_Breaches.json",
        "category": "breach",
        "license": "HIBP breaches list — public, no key for the breach catalog",
        "search_types": ["breach", "keyword"],
    },
    {
        "id": "opensanctions_targets",
        "name": "OpenSanctions Targets (PEP & sanctions)",
        "url": "https://data.opensanctions.org/datasets/latest/default/targets.simple.csv",
        "filename": "opensanctions_targets.simple.csv",
        "category": "sanctions",
        "license": "CC-BY 4.0 (OpenSanctions)",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "ofac_sdn",
        "name": "OFAC SDN (US sanctions list)",
        "url": "https://www.treasury.gov/ofac/downloads/sdn.csv",
        "filename": "OFAC_SDN.csv",
        "category": "sanctions",
        "license": "US Treasury — public domain",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "feodo_c2_ips",
        "name": "Feodo Tracker — botnet C2 IPs",
        "url": "https://feodotracker.abuse.ch/downloads/ipblocklist.csv",
        "filename": "Feodo_C2_IPs.csv",
        "category": "threat_ip",
        "license": "abuse.ch — free for any use",
        "search_types": ["ip"],
    },
    {
        "id": "spamhaus_drop",
        "name": "Spamhaus DROP (hijacked netblocks)",
        "url": "https://www.spamhaus.org/drop/drop.txt",
        "filename": "Spamhaus_DROP.txt",
        "category": "threat_ip",
        "license": "Spamhaus — free, redistributable",
        "search_types": ["ip"],
    },
    {
        "id": "blocklist_de",
        "name": "Blocklist.de — attacking IPs",
        "url": "https://lists.blocklist.de/lists/all.txt",
        "filename": "Blocklist_de_All.txt",
        "category": "threat_ip",
        "license": "blocklist.de — free",
        "search_types": ["ip"],
    },
    {
        "id": "cins_badguys",
        "name": "CINS Army — poor-reputation IPs",
        "url": "https://cinsscore.com/list/ci-badguys.txt",
        "filename": "CINS_BadGuys.txt",
        "category": "threat_ip",
        "license": "CINS Score — free",
        "search_types": ["ip"],
    },
    {
        "id": "et_compromised_ips",
        "name": "Emerging Threats — compromised IPs",
        "url": "https://rules.emergingthreats.net/blockrules/compromised-ips.txt",
        "filename": "ET_Compromised_IPs.txt",
        "category": "threat_ip",
        "license": "Emerging Threats Open — free",
        "search_types": ["ip"],
    },
    {
        "id": "urlhaus_recent",
        "name": "URLhaus — recent malware URLs",
        "url": "https://urlhaus.abuse.ch/downloads/csv_recent/",
        "filename": "URLhaus_Recent.csv",
        "category": "threat_url",
        "license": "abuse.ch — free for any use",
        "search_types": ["domain", "url"],
    },
    {
        "id": "openphish_feed",
        "name": "OpenPhish — phishing URLs (community)",
        "url": "https://openphish.com/feed.txt",
        "filename": "OpenPhish_Feed.txt",
        "category": "threat_url",
        "license": "OpenPhish — free community feed",
        "search_types": ["domain", "url"],
    },
    {
        "id": "threatfox_iocs",
        "name": "ThreatFox — recent IOCs (IP/domain/URL)",
        "url": "https://threatfox.abuse.ch/export/csv/recent/",
        "filename": "ThreatFox_IOCs.csv",
        "category": "threat_intel",
        "license": "abuse.ch — free for any use",
        "search_types": ["ip", "domain", "url"],
    },
    {
        "id": "majestic_million",
        "name": "Majestic Million — top 1M domains",
        "url": "https://downloads.majestic.com/majestic_million.csv",
        "filename": "Majestic_Million.csv",
        "category": "domain_reputation",
        "license": "Majestic — free (CC BY 3.0)",
        "search_types": ["domain"],
    },
    {
        "id": "umbrella_top1m",
        "name": "Cisco Umbrella — top 1M domains",
        "url": "https://s3-us-west-1.amazonaws.com/umbrella-static/top-1m.csv.zip",
        "filename": "Umbrella_Top1M.csv.zip",
        "category": "domain_reputation",
        "license": "Cisco Umbrella — free",
        "search_types": ["domain"],
    },
    {
        "id": "geonames_cities15000",
        "name": "GeoNames — cities (population > 15k)",
        "url": "https://download.geonames.org/export/dump/cities15000.zip",
        "filename": "GeoNames_Cities15000.zip",
        "category": "geo",
        "license": "GeoNames — CC BY 4.0",
        "search_types": ["keyword", "person"],
    },
    {
        "id": "ipsum_threat_ips",
        "name": "IPsum — aggregated threat IPs",
        "url": "https://raw.githubusercontent.com/stamparm/ipsum/master/ipsum.txt",
        "filename": "IPsum_Threat_IPs.txt",
        "category": "threat_ip",
        "license": "IPsum (stamparm) — free",
        "search_types": ["ip"],
    },
    {
        "id": "dshield_block",
        "name": "SANS DShield — recommended block list",
        "url": "https://feeds.dshield.org/block.txt",
        "filename": "DShield_Block.txt",
        "category": "threat_ip",
        "license": "SANS ISC — free",
        "search_types": ["ip"],
    },
    {
        "id": "sslbl",
        "name": "abuse.ch SSL Blacklist",
        "url": "https://sslbl.abuse.ch/blacklist/sslblacklist.csv",
        "filename": "SSLBL.csv",
        "category": "threat_ip",
        "license": "abuse.ch — free for any use",
        "search_types": ["ip"],
    },
    {
        "id": "malwarebazaar_recent",
        "name": "MalwareBazaar — recent malware hashes",
        "url": "https://bazaar.abuse.ch/export/csv/recent/",
        "filename": "MalwareBazaar_Recent.csv",
        "category": "malware",
        "license": "abuse.ch — free for any use",
        "search_types": ["keyword"],
    },
    {
        "id": "notrack_malware",
        "name": "NoTrack — malware domains",
        "url": "https://gitlab.com/quidsup/notrack-blocklists/-/raw/master/notrack-malware.txt",
        "filename": "NoTrack_Malware_Domains.txt",
        "category": "threat_url",
        "license": "NoTrack — GPL/free",
        "search_types": ["domain"],
    },
    {
        "id": "phishing_db_active",
        "name": "Phishing.Database — active phishing domains",
        "url": "https://raw.githubusercontent.com/mitchellkrogza/Phishing.Database/master/phishing-domains-ACTIVE.txt",
        "filename": "Phishing_DB_Active.txt",
        "category": "threat_url",
        "license": "Phishing.Database — MIT",
        "search_types": ["domain"],
    },
    {
        "id": "stevenblack_hosts",
        "name": "StevenBlack hosts (ads + malware domains)",
        "url": "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
        "filename": "StevenBlack_Hosts.txt",
        "category": "threat_url",
        "license": "StevenBlack/hosts — MIT",
        "search_types": ["domain"],
    },
    {
        "id": "botvrij_domains",
        "name": "Botvrij — IOC domains",
        "url": "https://www.botvrij.eu/data/ioclist.domain",
        "filename": "Botvrij_Domains.txt",
        "category": "threat_url",
        "license": "Botvrij.eu (CIRCL) — free",
        "search_types": ["domain"],
    },
    {
        "id": "free_email_providers",
        "name": "Free email provider domains",
        "url": "https://raw.githubusercontent.com/willwhite/freemail/master/data/free.txt",
        "filename": "Free_Email_Providers.txt",
        "category": "email",
        "license": "freemail (willwhite) — MIT",
        "search_types": ["email", "domain"],
    },
    {
        "id": "public_suffix_list",
        "name": "Public Suffix List",
        "url": "https://publicsuffix.org/list/public_suffix_list.dat",
        "filename": "Public_Suffix_List.dat",
        "category": "reference",
        "license": "Mozilla PSL — MPL 2.0",
        "search_types": ["domain"],
    },
    {
        "id": "geonames_country_info",
        "name": "GeoNames — country info",
        "url": "https://download.geonames.org/export/dump/countryInfo.txt",
        "filename": "GeoNames_CountryInfo.txt",
        "category": "geo",
        "license": "GeoNames — CC BY 4.0",
        "search_types": ["keyword"],
    },
    {
        "id": "ip2asn_v4",
        "name": "IP-to-ASN database (iptoasn.com)",
        "url": "https://iptoasn.com/data/ip2asn-v4.tsv.gz",
        "filename": "IP2ASN_v4.tsv.gz",
        "category": "network",
        "license": "iptoasn.com — free",
        "search_types": ["ip"],
    },
    {
        "id": "census_surnames",
        "name": "US Census surnames (2010)",
        "url": "https://www2.census.gov/topics/genealogy/2010surnames/names.zip",
        "filename": "US_Census_Surnames_2010.zip",
        "category": "reference",
        "license": "US Census Bureau — public domain",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "feodo_aggressive",
        "name": "Feodo Tracker — aggressive IP blocklist",
        "url": "https://feodotracker.abuse.ch/downloads/ipblocklist_aggressive.csv",
        "filename": "Feodo_Aggressive.csv",
        "category": "threat_ip",
        "license": "abuse.ch — free for any use",
        "search_types": ["ip"],
    },
    {
        "id": "binary_defense",
        "name": "Binary Defense — artillery banlist",
        "url": "https://www.binarydefense.com/banlist.txt",
        "filename": "BinaryDefense_Banlist.txt",
        "category": "threat_ip",
        "license": "Binary Defense — free",
        "search_types": ["ip"],
    },
    {
        "id": "exploitdb",
        "name": "Exploit-DB — exploits index",
        "url": "https://gitlab.com/exploit-database/exploitdb/-/raw/main/files_exploits.csv",
        "filename": "ExploitDB.csv",
        "category": "vulnerability",
        "license": "Exploit-DB (OffSec) — GPLv2",
        "search_types": ["keyword"],
    },
    {
        "id": "uk_hmt_sanctions",
        "name": "UK HMT/OFSI consolidated sanctions",
        "url": "https://ofsistorage.blob.core.windows.net/publishlive/2022format/ConList.csv",
        "filename": "UK_HMT_Sanctions.csv",
        "category": "sanctions",
        "license": "UK gov — Open Government Licence",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "opensanctions_peps",
        "name": "OpenSanctions — Politically Exposed Persons",
        "url": "https://data.opensanctions.org/datasets/latest/peps/targets.simple.csv",
        "filename": "OpenSanctions_PEPs.simple.csv",
        "category": "sanctions",
        "license": "CC-BY 4.0 (OpenSanctions)",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "opensanctions_debarment",
        "name": "OpenSanctions — debarment list",
        "url": "https://data.opensanctions.org/datasets/latest/debarment/targets.simple.csv",
        "filename": "OpenSanctions_Debarment.simple.csv",
        "category": "sanctions",
        "license": "CC-BY 4.0 (OpenSanctions)",
        "search_types": ["person", "keyword"],
    },
    {
        "id": "ieee_oui",
        "name": "IEEE OUI — MAC address vendors",
        "url": "https://standards-oui.ieee.org/oui/oui.csv",
        "filename": "IEEE_OUI.csv",
        "category": "network",
        "license": "IEEE registry — public",
        "search_types": ["keyword"],
    },
    {
        "id": "nicknames",
        "name": "Common name → nickname map",
        "url": "https://raw.githubusercontent.com/carltonnorthern/nicknames/master/names.csv",
        "filename": "Nicknames.csv",
        "category": "reference",
        "license": "carltonnorthern/nicknames — Apache-2.0",
        "search_types": ["person"],
    },
    {
        "id": "iana_tlds",
        "name": "IANA — valid top-level domains",
        "url": "https://data.iana.org/TLD/tlds-alpha-by-domain.txt",
        "filename": "IANA_TLDs.txt",
        "category": "reference",
        "license": "IANA — public",
        "search_types": ["domain"],
    },
    {
        "id": "country_codes",
        "name": "Country codes (ISO / datahub)",
        "url": "https://raw.githubusercontent.com/datasets/country-codes/master/data/country-codes.csv",
        "filename": "Country_Codes.csv",
        "category": "reference",
        "license": "datahub — PDDL/public",
        "search_types": ["keyword"],
    },
    {
        "id": "openflights_airports",
        "name": "OpenFlights — airports",
        "url": "https://raw.githubusercontent.com/jpatokal/openflights/master/data/airports.dat",
        "filename": "OpenFlights_Airports.dat",
        "category": "geo",
        "license": "OpenFlights — ODbL",
        "search_types": ["keyword"],
    },
    {
        "id": "geonames_admin1",
        "name": "GeoNames — admin1 region codes",
        "url": "https://download.geonames.org/export/dump/admin1CodesASCII.txt",
        "filename": "GeoNames_Admin1.txt",
        "category": "geo",
        "license": "GeoNames — CC BY 4.0",
        "search_types": ["keyword"],
    },
]

_BY_ID = {e["id"]: e for e in CATALOG}


class OpenDataCatalog:
    def __init__(self, dataset_dir: str = "datasets", manifest_name: str = "sources_manifest.json"):
        self.dataset_dir = Path(dataset_dir)
        self.dataset_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.dataset_dir / manifest_name

    def list_sources(self) -> list[dict]:
        """Catalog with a ``downloaded`` flag per entry."""
        out = []
        for e in CATALOG:
            out.append({**e, "downloaded": (self.dataset_dir / e["filename"]).exists()})
        return out

    def download(self, entry_id: str, fetch=None) -> dict:
        """Fetch an open dataset and register it as authorized.

        ``fetch(url) -> bytes`` is injectable for tests; defaults to httpx.
        """
        entry = _BY_ID.get(entry_id)
        if not entry:
            return {"status": "error", "title": f"Unknown dataset: {entry_id}"}

        fetch = fetch or self._default_fetch
        try:
            data = fetch(entry["url"])
        except Exception as exc:
            return {"status": "error", "title": f"Download failed: {entry['name']}",
                    "description": str(exc)}
        if not data:
            return {"status": "error", "title": f"Empty download: {entry['name']}"}

        path = self.dataset_dir / entry["filename"]
        path.write_bytes(data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8"))
        self._register(entry)
        return {
            "status": "found",
            "title": f"Downloaded & authorized: {entry['name']}",
            "description": f"{len(data)} bytes -> {entry['filename']} (license: {entry['license']})",
            "raw_data": {"filename": entry["filename"], "category": entry["category"]},
        }

    # ------------------------------------------------------------------ #
    def _register(self, entry: dict) -> None:
        manifest, wrapper = self._load_manifest()
        manifest[entry["filename"]] = {
            "name": entry["name"],
            "authorized": True,
            "category": entry["category"],
            "license": entry["license"],
            "source_url": entry["url"],
            "provenance": f"Downloaded via ONIX Open Data Catalog on "
                          f"{datetime.now(timezone.utc).date().isoformat()}.",
            "redact_pii": False,
        }
        self._save_manifest(manifest, wrapper)

    def _load_manifest(self) -> tuple[dict, bool]:
        """Return (datasets_dict, wrapped) where wrapped means {'datasets': {...}}."""
        if not self.manifest_path.exists():
            return {}, True
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return {}, True
        if isinstance(data, dict) and "datasets" in data and isinstance(data["datasets"], dict):
            return data["datasets"], True
        return (data if isinstance(data, dict) else {}), False

    def _save_manifest(self, datasets: dict, wrapped: bool) -> None:
        payload = {"datasets": datasets} if wrapped else datasets
        self.manifest_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    @staticmethod
    def _default_fetch(url: str) -> bytes:
        import httpx

        with httpx.Client(timeout=60, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.content
