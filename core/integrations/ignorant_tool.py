"""Ignorant — phone number → registered accounts (Instagram, Amazon, Snapchat). Free."""
from __future__ import annotations

from core.integrations.base import Integration


class IgnorantTool(Integration):
    name = "Ignorant (phone accounts)"
    pip_name = "ignorant"
    module_name = "ignorant"
    categories = {"phone"}

    def run(self, query: str) -> list[dict]:
        import asyncio
        import httpx
        import phonenumbers
        from ignorant.core import import_submodules, get_functions

        # Split into country code + national number (ignorant needs them apart).
        parsed = None
        for cand in (query.strip(), "+" + query.strip().lstrip("+")):
            try:
                parsed = phonenumbers.parse(cand, None)
                if phonenumbers.is_possible_number(parsed):
                    break
            except Exception:
                parsed = None
        if parsed is None:
            try:
                parsed = phonenumbers.parse(query.strip(), "EG")
            except Exception:
                return [self._result("Phone could not be parsed for account lookup",
                                     status="not_found", confidence=0)]

        country_code = str(parsed.country_code)
        national = str(parsed.national_number)

        functions = get_functions(import_submodules("ignorant.modules"))
        out: list = []

        async def _run():
            async with httpx.AsyncClient(timeout=10) as client:
                await asyncio.gather(
                    *[f(national, country_code, client, out) for f in functions],
                    return_exceptions=True,
                )

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(asyncio.wait_for(_run(), timeout=30))
        except asyncio.TimeoutError:
            pass
        finally:
            loop.close()

        results = []
        for item in out:
            if isinstance(item, dict) and item.get("exists"):
                name = item.get("name", "Unknown")
                results.append(self._result(
                    f"Account exists on {name}",
                    description=f"Phone +{country_code}{national} is registered on {name}",
                    verification="ignorant_verified", confidence=80,
                    extra={"platform": name},
                ))
        if not results:
            results.append(self._result(
                f"No accounts found via Ignorant ({len(functions)} platforms checked)",
                status="not_found", confidence=0))
        return results
