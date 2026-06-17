"""
ONIX — Lead Generation Agent
Analyzes investigation data and suggests next investigation steps,
hidden relationships, and unexplored avenues.
"""
from collections import Counter, defaultdict
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class LeadGenerationAgent(BaseAgent):
    """
    Generates investigation leads and recommendations:
    - Hidden relationship discovery
    - Investigation path suggestions
    - Data gap identification
    - Priority recommendation engine
    """

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            name="LeadGenerationAgent",
            description="Investigation lead generation and next-step recommendations",
            mode=mode,
        )

    def get_capabilities(self) -> list[str]:
        return [
            "Investigation path recommendations",
            "Hidden relationship discovery",
            "Data gap identification",
            "Priority-ranked lead generation",
            "Cross-reference analysis",
        ]

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        findings = []
        leads = []
        errors = []

        try:
            search_results = context.get("search_results", [])
            found = [r for r in search_results if r.get("status") == "found"]
            existing_findings = context.get("findings", [])
            contradictions = context.get("contradictions", [])

            # 1. Extract leads from found profiles
            profile_leads = self._extract_profile_leads(found)
            leads.extend(profile_leads)

            # 2. Identify data gaps
            gaps = self._identify_data_gaps(found, query)
            data_gap_leads = [
                {
                    "type": gap["search_type"],
                    "query": gap["suggested_query"],
                    "reason": gap["reason"],
                    "priority": gap["priority"],
                    "suggested_by": self.name,
                }
                for gap in gaps
            ]
            leads.extend(data_gap_leads)

            # 3. Generate relationship-based leads
            relationship_leads = self._discover_hidden_relationships(found)
            leads.extend(relationship_leads)

            # 4. Generate contradiction-based leads
            if contradictions:
                contra_leads = self._generate_contradiction_leads(contradictions)
                leads.extend(contra_leads)

            # 5. Deduplicate and prioritize
            leads = self._deduplicate_leads(leads)
            leads = self._prioritize_leads(leads)

            data = {
                "total_leads_generated": len(leads),
                "lead_sources": {
                    "profile_extraction": len(profile_leads),
                    "data_gaps": len(data_gap_leads),
                    "relationships": len(relationship_leads),
                },
                "data_gaps": gaps,
            }

            if leads:
                findings.append({
                    "type": "investigation_leads",
                    "source": self.name,
                    "summary": f"Generated {len(leads)} investigation leads — {sum(1 for l in leads if l.get('priority') == 'high')} high priority",
                    "data": {"lead_count": len(leads), "top_leads": leads[:5]},
                })

        except Exception as e:
            errors.append(str(e))

        self._end_execution(success=len(errors) == 0)
        return self._create_result(
            success=len(errors) == 0,
            data=data, findings=findings,
            leads=leads, errors=errors,
        )

    def _extract_profile_leads(self, results: list[dict]) -> list[dict]:
        """Extract investigation leads from profile data."""
        leads = []
        seen = set()

        for r in results:
            extra = r.get("extra", {})
            source = r.get("source", "")

            # Email leads
            email = extra.get("email")
            if email and email not in seen:
                seen.add(email)
                leads.append({
                    "type": "email",
                    "query": email,
                    "reason": f"Email discovered on {source}",
                    "priority": "high",
                    "suggested_by": self.name,
                    "context": f"Check breach databases and email services for {email}",
                })

            # Twitter/social linked accounts
            twitter = extra.get("twitter")
            if twitter and twitter not in seen:
                seen.add(twitter)
                leads.append({
                    "type": "username",
                    "query": twitter,
                    "reason": f"Twitter account linked from {source}",
                    "priority": "high",
                    "suggested_by": self.name,
                })

            github = extra.get("github")
            if github and github not in seen:
                seen.add(github)
                leads.append({
                    "type": "username",
                    "query": github,
                    "reason": f"GitHub account linked from {source}",
                    "priority": "medium",
                    "suggested_by": self.name,
                })

            # Website leads
            website = extra.get("blog") or extra.get("website")
            if website and website.startswith("http") and website not in seen:
                seen.add(website)
                from urllib.parse import urlparse
                try:
                    domain = urlparse(website).netloc
                    if domain:
                        leads.append({
                            "type": "domain",
                            "query": domain,
                            "reason": f"Personal website linked from {source}",
                            "priority": "high",
                            "suggested_by": self.name,
                            "context": f"Analyze domain WHOIS, SSL, and subdomains",
                        })
                except Exception:
                    pass

            # Company/org leads
            company = extra.get("company")
            if company and company not in seen:
                seen.add(company)
                leads.append({
                    "type": "keyword",
                    "query": company,
                    "reason": f"Organization affiliated with target on {source}",
                    "priority": "medium",
                    "suggested_by": self.name,
                })

        return leads

    def _identify_data_gaps(self, results: list[dict], query: str) -> list[dict]:
        """Identify what data is missing and suggest searches to fill gaps."""
        gaps = []
        has_email = any(r.get("extra", {}).get("email") for r in results)
        has_location = any(r.get("extra", {}).get("location") for r in results)
        has_website = any(r.get("extra", {}).get("blog") or r.get("extra", {}).get("website") for r in results)

        if not has_email:
            gaps.append({
                "data_type": "email",
                "search_type": "email",
                "suggested_query": f"{query}@gmail.com",
                "reason": "No email found — try common email patterns",
                "priority": "medium",
            })

        if not has_location:
            gaps.append({
                "data_type": "location",
                "search_type": "keyword",
                "suggested_query": f'"{query}" location OR address OR city',
                "reason": "No location data found — search for location mentions",
                "priority": "low",
            })

        if not has_website:
            gaps.append({
                "data_type": "website",
                "search_type": "domain",
                "suggested_query": f"{query}.com",
                "reason": "No personal website found — check common domain patterns",
                "priority": "low",
            })

        # Check for breach data gap
        gaps.append({
            "data_type": "breach_data",
            "search_type": "email",
            "suggested_query": query,
            "reason": "Breach database check not performed",
            "priority": "high",
        })

        return gaps

    def _discover_hidden_relationships(self, results: list[dict]) -> list[dict]:
        """Discover non-obvious relationships between data points."""
        leads = []
        
        # Find platforms where the user mentions other usernames
        mentioned_users = set()
        for r in results:
            desc = (r.get("description", "") or "").lower()
            bio = (r.get("extra", {}).get("bio", "") or "").lower()
            text = f"{desc} {bio}"
            
            import re
            # Find @mentions
            mentions = re.findall(r'@([a-zA-Z0-9_]{3,20})', text)
            for m in mentions:
                mentioned_users.add(m)

        # Suggest investigating mentioned users
        for username in list(mentioned_users)[:5]:
            leads.append({
                "type": "username",
                "query": username,
                "reason": "Username mentioned in target's profile/bio — possible associate",
                "priority": "medium",
                "suggested_by": self.name,
                "context": "This person may be connected to the target",
            })

        return leads

    def _generate_contradiction_leads(self, contradictions: list[dict]) -> list[dict]:
        """Generate leads based on detected contradictions."""
        leads = []
        for c in contradictions:
            if c.get("type") == "location_mismatch":
                evidence = c.get("evidence", {})
                loc_a = evidence.get("location_a", {}).get("value", "")
                loc_b = evidence.get("location_b", {}).get("value", "")
                if loc_a:
                    leads.append({
                        "type": "keyword",
                        "query": loc_a,
                        "reason": f"Investigate claimed location: {loc_a}",
                        "priority": "high",
                        "suggested_by": self.name,
                    })
        return leads[:3]

    def _deduplicate_leads(self, leads: list[dict]) -> list[dict]:
        """Remove duplicate leads."""
        seen = set()
        unique = []
        for lead in leads:
            key = f"{lead.get('type', '')}:{lead.get('query', '')}"
            if key not in seen:
                seen.add(key)
                unique.append(lead)
        return unique

    def _prioritize_leads(self, leads: list[dict]) -> list[dict]:
        """Sort leads by priority."""
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        return sorted(leads, key=lambda x: priority_order.get(x.get("priority", "low"), 3))
