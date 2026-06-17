"""
ONIX — Profile, Risk & Tradecraft Models
========================================

A second family of analyzers that profile the TARGET from a search's results and
generate investigator tradecraft: a synthesized persona dossier, PII-exposure
and risk scoring, footprint breadth, data-completeness gaps, anomaly flags,
identifier inventory, and pivot-tradecraft generators (name / email / username
permutations). All pure (no network), free, and plug into AnalyzerRegistry /
pipelines / CLI like every other model.

Payload: ``{"results":[...], "target": "...", "domain": "..."}`` for the
results-based models; a bare name/email string works for the permutators.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from core.ai.analyzers import BaseAnalyzer


def _payload(payload):
    if isinstance(payload, dict):
        results = payload.get("results") or []
        target = str(payload.get("target") or payload.get("query") or payload.get("name") or "").strip()
        return (results if isinstance(results, list) else []), target
    if isinstance(payload, list):
        return payload, ""
    if isinstance(payload, str):
        return [], payload.strip()
    return [], ""


def _index(results):
    """(type, value) -> set of sources."""
    from core.intelligence.entity_graph import _entities_in_result
    idx: dict[tuple, set] = {}
    for r in results:
        if not isinstance(r, dict):
            continue
        src = str(r.get("source", "?") or "?")
        for tv in _entities_in_result(r):
            idx.setdefault(tv, set()).add(src)
    return idx


def _by_type(idx):
    out = defaultdict(list)
    for (t, v), srcs in idx.items():
        out[t].append(v)
    return out


def _name_parts(name):
    parts = [p for p in re.split(r"[\s._-]+", (name or "").strip().lower()) if p.isalpha()]
    return parts


# --------------------------------------------------------------------------- #
class PersonaDossier(BaseAnalyzer):
    id = "persona_dossier"
    task = "profile"
    name_en = "Persona Dossier"
    name_ar = "ملف الشخصية المُجمّع"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        bt = _by_type(_index(results))
        names = sorted({str((r.get("raw_data") or {}).get("display_name") or
                            (r.get("raw_data") or {}).get("name") or "")
                        for r in results if isinstance(r, dict)} - {""})
        locs = sorted({str((r.get("raw_data") or {}).get("location") or
                           (r.get("raw_data") or {}).get("region") or
                           (r.get("raw_data") or {}).get("country") or "")
                       for r in results if isinstance(r, dict)} - {""})
        platforms = sorted({str(r.get("source", "")) for r in results
                            if isinstance(r, dict) and str(r.get("category", "")) in
                            ("social", "social_candidate", "account")})
        breached = any(r.get("breach_found") for r in results if isinstance(r, dict))
        data = {"target": target, "names": names[:8], "emails": bt.get("email", [])[:8],
                "handles": bt.get("handle", [])[:10], "phones": bt.get("phone", [])[:5],
                "domains": bt.get("domain", [])[:8], "locations": locs[:6],
                "platforms": platforms[:15], "breached": breached}
        bits = []
        if names:
            bits.append(f"name(s): {', '.join(names[:3])}")
        if locs:
            bits.append(f"location(s): {', '.join(locs[:3])}")
        if platforms:
            bits.append(f"{len(platforms)} platform(s)")
        if bt.get("email"):
            bits.append(f"{len(bt['email'])} email(s)")
        if breached:
            bits.append("⚠ breached")
        return self._result(
            f"Persona dossier for '{target or 'target'}'",
            " | ".join(bits) or "Limited data.", data,
        )


class NameVariantGenerator(BaseAnalyzer):
    id = "name_variants"
    task = "tradecraft"
    name_en = "Name Variant Generator"
    name_ar = "مولّد صيغ الاسم"
    category = "tradecraft"

    def analyze(self, payload) -> dict:
        _, target = _payload(payload)
        parts = _name_parts(target)
        if not parts:
            return self._result("Provide a name", "e.g. 'John Smith'.", status="unknown")
        variants = set()
        if len(parts) >= 2:
            f, l = parts[0], parts[-1]
            variants |= {f + l, f + "." + l, f + "_" + l, f[0] + l, f + l[0],
                         l + f, l + "." + f, f[0] + "." + l, f + str(2 + len(l)),
                         "".join(p[0] for p in parts), f + l + "1"}
        else:
            f = parts[0]
            variants |= {f, f + "1", f + "_", "the" + f, f + "official", f + "123"}
        variants.discard("")
        out = sorted(variants)
        return self._result(
            f"{len(out)} name/handle variant(s) for pivoting",
            ", ".join(out[:12]), {"variants": out}, status="found",
        )


class EmailPermutator(BaseAnalyzer):
    id = "email_permutations"
    task = "tradecraft"
    name_en = "Email Permutator"
    name_ar = "توليد احتمالات الإيميل"
    category = "tradecraft"

    def analyze(self, payload) -> dict:
        domain = payload.get("domain") if isinstance(payload, dict) else ""
        _, target = _payload(payload)
        if not domain and isinstance(target, str):
            # Accept the natural typed form too: "Kareem Adel acme.com"
            words = target.split()
            if len(words) >= 2 and "." in words[-1] and "@" not in words[-1]:
                domain = words[-1].lstrip("@").rstrip(".").lower()
                target = " ".join(words[:-1])
        parts = _name_parts(target)
        if not parts or not domain:
            return self._result("Provide name + domain",
                                "payload: {'name':'John Smith','domain':'acme.com'} "
                                "or simply 'John Smith acme.com'",
                                status="unknown")
        f, l = parts[0], parts[-1]
        locals_ = {f, l, f + l, f + "." + l, f + "_" + l, f[0] + l, f + l[0],
                   f[0] + "." + l, l + f, l + "." + f}
        emails = sorted(f"{lp}@{domain}" for lp in locals_ if lp)
        return self._result(
            f"{len(emails)} likely email(s) @{domain}",
            ", ".join(emails[:10]), {"emails": emails, "domain": domain}, status="found",
        )


class UsernamePermutator(BaseAnalyzer):
    id = "username_permutations"
    task = "tradecraft"
    name_en = "Username Permutator"
    name_ar = "توليد احتمالات اليوزر"
    category = "tradecraft"

    def analyze(self, payload) -> dict:
        _, target = _payload(payload)
        parts = _name_parts(target)
        if not parts:
            return self._result("Provide a name", status="unknown")
        if len(parts) >= 2:
            f, l = parts[0], parts[-1]
            base = {f + l, f + "." + l, f + "_" + l, f[0] + l, f + l[0], l + f}
        else:
            base = {parts[0]}
        out = sorted(base | {b + n for b in list(base)[:4] for n in ("", "1", "_", "01", "x")})
        return self._result(
            f"{len(out)} username candidate(s) to check",
            ", ".join(out[:12]), {"usernames": out}, status="found",
        )


class LocationProfiler(BaseAnalyzer):
    id = "location_profile"
    task = "profile"
    name_en = "Location Profiler"
    name_ar = "تحليل الأماكن"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        locs = Counter()
        for r in results:
            if not isinstance(r, dict):
                continue
            rd = r.get("raw_data") or {}
            for k in ("location", "city", "region", "country", "currentLocation"):
                v = rd.get(k)
                if v and isinstance(v, str):
                    locs[v.strip()] += 1
        top = locs.most_common(10)
        return self._result(
            f"{len(locs)} distinct location(s)",
            ", ".join(f"{l} (×{c})" for l, c in top[:6]) or "No locations found.",
            {"locations": [{"place": l, "count": c} for l, c in top]},
            status="found" if locs else "not_found",
        )


class DataCompletenessAnalyzer(BaseAnalyzer):
    id = "data_completeness"
    task = "profile"
    name_en = "Data Completeness & Gaps"
    name_ar = "اكتمال البيانات والفجوات"
    category = "profile"

    _WANT = ("email", "phone", "handle", "domain", "ip", "crypto")

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        bt = _by_type(_index(results))
        found = [t for t in self._WANT if bt.get(t)]
        missing = [t for t in self._WANT if not bt.get(t)]
        pct = int(len(found) / len(self._WANT) * 100)
        return self._result(
            f"Profile completeness: {pct}% ({len(found)}/{len(self._WANT)} identifier types)",
            (f"Have: {', '.join(found) or 'none'}. Gaps to fill: {', '.join(missing) or 'none'}."),
            {"completeness": pct, "have": found, "gaps": missing},
        )


class SourceDiversityAnalyzer(BaseAnalyzer):
    id = "source_diversity"
    task = "profile"
    name_en = "Source Diversity"
    name_ar = "تنوّع المصادر"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        found = [r for r in results if isinstance(r, dict) and r.get("status") == "found"]
        if not found:
            return self._result("No findings", status="unknown")
        srcs = Counter(str(r.get("source", "?")) for r in found)
        cats = Counter(str(r.get("category", "?")) for r in found)
        diversity = len(srcs)
        dominant = srcs.most_common(1)[0]
        single = dominant[1] / len(found) > 0.7
        return self._result(
            f"{diversity} distinct source(s) across {len(cats)} categor(y/ies)",
            (f"Dominant: {dominant[0]} ({dominant[1]})" +
             ("  ⚠ low diversity (mostly one source)" if single else "  — well diversified")),
            {"sources": dict(srcs), "categories": dict(cats), "low_diversity": single},
        )


class PIIExposureAnalyzer(BaseAnalyzer):
    id = "pii_exposure"
    task = "risk"
    name_en = "PII Exposure"
    name_ar = "انكشاف البيانات الشخصية"
    category = "risk"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        bt = _by_type(_index(results))
        exposed = {k: len(v) for k, v in bt.items() if k in ("email", "phone", "handle", "ip", "crypto")}
        # scan for DOB / physical address signals in breach data classes
        classes = set()
        for r in results:
            rd = r.get("raw_data") if isinstance(r, dict) else None
            dc = (rd or {}).get("exposed_data_classes") or (rd or {}).get("data_classes")
            if isinstance(dc, dict):
                classes |= {k.lower() for k in dc}
            elif isinstance(dc, list):
                classes |= {str(x).lower() for x in dc}
        sensitive = sorted(c for c in classes if any(w in c for w in
                           ("password", "phone", "address", "birth", "dob", "ssn", "national",
                            "geolocation", "ip address", "credit")))
        total = sum(exposed.values())
        return self._result(
            f"{total} PII identifier(s) exposed" + (f" + {len(sensitive)} sensitive class(es)" if sensitive else ""),
            (" | ".join(f"{k}: {n}" for k, n in exposed.items())
             + (f" | Sensitive: {', '.join(sensitive[:6])}" if sensitive else "")) or "No PII found.",
            {"exposed": exposed, "sensitive_classes": sensitive},
            status="found" if total or sensitive else "not_found",
        )


class FootprintBreadthAnalyzer(BaseAnalyzer):
    id = "footprint_breadth"
    task = "profile"
    name_en = "Digital Footprint Breadth"
    name_ar = "اتساع البصمة الرقمية"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        found = [r for r in results if isinstance(r, dict) and r.get("status") == "found"]
        platforms = {str(r.get("source", "")) for r in found}
        cats = {str(r.get("category", "")) for r in found}
        n = len(found)
        size = ("extensive" if n >= 40 else "large" if n >= 20 else "medium" if n >= 8 else "small")
        return self._result(
            f"Footprint: {size} — {n} finding(s), {len(platforms)} source(s)",
            f"Categories: {', '.join(sorted(c for c in cats if c))[:160]}",
            {"size": size, "findings": n, "sources": len(platforms), "categories": sorted(cats)},
        )


class TargetRiskScorer(BaseAnalyzer):
    id = "target_risk_score"
    task = "risk"
    name_en = "Target Risk Score"
    name_ar = "درجة خطورة الهدف"
    category = "risk"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        score, reasons = 0, []
        blob = " ".join(str(r.get("title", "")) + " " + str(r.get("description", ""))
                        for r in results if isinstance(r, dict)).lower()
        if any(r.get("breach_found") for r in results if isinstance(r, dict)):
            score += 35; reasons.append("appears in data breaches")
        if "infostealer" in blob:
            score += 30; reasons.append("infostealer-log exposure")
        if "combolist" in blob or "comb " in blob:
            score += 15; reasons.append("in credential combolist")
        if "password" in blob:
            score += 10; reasons.append("passwords exposed")
        if any(str(r.get("category", "")) in ("threat", "malware") for r in results if isinstance(r, dict)):
            score += 20; reasons.append("threat-intel hits")
        if "disposable" in blob:
            score += 5; reasons.append("disposable email")
        score = min(score, 100)
        level = "CRITICAL" if score >= 70 else "HIGH" if score >= 40 else "MEDIUM" if score >= 15 else "LOW"
        return self._result(
            f"Risk score: {score}/100 ({level})",
            "; ".join(reasons) or "No elevated-risk signals.",
            {"score": score, "level": level, "reasons": reasons},
        )


class AnomalyDetector(BaseAnalyzer):
    id = "anomaly_detector"
    task = "risk"
    name_en = "Anomaly / Red-Flag Detector"
    name_ar = "كشف الشذوذ والعلامات الحمراء"
    category = "risk"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        flags = []
        for r in results:
            if not isinstance(r, dict):
                continue
            rd = r.get("raw_data") or {}
            blob = (str(r.get("title", "")) + " " + str(r.get("description", ""))).lower()
            if rd.get("disposable") or "disposable" in blob:
                flags.append("disposable/temporary email")
            if rd.get("deliverable") is False or "no mail servers" in blob:
                flags.append("email domain has no MX (undeliverable)")
            if rd.get("exit") or "tor " in blob and "relay" in blob:
                flags.append("linked to a Tor exit/relay")
            if "infostealer" in blob:
                flags.append("infostealer-infected device")
        flags = sorted(set(flags))
        return self._result(
            f"{len(flags)} anomaly/red-flag(s)",
            "; ".join(flags) or "No anomalies detected.",
            {"flags": flags}, status="found" if flags else "not_found",
        )


class IdentifierInventory(BaseAnalyzer):
    id = "identifier_inventory"
    task = "profile"
    name_en = "Identifier Inventory"
    name_ar = "جرد المعرّفات"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        idx = _index(results)
        inv = defaultdict(list)
        for (t, v), srcs in idx.items():
            inv[t].append({"value": v, "source_count": len(srcs)})
        for t in inv:
            inv[t].sort(key=lambda x: x["source_count"], reverse=True)
        total = sum(len(v) for v in inv.values())
        return self._result(
            f"{total} unique identifier(s) across {len(inv)} type(s)",
            " | ".join(f"{t}: {len(v)}" for t, v in inv.items()) or "None.",
            {"inventory": {t: v[:30] for t, v in inv.items()}},
            status="found" if total else "not_found",
        )


class InvestigationChecklist(BaseAnalyzer):
    id = "investigation_checklist"
    task = "tradecraft"
    name_en = "Investigation Checklist"
    name_ar = "قائمة خطوات التحقيق"
    category = "tradecraft"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        bt = _by_type(_index(results))
        steps = []
        if bt.get("email"):
            steps.append(f"Run a breach + holehe check on {bt['email'][0]}")
        if bt.get("handle"):
            steps.append(f"Pivot username '{bt['handle'][0]}' across platforms")
        if bt.get("domain"):
            steps.append(f"Enumerate subdomains + WHOIS for {bt['domain'][0]}")
        if bt.get("ip"):
            steps.append(f"Threat-screen IP {bt['ip'][0]} (OTX/GreyNoise/DShield)")
        if not bt.get("email"):
            steps.append("No email yet — try email permutations against known domains")
        if any(r.get("breach_found") for r in results if isinstance(r, dict)):
            steps.append("Document breach exposure; recommend credential rotation")
        steps.append("Load relevant local datasets (sanctions/threat feeds) to cross-check")
        return self._result(
            f"{len(steps)} recommended next step(s)",
            " • ".join(steps[:6]), {"checklist": steps}, status="found",
        )


class ConfidenceSummary(BaseAnalyzer):
    id = "confidence_summary"
    task = "profile"
    name_en = "Confidence Summary"
    name_ar = "ملخّص الثقة"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        ver = Counter(str(r.get("verification", "unknown")) for r in results if isinstance(r, dict))
        verified = sum(v for k, v in ver.items() if k in ("verified", "holehe_verified", "ignorant_verified"))
        leads = sum(v for k, v in ver.items() if "candidate" in k or "manual" in k or "discovery" in k)
        total = sum(ver.values()) or 1
        return self._result(
            f"{int(verified / total * 100)}% verified, {int(leads / total * 100)}% leads",
            " | ".join(f"{k}: {v}" for k, v in ver.most_common(6)),
            {"verified": verified, "leads": leads, "breakdown": dict(ver)},
        )


class OrgAffiliationExtractor(BaseAnalyzer):
    id = "org_affiliations"
    task = "profile"
    name_en = "Organization Affiliations"
    name_ar = "الانتماءات المؤسسية"
    category = "profile"

    _FREE = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com",
             "proton.me", "protonmail.com", "aol.com", "gmx.com"}

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        bt = _by_type(_index(results))
        orgs = Counter()
        for e in bt.get("email", []):
            dom = e.split("@", 1)[1] if "@" in e else ""
            if dom and dom not in self._FREE:
                orgs[dom] += 1
        for d in bt.get("domain", []):
            orgs[d] += 1
        # employer hints from raw_data company fields
        for r in results:
            rd = r.get("raw_data") if isinstance(r, dict) else None
            comp = (rd or {}).get("company") or (rd or {}).get("organization")
            if comp and isinstance(comp, str):
                orgs[comp.strip()] += 2
        top = orgs.most_common(10)
        return self._result(
            f"{len(orgs)} likely affiliation(s)",
            ", ".join(f"{o}" for o, _ in top[:8]) or "No org affiliations found.",
            {"affiliations": [{"org": o, "weight": c} for o, c in top]},
            status="found" if orgs else "not_found",
        )


class ActivitySummary(BaseAnalyzer):
    id = "activity_summary"
    task = "profile"
    name_en = "Activity Summary"
    name_ar = "ملخّص النشاط"
    category = "profile"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        found = [r for r in results if isinstance(r, dict) and r.get("status") == "found"]
        plat = Counter(str(r.get("source", "?")) for r in found
                       if str(r.get("category", "")) in ("social", "social_candidate", "account"))
        cats = Counter(str(r.get("category", "?")) for r in found)
        return self._result(
            f"Active on {len(plat)} platform(s); {len(found)} total finding(s)",
            ("Most active: " + ", ".join(f"{p}" for p, _ in plat.most_common(5))) if plat
            else "No social activity found.",
            {"platforms": dict(plat), "categories": dict(cats)},
            status="found" if found else "not_found",
        )


ANALYZERS = [
    PersonaDossier,
    NameVariantGenerator,
    EmailPermutator,
    UsernamePermutator,
    LocationProfiler,
    DataCompletenessAnalyzer,
    SourceDiversityAnalyzer,
    PIIExposureAnalyzer,
    FootprintBreadthAnalyzer,
    TargetRiskScorer,
    AnomalyDetector,
    IdentifierInventory,
    InvestigationChecklist,
    ConfidenceSummary,
    OrgAffiliationExtractor,
    ActivitySummary,
]
