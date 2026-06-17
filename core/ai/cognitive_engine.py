"""
ONIX — AI Cognitive Engine (Ollama-Native)
Local AI orchestrator with tool calling, investigation reasoning,
and memory system. Works entirely offline via Ollama.

Supports: llama3, mistral, qwen, deepseek, gemma2, phi3
"""
import json
import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

logger = logging.getLogger(__name__)


class OllamaCognitiveEngine:
    """
    AI investigation assistant powered by local Ollama models.
    Features: tool calling, investigation memory, evidence summarization.
    """

    DEFAULT_MODEL = "llama3:8b"
    OLLAMA_URL = "http://localhost:11434"

    # Available tools the AI can call
    TOOLS = {
        "search_username": {
            "description": "Search for a username across social media platforms",
            "params": ["username"],
        },
        "search_email": {
            "description": "Analyze an email address — breach check, social discovery",
            "params": ["email"],
        },
        "search_phone": {
            "description": "Analyze a phone number — carrier, location, social links",
            "params": ["phone"],
        },
        "search_domain": {
            "description": "Analyze a domain — DNS, WHOIS, subdomains, reputation",
            "params": ["domain"],
        },
        "search_ip": {
            "description": "Analyze an IP address — geolocation, threat feeds",
            "params": ["ip"],
        },
        "search_datasets": {
            "description": "Search local breach/leak datasets for matches",
            "params": ["query"],
        },
        "graph_analyze": {
            "description": "Analyze entity relationships in the investigation graph",
            "params": ["entity"],
        },
        "timeline_build": {
            "description": "Build a chronological timeline from investigation events",
            "params": ["case_id"],
        },
    }

    def __init__(self, model: str = None):
        self.model = model or self.DEFAULT_MODEL
        self._memory = []           # Investigation memory
        self._tool_results = {}     # Cached tool results
        self._conversation = []     # Chat history for context
        self._available = None      # Cached availability

    # ─── Availability Check ──────────────────────
    async def is_available(self) -> bool:
        """Check if Ollama is running."""
        if self._available is not None:
            return self._available
        if not HAS_HTTPX:
            self._available = False
            return False
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                resp = await client.get(f"{self.OLLAMA_URL}/api/tags")
                self._available = resp.status_code == 200
        except Exception:
            self._available = False
        return self._available

    def is_available_sync(self) -> bool:
        """Synchronous availability check."""
        if not HAS_HTTPX:
            return False
        try:
            with httpx.Client(timeout=3) as client:
                resp = client.get(f"{self.OLLAMA_URL}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def get_available_models(self) -> list:
        """List available Ollama models."""
        if not HAS_HTTPX:
            return []
        try:
            with httpx.Client(timeout=5) as client:
                resp = client.get(f"{self.OLLAMA_URL}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    return [m["name"] for m in data.get("models", [])]
        except Exception:
            pass
        return []

    # ─── Core AI Functions ───────────────────────
    async def analyze_investigation(self, workspace_state: dict) -> dict:
        """AI analyzes the current investigation state and suggests next actions."""
        entities = workspace_state.get("entities", [])
        evidence_count = workspace_state.get("evidence_count", 0)
        timeline = workspace_state.get("timeline", [])

        entity_summary = "\n".join(
            f"- {e['value']} ({e['type']}, confidence: {e['confidence']:.0%})"
            for e in entities[:20]
        )

        prompt = f"""You are ONIX, an expert OSINT investigation analyst.

Current Investigation State:
- Entities discovered: {len(entities)}
- Evidence items: {evidence_count}
- Timeline events: {len(timeline)}

Discovered Entities:
{entity_summary or 'None yet'}

Recent Timeline:
{self._format_timeline(timeline[-10:])}

Based on this investigation state, provide:
1. SITUATION ASSESSMENT (2-3 sentences)
2. KEY FINDINGS (bullet points)
3. RISK ASSESSMENT (Low/Medium/High/Critical with reasoning)
4. RECOMMENDED NEXT ACTIONS (specific, actionable steps)
5. ENTITY CONNECTIONS (any patterns or links you see)

Be concise and analytical. Focus on actionable intelligence."""

        response = await self._generate(prompt)
        return {
            "analysis": response,
            "model": self.model,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "context_size": len(entities) + evidence_count,
        }

    async def summarize_results(self, query: str, results: list) -> str:
        """AI summarizes search results into an intelligence brief."""
        if not results:
            return "No results to summarize."

        found = [r for r in results if r.get("status") == "found"]
        result_text = "\n".join(
            f"- [{r.get('source', '?')}] {r.get('title', '?')}: "
            f"{(r.get('description') or '')[:150]}"
            for r in found[:15]
        )

        prompt = f"""You are an OSINT analyst. Summarize these intelligence findings.

Query: {query}
Total Results: {len(results)}
Confirmed Hits: {len(found)}

Key Findings:
{result_text}

Provide a brief intelligence summary (3-5 paragraphs):
1. Who/what was found
2. Key data points discovered
3. Risk assessment
4. Recommended follow-up actions"""

        return await self._generate(prompt)

    async def suggest_tools(self, query: str) -> list:
        """AI suggests which investigation tools to use for a given query."""
        prompt = f"""Given the investigation query: "{query}"

Available investigation tools:
{json.dumps(self.TOOLS, indent=2)}

Return a JSON array of recommended tools in priority order.
Each entry: {{"tool": "tool_name", "reason": "why this tool"}}
Return ONLY the JSON array, nothing else."""

        response = await self._generate(prompt)
        try:
            # Try to extract JSON from response
            start = response.find("[")
            end = response.rfind("]") + 1
            if start >= 0 and end > start:
                return json.loads(response[start:end])
        except Exception:
            pass
        return [{"tool": "search_datasets", "reason": "Default: search local data"}]

    async def explain_entity(self, entity_value: str, entity_type: str,
                             evidence: list = None) -> str:
        """AI explains what is known about an entity."""
        evidence_text = ""
        if evidence:
            evidence_text = "\n".join(
                f"- {e.get('title', '?')} (source: {e.get('source', '?')})"
                for e in evidence[:10]
            )

        prompt = f"""Explain what we know about this entity:
Value: {entity_value}
Type: {entity_type}
Evidence:
{evidence_text or 'No evidence collected yet'}

Provide: identity assessment, risk level, and recommended next steps."""

        return await self._generate(prompt)

    # ─── Investigation Memory ────────────────────
    def remember(self, key: str, value: str):
        """Store information in investigation memory."""
        self._memory.append({
            "key": key,
            "value": value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def recall(self, key: str = None) -> list:
        """Recall investigation memory, optionally filtered by key."""
        if key:
            return [m for m in self._memory if key.lower() in m["key"].lower()]
        return self._memory

    def get_memory_context(self) -> str:
        """Get formatted memory for AI context injection."""
        if not self._memory:
            return "No prior investigation memory."
        return "\n".join(
            f"[{m['timestamp'][:10]}] {m['key']}: {m['value']}"
            for m in self._memory[-20:]
        )

    # ─── Internal Helpers ────────────────────────
    async def _generate(self, prompt: str, system: str = None) -> str:
        """Generate text using Ollama."""
        if not HAS_HTTPX:
            return "[AI unavailable: httpx not installed]"

        system_prompt = system or (
            "You are ONIX, an expert OSINT and digital forensics analyst. "
            "Be concise, analytical, and professional. "
            "Focus on actionable intelligence."
        )

        # Add memory context
        memory = self.get_memory_context()
        if memory != "No prior investigation memory.":
            system_prompt += f"\n\nInvestigation Memory:\n{memory}"

        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {
                "temperature": 0.4,
                "num_predict": 2000,
                "top_p": 0.9,
            }
        }

        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    f"{self.OLLAMA_URL}/api/generate",
                    json=payload
                )
                if resp.status_code == 200:
                    data = resp.json()
                    response = data.get("response", "")
                    # Store in conversation
                    self._conversation.append({
                        "role": "user", "content": prompt[:500]
                    })
                    self._conversation.append({
                        "role": "assistant", "content": response[:500]
                    })
                    return response
                return f"[Ollama error: HTTP {resp.status_code}]"
        except httpx.ConnectError:
            return "[Ollama not running. Start with: ollama serve]"
        except Exception as e:
            return f"[AI error: {str(e)[:200]}]"

    def _generate_sync(self, prompt: str) -> str:
        """Synchronous wrapper for generate."""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self._generate(prompt))
        finally:
            loop.close()

    def _format_timeline(self, events: list) -> str:
        if not events:
            return "No events yet."
        return "\n".join(
            f"[{e['timestamp'][:19]}] {e['type']}: {e['description']}"
            for e in events
        )


class AIAssistantPanel:
    """
    Bridge between the OllamaCognitiveEngine and the UI.
    Provides synchronous methods for the PyQt6 interface.
    """

    def __init__(self):
        self._engine = OllamaCognitiveEngine()

    def check_status(self) -> dict:
        """Check AI availability and list models."""
        available = self._engine.is_available_sync()
        models = self._engine.get_available_models() if available else []
        return {
            "available": available,
            "model": self._engine.model,
            "models": models,
            "memory_size": len(self._engine._memory),
        }

    def set_model(self, model: str):
        """Switch the active AI model."""
        self._engine.model = model

    def analyze_sync(self, workspace_state: dict) -> dict:
        """Run AI analysis synchronously."""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(
                self._engine.analyze_investigation(workspace_state)
            )
        finally:
            loop.close()

    def summarize_sync(self, query: str, results: list) -> str:
        """Summarize results synchronously."""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(
                self._engine.summarize_results(query, results)
            )
        finally:
            loop.close()

    def remember(self, key: str, value: str):
        self._engine.remember(key, value)

    def recall(self, key: str = None) -> list:
        return self._engine.recall(key)
