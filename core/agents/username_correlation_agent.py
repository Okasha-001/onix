"""
ONIX — Username Correlation Agent
Generates username variations and analyzes correlation patterns across platforms.
"""
import re
import itertools
from collections import Counter
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class UsernameCorrelationAgent(BaseAgent):
    """
    Username correlation and variation analysis:
    - Generate likely username variations (leet speak, prefixes, suffixes)
    - Analyze username reuse patterns
    - Detect potential alt accounts
    """

    LEET_MAP = {'a': '4', 'e': '3', 'i': '1', 'o': '0', 's': '5', 't': '7', 'l': '1', 'g': '9'}
    COMMON_SUFFIXES = ['_', '__', '1', '2', '01', '02', '99', '00', '123', '_official', '.official',
                       '_real', 'hd', '_backup', '_alt', 'x', 'xx', '_dev', '_art', '_music']
    COMMON_PREFIXES = ['the', 'real', 'its', 'im', 'i_am_', 'official', 'mr', 'ms', 'dr', 'not', 'x']

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            name="UsernameCorrelationAgent",
            description="Username variation generation and cross-platform correlation",
            mode=mode,
        )

    def get_capabilities(self) -> list[str]:
        return [
            "Username variation generation",
            "Leet speak transformations",
            "Common suffix/prefix patterns",
            "Cross-platform username reuse detection",
            "Alt-account probability scoring",
        ]

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        findings = []
        leads = []
        errors = []

        try:
            # Generate username variations
            variations = self.generate_variations(query)

            # Analyze which variations might exist
            scored_variations = self._score_variations(variations, query)

            # Check existing results for username patterns
            search_results = context.get("search_results", [])
            reuse_analysis = self._analyze_username_reuse(query, search_results)

            data = {
                "original_username": query,
                "variations_generated": len(variations),
                "top_variations": scored_variations[:20],
                "all_variations": variations[:50],
                "reuse_analysis": reuse_analysis,
            }

            findings.append({
                "type": "username_variations",
                "source": self.name,
                "summary": f"Generated {len(variations)} username variations for '{query}'",
                "data": {"count": len(variations), "top_10": scored_variations[:10]},
            })

            # Suggest high-priority variations as leads
            for var in scored_variations[:5]:
                if var["variation"] != query:
                    leads.append({
                        "type": "username",
                        "query": var["variation"],
                        "reason": f"Username variation ({var['method']}) — priority {var['score']}",
                        "priority": "medium",
                        "suggested_by": self.name,
                    })

            if reuse_analysis.get("alt_account_probability", 0) > 50:
                findings.append({
                    "type": "alt_account_detected",
                    "source": self.name,
                    "severity": "MEDIUM",
                    "summary": f"High probability of alt accounts detected ({reuse_analysis['alt_account_probability']}%)",
                    "data": reuse_analysis,
                })

        except Exception as e:
            errors.append(str(e))

        self._end_execution(success=len(errors) == 0)
        return self._create_result(
            success=len(errors) == 0,
            data=data, findings=findings,
            leads=leads, errors=errors,
        )

    def generate_variations(self, username: str) -> list[str]:
        """Generate all possible username variations."""
        variations = set()
        variations.add(username)
        base = username.lower()

        # Leet speak
        leet = list(base)
        for i, ch in enumerate(leet):
            if ch in self.LEET_MAP:
                leet_var = list(base)
                leet_var[i] = self.LEET_MAP[ch]
                variations.add("".join(leet_var))
        # Full leet
        full_leet = "".join(self.LEET_MAP.get(c, c) for c in base)
        variations.add(full_leet)

        # Suffixes
        for suffix in self.COMMON_SUFFIXES:
            variations.add(base + suffix)

        # Prefixes
        for prefix in self.COMMON_PREFIXES:
            variations.add(prefix + base)

        # Case variations
        variations.add(base.upper())
        variations.add(base.capitalize())
        variations.add(base.title())

        # Separator variations
        if '_' in base:
            variations.add(base.replace('_', ''))
            variations.add(base.replace('_', '-'))
            variations.add(base.replace('_', '.'))
        if '-' in base:
            variations.add(base.replace('-', '_'))
            variations.add(base.replace('-', ''))
        if '.' in base:
            variations.add(base.replace('.', '_'))
            variations.add(base.replace('.', ''))

        # Number variations
        if base[-1].isdigit():
            stripped = base.rstrip('0123456789')
            variations.add(stripped)
            for n in range(10):
                variations.add(f"{stripped}{n}")

        # Reversed
        variations.add(base[::-1])

        return sorted(variations)

    def _score_variations(self, variations: list[str], original: str) -> list[dict]:
        """Score variations by likelihood of being used."""
        scored = []
        for var in variations:
            score = 0
            method = "other"

            if var == original:
                score = 100
                method = "original"
            elif var == original.lower():
                score = 90
                method = "lowercase"
            elif var.replace('_', '') == original.lower().replace('_', ''):
                score = 80
                method = "separator_change"
            elif var.startswith(original.lower()):
                score = 70
                method = "suffix_added"
            elif var.endswith(original.lower()):
                score = 65
                method = "prefix_added"
            elif any(c.isdigit() for c in var) and not any(c.isdigit() for c in original):
                score = 50
                method = "number_added"
            elif var == original.lower()[::-1]:
                score = 20
                method = "reversed"
            else:
                # Levenshtein-like closeness
                common = sum(1 for a, b in zip(var, original.lower()) if a == b)
                score = int(common / max(len(var), len(original)) * 60)
                method = "leet_variation"

            scored.append({"variation": var, "score": score, "method": method})

        scored.sort(key=lambda x: -x["score"])
        return scored

    def _analyze_username_reuse(self, username: str, results: list[dict]) -> dict:
        """Analyze if the username is reused identically or with variations."""
        found = [r for r in results if r.get("status") == "found"]
        total = len(results)
        found_count = len(found)

        reuse_rate = found_count / max(total, 1)
        alt_probability = 0

        # Check for consistent naming
        display_names = Counter()
        for r in found:
            name = r.get("extra", {}).get("display_name", "")
            if name:
                display_names[name.lower()] += 1

        name_consistency = 0
        if display_names:
            top_count = display_names.most_common(1)[0][1]
            name_consistency = top_count / max(found_count, 1)

        # Higher reuse + lower name consistency = higher alt probability
        if reuse_rate > 0.3 and name_consistency < 0.5:
            alt_probability = 70
        elif reuse_rate > 0.2:
            alt_probability = 40
        else:
            alt_probability = 15

        return {
            "username_reuse_rate": round(reuse_rate * 100, 1),
            "name_consistency": round(name_consistency * 100, 1),
            "alt_account_probability": alt_probability,
            "unique_display_names": len(display_names),
            "top_display_names": dict(display_names.most_common(5)),
        }
