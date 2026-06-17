"""
ONIX — Crypto / Financial Intelligence Models
=============================================

A pure (no-network) model family that synthesizes ONIX's crypto collection
(blockchain.info, mempool, Blockstream incl. flow tracing, Blockscout, Ethplorer,
the 15 EVM chains, Tronscan, …) into financial intelligence: every address seen,
which chains it is active on, transaction-flow counterparties, and on-chain
activity (tx counts, balances). Operates on a search's ``results`` — no API key.
"""
from __future__ import annotations

import re
from collections import Counter

from core.ai.analyzers import BaseAnalyzer

_BTC = re.compile(r"\b(?:bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
_ETH = re.compile(r"\b0x[0-9a-fA-F]{40}\b")
_TRON = re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")
_LTC = re.compile(r"\b(?:ltc1[a-z0-9]{20,60}|[LM][a-km-zA-HJ-NP-Z1-9]{26,33})\b")


def _results(payload):
    if isinstance(payload, dict):
        r = payload.get("results")
        return r if isinstance(r, list) else [payload]
    if isinstance(payload, list):
        return payload
    return [{"description": str(payload or "")}]


def _crypto_rows(results):
    return [r for r in results if isinstance(r, dict)
            and str(r.get("category", "")).startswith("crypto")]


def _blob(results) -> str:
    parts = []
    for r in results:
        if isinstance(r, dict):
            parts += [str(r.get(k, "")) for k in ("title", "description", "value")]
            rd = r.get("raw_data")
            if isinstance(rd, dict):
                parts += [str(v) for v in rd.values()]
    return " ".join(parts)


def _addresses(results) -> dict:
    blob = _blob(results)
    return {
        "bitcoin": sorted(set(_BTC.findall(blob))),
        "ethereum": sorted({a.lower() for a in _ETH.findall(blob)}),
        "tron": sorted(set(_TRON.findall(blob))),
        "litecoin": sorted(set(_LTC.findall(blob))),
    }


def _num(v):
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).split()[0])
    except Exception:
        return 0


class CryptoBase(BaseAnalyzer):
    task = "crypto"
    category = "crypto"


class CryptoInventory(CryptoBase):
    id = "crypto_inventory"
    name_en = "Crypto Address Inventory"
    name_ar = "جرد عناوين الكريبتو"

    def analyze(self, payload) -> dict:
        addrs = {k: v for k, v in _addresses(_results(payload)).items() if v}
        total = sum(len(v) for v in addrs.values())
        if not total:
            return self._result("No crypto addresses found", "No BTC/ETH/TRON/LTC address in the results.",
                                {"addresses": {}}, status="not_found")
        parts = " | ".join(f"{k}: {len(v)}" for k, v in addrs.items())
        return self._result(
            f"{total} crypto address(es) — {parts}",
            "; ".join(f"{k}: {', '.join(v[:3])}" for k, v in addrs.items()),
            {"addresses": addrs, "total": total},
        )


class CryptoChainPresence(CryptoBase):
    id = "crypto_chain_presence"
    name_en = "Crypto Chain Presence"
    name_ar = "تواجد العملة عبر الشبكات"

    def analyze(self, payload) -> dict:
        rows = _crypto_rows(_results(payload))
        chains = sorted({str(r.get("source", "")) for r in rows
                         if r.get("status") == "found" and r.get("source")})
        if not chains:
            return self._result("No chain presence detected", "No crypto-source confirmations.",
                                {"chains": []}, status="not_found")
        return self._result(
            f"Active/seen on {len(chains)} crypto source(s)/chain(s)",
            ", ".join(chains[:14]),
            {"chains": chains},
        )


class CryptoFlowSummary(CryptoBase):
    id = "crypto_flow_summary"
    name_en = "Crypto Flow Summary"
    name_ar = "ملخّص تدفّق الكريبتو"

    def analyze(self, payload) -> dict:
        flow = [r for r in _results(payload) if isinstance(r, dict)
                and str(r.get("category", "")) == "crypto_flow"]
        parties = []
        for r in flow:
            rd = r.get("raw_data") or {}
            if rd.get("address"):
                parties.append({"address": rd["address"], "direction": rd.get("direction", ""),
                                "received_sats": rd.get("received_sats", 0),
                                "sent_sats": rd.get("sent_sats", 0)})
        if not parties:
            return self._result("No flow data", "No counterparty/flow-trace rows in the results.",
                                {"counterparties": []}, status="not_found")
        recv = [p for p in parties if "received" in p["direction"]]
        sent = [p for p in parties if "sent" in p["direction"]]
        return self._result(
            f"{len(parties)} counterpart(y/ies): {len(recv)} inbound, {len(sent)} outbound",
            "; ".join(f"{p['address'][:14]}… ({p['direction']})" for p in parties[:6]),
            {"counterparties": parties[:40], "inbound": len(recv), "outbound": len(sent)},
        )


class CryptoActivity(CryptoBase):
    id = "crypto_activity"
    name_en = "Crypto Activity"
    name_ar = "نشاط الكريبتو"

    def analyze(self, payload) -> dict:
        rows = _crypto_rows(_results(payload))
        total_tx = 0
        balances = []
        for r in rows:
            rd = r.get("raw_data") or {}
            for k in ("n_tx", "tx_count", "transactions", "txs_examined"):
                total_tx += int(_num(rd.get(k)))
            for k in ("balance_btc", "balance", "balance_eth"):
                if rd.get(k):
                    balances.append((str(r.get("source", "")), _num(rd[k])))
        if not rows or (not total_tx and not balances):
            return self._result("No on-chain activity metrics", "No tx/balance data in the results.",
                                {"transactions": 0, "balances": []}, status="not_found")
        nonzero = [b for b in balances if b[1] > 0]
        return self._result(
            f"{total_tx} transaction(s) across {len(rows)} crypto record(s); "
            f"{len(nonzero)} non-zero balance(s)",
            "; ".join(f"{src}: {bal}" for src, bal in nonzero[:6]) or f"{total_tx} total tx.",
            {"transactions": total_tx,
             "balances": [{"source": s, "balance": b} for s, b in balances[:20]]},
        )


class CryptoSummary(CryptoBase):
    id = "crypto_summary"
    name_en = "Crypto Intelligence Summary"
    name_ar = "ملخّص استخبارات الكريبتو"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        addrs = {k: v for k, v in _addresses(results).items() if v}
        total_addr = sum(len(v) for v in addrs.values())
        rows = _crypto_rows(results)
        chains = sorted({str(r.get("source", "")) for r in rows if r.get("status") == "found"})
        flow = [r for r in results if isinstance(r, dict)
                and str(r.get("category", "")) == "crypto_flow"]
        if not (total_addr or chains or flow):
            return self._result("No crypto intelligence", "No crypto data in the results.",
                                {}, status="not_found")
        return self._result(
            f"Crypto: {total_addr} address(es), {len(chains)} chain(s)/source(s), "
            f"{len(flow)} flow counterpart(y/ies)",
            f"Types: {', '.join(addrs.keys()) or 'n/a'}. Chains: {', '.join(chains[:8]) or 'n/a'}.",
            {"address_types": {k: len(v) for k, v in addrs.items()},
             "chains": chains, "flow_counterparties": len(flow), "total_addresses": total_addr},
        )


ANALYZERS = [
    CryptoInventory,
    CryptoChainPresence,
    CryptoFlowSummary,
    CryptoActivity,
    CryptoSummary,
]
