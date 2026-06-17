"""
ONIX — Cryptocurrency Intelligence Analyzer
Bitcoin/Ethereum address analysis:
  Validation, balance, transactions, risk scoring
"""
import time
import re
import hashlib
import httpx
import random
from core.config.settings import USER_AGENTS


class CryptoAnalyzer:
    """Cryptocurrency address intelligence."""

    def analyze(self, address: str, api_keys: dict = None, callback=None) -> list[dict]:
        address = address.strip()
        api_keys = api_keys or {}
        results = []
        # Detect crypto type
        crypto_type = self._detect_type(address)
        steps = [
            ("Address Validation", lambda: self._validate(address, crypto_type)),
        ]
        if crypto_type == "bitcoin":
            steps.extend([
                ("Bitcoin Balance", lambda: self._btc_balance(address)),
                ("Bitcoin Balance (Blockstream)", lambda: self._btc_balance_blockstream(address)),
                ("Bitcoin Transactions", lambda: self._btc_transactions(address)),
                ("Bitcoin Explorer", lambda: self._btc_explorer_links(address)),
            ])
        elif crypto_type == "ethereum":
            # Keyless by default (Blockscout + ENS); Etherscan key is an optional bonus.
            steps.extend([
                ("Ethereum Balance", lambda: self._eth_balance_keyless(address)),
                ("ENS Name", lambda: self._ens_resolve(address)),
                ("Ethereum Explorer", lambda: self._eth_explorer_links(address)),
            ])
            if api_keys.get("etherscan"):
                steps.append(("Ethereum Transactions",
                              lambda: self._eth_transactions(address, api_keys.get("etherscan"))))
        else:
            steps.append(("Explorer Links", lambda: self._generic_links(address)))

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

    def _detect_type(self, address: str) -> str:
        """Detect cryptocurrency type from address format."""
        # Bitcoin: starts with 1, 3, or bc1
        if re.match(r'^(1|3)[a-km-zA-HJ-NP-Z1-9]{25,34}$', address):
            return "bitcoin"
        if re.match(r'^bc1[a-z0-9]{39,59}$', address):
            return "bitcoin"
        # Ethereum: starts with 0x, 42 chars
        if re.match(r'^0x[0-9a-fA-F]{40}$', address):
            return "ethereum"
        return "unknown"

    def _validate(self, address: str, crypto_type: str) -> dict:
        type_names = {"bitcoin": "₿ Bitcoin", "ethereum": "Ξ Ethereum", "unknown": "❓ Unknown"}
        desc = f"Type: {type_names.get(crypto_type, 'Unknown')} | Address: {address}"
        if crypto_type == "bitcoin":
            if address.startswith("1"):
                desc += " | Format: P2PKH (Legacy)"
            elif address.startswith("3"):
                desc += " | Format: P2SH"
            elif address.startswith("bc1"):
                desc += " | Format: Bech32 (SegWit)"
        elif crypto_type == "ethereum":
            desc += " | Format: ERC-20 compatible"
        return {
            "source": "Crypto Validation", "url": "", "status": "found",
            "title": f"{type_names.get(crypto_type, 'Crypto')}: {address[:12]}...{address[-6:]}",
            "description": desc,
            "response_time": "0.01s",
            "extra": {"crypto_type": crypto_type, "address": address},
        }

    def _btc_balance(self, address: str) -> dict:
        try:
            url = f"https://blockchain.info/balance?active={address}"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                info = data.get(address, {})
                balance_sat = info.get("final_balance", 0)
                balance_btc = balance_sat / 1e8
                n_tx = info.get("n_tx", 0)
                received = info.get("total_received", 0) / 1e8
                sent = info.get("total_sent", 0) / 1e8  # Not available in this endpoint but approximated
                return {
                    "source": "Bitcoin Balance", "url": f"https://blockchain.com/btc/address/{address}",
                    "status": "found",
                    "title": f"₿ Balance: {balance_btc:.8f} BTC",
                    "description": f"Balance: {balance_btc:.8f} BTC | Transactions: {n_tx} | Total received: {received:.8f} BTC",
                    "response_time": f"{elapsed}s",
                    "extra": {
                        "balance_btc": balance_btc, "balance_satoshi": balance_sat,
                        "transactions": n_tx, "total_received": received,
                    },
                }
        except Exception as e:
            return {"source": "Bitcoin Balance", "url": "", "status": "error",
                    "title": "BTC balance check failed", "error": str(e), "response_time": "error"}

    def _btc_transactions(self, address: str) -> dict:
        try:
            url = f"https://blockchain.info/rawaddr/{address}?limit=5"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                txs = data.get("txs", [])
                n_tx = data.get("n_tx", 0)
                if txs:
                    import datetime
                    tx_summaries = []
                    for tx in txs[:5]:
                        ts = datetime.datetime.fromtimestamp(tx.get("time", 0)).strftime("%Y-%m-%d")
                        value = sum(o.get("value", 0) for o in tx.get("out", [])) / 1e8
                        tx_summaries.append(f"{ts}: {value:.4f} BTC")
                    return {
                        "source": "BTC Transactions", "url": f"https://blockchain.com/btc/address/{address}",
                        "status": "found",
                        "title": f"₿ {n_tx} total transactions",
                        "description": f"Recent: {' | '.join(tx_summaries[:3])}",
                        "response_time": f"{elapsed}s",
                        "extra": {"total_tx": n_tx},
                    }
        except Exception:
            return None

    def _btc_explorer_links(self, address: str) -> list:
        return [
            {"source": "Blockchain.com", "url": f"https://www.blockchain.com/btc/address/{address}",
             "status": "unknown", "title": "Blockchain.com Explorer",
             "description": "Manual explorer link", "response_time": "N/A", "verification": "manual_review"},
            {"source": "Blockchair", "url": f"https://blockchair.com/bitcoin/address/{address}",
             "status": "unknown", "title": "Blockchair Explorer",
             "description": "Manual explorer link", "response_time": "N/A", "verification": "manual_review"},
            {"source": "OXT.me", "url": f"https://oxt.me/address/{address}",
             "status": "unknown", "title": "OXT Chain Analysis",
             "description": "Manual explorer link", "response_time": "N/A", "verification": "manual_review"},
        ]

    def _eth_balance(self, address: str, api_key: str = None) -> dict:
        if not api_key:
            return {
                "source": "Ethereum Balance", "url": f"https://etherscan.io/address/{address}",
                "status": "unknown", "title": "Etherscan: Check balance",
                "description": "Add Etherscan API key for automated ETH balance checks",
                "response_time": "N/A",
                "verification": "manual_review",
            }
        try:
            url = f"https://api.etherscan.io/api?module=account&action=balance&address={address}&tag=latest&apikey={api_key}"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "1":
                    balance_wei = int(data.get("result", 0))
                    balance_eth = balance_wei / 1e18
                    return {
                        "source": "Ethereum Balance", "url": f"https://etherscan.io/address/{address}",
                        "status": "found",
                        "title": f"Ξ Balance: {balance_eth:.6f} ETH",
                        "description": f"Balance: {balance_eth:.6f} ETH ({balance_wei} Wei)",
                        "response_time": f"{elapsed}s",
                        "extra": {"balance_eth": balance_eth, "balance_wei": balance_wei},
                    }
        except Exception:
            return None

    def _eth_transactions(self, address: str, api_key: str = None) -> dict:
        if not api_key:
            return None
        try:
            url = f"https://api.etherscan.io/api?module=account&action=txlist&address={address}&startblock=0&endblock=99999999&page=1&offset=5&sort=desc&apikey={api_key}"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                txs = data.get("result", [])
                if isinstance(txs, list) and txs:
                    import datetime
                    tx_summaries = []
                    for tx in txs[:5]:
                        ts = datetime.datetime.fromtimestamp(int(tx.get("timeStamp", 0))).strftime("%Y-%m-%d")
                        value = int(tx.get("value", 0)) / 1e18
                        tx_summaries.append(f"{ts}: {value:.4f} ETH")
                    return {
                        "source": "ETH Transactions", "url": f"https://etherscan.io/address/{address}",
                        "status": "found",
                        "title": f"Ξ Recent transactions",
                        "description": f"Recent: {' | '.join(tx_summaries[:3])}",
                        "response_time": f"{elapsed}s",
                    }
        except Exception:
            return None

    def _eth_explorer_links(self, address: str) -> list:
        return [
            {"source": "Etherscan", "url": f"https://etherscan.io/address/{address}",
             "status": "unknown", "title": "Etherscan Explorer",
             "description": "Manual explorer link", "response_time": "N/A", "verification": "manual_review"},
            {"source": "Blockchair ETH", "url": f"https://blockchair.com/ethereum/address/{address}",
             "status": "unknown", "title": "Blockchair ETH Explorer",
             "description": "Manual explorer link", "response_time": "N/A", "verification": "manual_review"},
        ]

    def _ens_lookup(self, address: str) -> dict:
        """Check for ENS (Ethereum Name Service) reverse resolution."""
        return {
            "source": "ENS Lookup", "url": f"https://app.ens.domains/address/{address}",
            "status": "unknown", "title": "ENS: Check reverse resolution",
            "description": "Check if this address has an ENS name (.eth domain)",
            "response_time": "N/A",
            "verification": "manual_review",
        }

    def _btc_balance_blockstream(self, address: str) -> dict:
        """Keyless BTC balance via blockstream.info — corroborates blockchain.info
        and keeps BTC analysis working if blockchain.info is down."""
        try:
            url = f"https://blockstream.info/api/address/{address}"
            start = time.time()
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return None
            cs = (resp.json() or {}).get("chain_stats", {}) or {}
            funded = cs.get("funded_txo_sum", 0)
            spent = cs.get("spent_txo_sum", 0)
            balance = (funded - spent) / 1e8
            n_tx = cs.get("tx_count", 0)
            received = funded / 1e8
            return {
                "source": "Blockstream (BTC)",
                "url": f"https://blockstream.info/address/{address}",
                "status": "found",
                "title": f"₿ Balance: {balance:.8f} BTC",
                "description": (f"Balance: {balance:.8f} BTC | Transactions: {n_tx} | "
                                f"Total received: {received:.8f} BTC (via Blockstream)"),
                "response_time": f"{elapsed}s",
                "verification": "verified",
                "extra": {"balance_btc": balance, "transactions": n_tx, "total_received": received},
            }
        except Exception:
            return None

    def _eth_balance_keyless(self, address: str) -> dict:
        """Keyless ETH balance via Blockscout — no API key required (the old path
        only worked with an Etherscan key, otherwise it just returned a link)."""
        try:
            url = f"https://eth.blockscout.com/api/v2/addresses/{address}"
            start = time.time()
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return {
                    "source": "Ethereum Balance", "url": f"https://etherscan.io/address/{address}",
                    "status": "unknown", "title": f"Blockscout returned HTTP {resp.status_code}",
                    "response_time": f"{elapsed}s", "verification": "unverified",
                }
            data = resp.json() or {}
            wei = int(data.get("coin_balance") or 0)
            eth = wei / 1e18
            is_contract = bool(data.get("is_contract"))
            ens = data.get("ens_domain_name")
            desc = f"Balance: {eth:.6f} ETH"
            if ens:
                desc += f" | ENS: {ens}"
            if is_contract:
                desc += " | (contract address)"
            return {
                "source": "Ethereum Balance",
                "url": f"https://etherscan.io/address/{address}",
                "status": "found",
                "title": f"Ξ Balance: {eth:.6f} ETH",
                "description": desc,
                "response_time": f"{elapsed}s",
                "verification": "verified",
                "extra": {"balance_eth": eth, "balance_wei": wei,
                          "is_contract": is_contract, "ens": ens},
            }
        except Exception as e:
            return {"source": "Ethereum Balance", "url": "", "status": "error",
                    "title": "ETH balance check failed", "error": str(e), "response_time": "error"}

    def _ens_resolve(self, address: str) -> dict:
        """Keyless ENS reverse resolution (address -> .eth name) via ensideas.
        A confirmed ENS name is a strong identity link for an Ethereum address."""
        try:
            url = f"https://api.ensideas.com/ens/resolve/{address}"
            start = time.time()
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return None
            name = (resp.json() or {}).get("name")
            if not name:
                return {
                    "source": "ENS Name", "url": f"https://app.ens.domains/address/{address}",
                    "status": "not_found", "title": "No ENS name for this address",
                    "response_time": f"{elapsed}s", "verification": "not_found",
                }
            return {
                "source": "ENS Name", "url": f"https://app.ens.domains/{name}",
                "status": "found", "title": f"ENS: {name}",
                "description": f"Address resolves to ENS name '{name}' — a strong identity link.",
                "response_time": f"{elapsed}s", "verification": "verified",
                "extra": {"ens_name": name},
            }
        except Exception:
            return None

    def _generic_links(self, address: str) -> list:
        return [
            {"source": "Blockchair Search", "url": f"https://blockchair.com/search?q={address}",
             "status": "unknown", "title": "Blockchair: Multi-chain search",
             "description": "Manual multi-chain explorer link", "response_time": "N/A", "verification": "manual_review"},
        ]
