"""
ONIX — Repository
Data access layer for all CRUD operations across all models
"""
import json
import logging
from datetime import datetime, timezone
from core.db.database import get_session
from core.db.repository_errors import RepositoryError, repository_safe

logger = logging.getLogger(__name__)
from core.db.models import (
    Search, Result, Entity, Report, AuditLog,
    Profile, AccountDetail, Breach, Location, Correlation,
    Monitor, Alert, APIKey, SearchPreset, Tag,
    ForensicEvidence, InvestigationCase,
)


class Repository:
    # ═══════════════════════════════════════════
    # Search & Results
    # ═══════════════════════════════════════════

    @repository_safe(reraise=True)
    def save_search(self, query: str, search_type: str, results: list[dict],
                    filters: dict = None, duration: float = 0, case_id: int = None) -> int:
        with get_session() as s:
            search = Search(
                query=query, search_type=search_type,
                result_count=len(results),
                filters_json=json.dumps(filters or {}),
                duration_seconds=duration,
                case_id=case_id,
            )
            s.add(search)
            s.flush()
            for r in results:
                try:
                    content_payload = json.dumps(r, ensure_ascii=False, default=str)
                except TypeError:
                    content_payload = r.get("content", "")
                result = Result(
                    search_id=search.id, source=r.get("source"),
                    url=r.get("url"), title=r.get("title"),
                    description=r.get("description"), content=content_payload,
                    status=r.get("status"), response_time=r.get("response_time"),
                    status_code=r.get("status_code"),
                    category=r.get("category"), country=r.get("country"),
                    case_id=case_id,
                )
                s.add(result)
            return search.id

    @repository_safe(default=[], reraise=False)
    def get_search_history(self, limit: int = 50) -> list[dict]:
        with get_session() as s:
            searches = s.query(Search).order_by(Search.timestamp.desc()).limit(limit).all()
            return [{"id": sr.id, "query": sr.query, "type": sr.search_type,
                      "date": sr.timestamp.strftime("%Y-%m-%d %H:%M"),
                      "result_count": sr.result_count,
                      "duration": sr.duration_seconds} for sr in searches]

    def get_recent_searches(self, limit: int = 8) -> list[dict]:
        """Alias for dashboard recent activity feed."""
        return self.get_search_history(limit=limit)

    @repository_safe(default=[], reraise=False)
    def get_results(self, search_id: int) -> list[dict]:
        with get_session() as s:
            results = s.query(Result).filter(Result.search_id == search_id).all()
            restored = []
            for r in results:
                payload = {}
                if r.content:
                    try:
                        parsed = json.loads(r.content)
                        if isinstance(parsed, dict):
                            payload = parsed
                    except Exception:
                        payload = {"content": r.content}
                payload.update({
                    "source": r.source, "url": r.url, "title": r.title,
                    "description": r.description, "status": r.status,
                    "response_time": r.response_time, "category": r.category,
                    "country": r.country,
                })
                restored.append(payload)
            return restored

    @repository_safe(default=False, reraise=False)
    def delete_search(self, search_id: int) -> bool:
        """Delete a search history item and its direct results."""
        with get_session() as s:
            search = s.get(Search, search_id)
            if not search:
                return False

            s.query(Entity).filter(Entity.source_search_id == search_id).delete(
                synchronize_session=False
            )
            s.query(Breach).filter(Breach.search_id == search_id).update(
                {"search_id": None}, synchronize_session=False
            )
            s.query(Location).filter(Location.search_id == search_id).update(
                {"search_id": None}, synchronize_session=False
            )
            s.query(Report).filter(Report.search_id == search_id).update(
                {"search_id": None}, synchronize_session=False
            )
            s.query(ForensicEvidence).filter(ForensicEvidence.search_id == search_id).update(
                {"search_id": None}, synchronize_session=False
            )
            s.delete(search)
            return True

    def save_entities(self, search_id: int, entities: list[dict], profile_id: int = None):
        with get_session() as s:
            for e in entities:
                entity = Entity(
                    text=e.get("text", ""), label=e.get("label", ""),
                    category=e.get("category", ""), source_search_id=search_id,
                    confidence=e.get("confidence", 1.0), profile_id=profile_id,
                )
                s.add(entity)

    # ═══════════════════════════════════════════
    # Profiles
    # ═══════════════════════════════════════════

    def save_profile(self, profile_data: dict) -> int:
        with get_session() as s:
            profile = Profile(
                query=profile_data.get("query", ""),
                display_name=profile_data.get("display_name"),
                real_name=profile_data.get("real_name"),
                avatar_url=profile_data.get("avatar_url"),
                bio=profile_data.get("bio"),
                location=profile_data.get("location"),
                country=profile_data.get("country"),
                email=profile_data.get("email"),
                phone=profile_data.get("phone"),
                website=profile_data.get("website"),
                estimated_age=profile_data.get("estimated_age"),
                languages=json.dumps(profile_data.get("languages", [])),
                interests=json.dumps(profile_data.get("interests", [])),
                skills=json.dumps(profile_data.get("skills", [])),
                risk_score=profile_data.get("risk_score", 0),
                footprint_score=profile_data.get("footprint_score", 0),
                threat_level=profile_data.get("threat_level", "info"),
                total_accounts=profile_data.get("total_accounts", 0),
                total_followers=profile_data.get("total_followers", 0),
                sentiment_score=profile_data.get("sentiment_score"),
                summary=profile_data.get("summary"),
            )
            s.add(profile)
            s.flush()
            return profile.id

    def get_profile(self, profile_id: int) -> dict:
        with get_session() as s:
            p = s.query(Profile).filter(Profile.id == profile_id).first()
            if not p:
                return {}
            return {
                "id": p.id, "query": p.query, "display_name": p.display_name,
                "real_name": p.real_name, "avatar_url": p.avatar_url,
                "bio": p.bio, "location": p.location, "country": p.country,
                "email": p.email, "phone": p.phone, "website": p.website,
                "estimated_age": p.estimated_age,
                "languages": json.loads(p.languages or "[]"),
                "interests": json.loads(p.interests or "[]"),
                "skills": json.loads(p.skills or "[]"),
                "risk_score": p.risk_score, "footprint_score": p.footprint_score,
                "threat_level": p.threat_level,
                "total_accounts": p.total_accounts,
                "total_followers": p.total_followers,
                "sentiment_score": p.sentiment_score,
                "summary": p.summary,
                "created_at": p.created_at.strftime("%Y-%m-%d %H:%M") if p.created_at else "",
            }

    def get_profile_by_query(self, query: str) -> dict:
        with get_session() as s:
            p = s.query(Profile).filter(Profile.query == query).order_by(
                Profile.created_at.desc()).first()
            if not p:
                return {}
            return self.get_profile(p.id)

    def update_profile(self, profile_id: int, updates: dict):
        with get_session() as s:
            p = s.query(Profile).filter(Profile.id == profile_id).first()
            if p:
                for key, val in updates.items():
                    if key in ("languages", "interests", "skills") and isinstance(val, list):
                        val = json.dumps(val)
                    if hasattr(p, key):
                        setattr(p, key, val)

    # ═══════════════════════════════════════════
    # Account Details
    # ═══════════════════════════════════════════

    def save_account(self, profile_id: int, account_data: dict) -> int:
        with get_session() as s:
            acc = AccountDetail(
                profile_id=profile_id,
                platform=account_data.get("platform", ""),
                username=account_data.get("username"),
                url=account_data.get("url"),
                display_name=account_data.get("display_name"),
                bio=account_data.get("bio"),
                avatar_url=account_data.get("avatar_url"),
                location=account_data.get("location"),
                followers=account_data.get("followers"),
                following=account_data.get("following"),
                posts_count=account_data.get("posts_count"),
                joined_date=account_data.get("joined_date"),
                verified=account_data.get("verified", False),
                category=account_data.get("category"),
                extra_data=json.dumps(account_data.get("extra_data", {})),
            )
            s.add(acc)
            s.flush()
            return acc.id

    def get_accounts(self, profile_id: int) -> list[dict]:
        with get_session() as s:
            accounts = s.query(AccountDetail).filter(
                AccountDetail.profile_id == profile_id).all()
            return [{
                "id": a.id, "platform": a.platform, "username": a.username,
                "url": a.url, "display_name": a.display_name, "bio": a.bio,
                "avatar_url": a.avatar_url, "location": a.location,
                "followers": a.followers, "following": a.following,
                "posts_count": a.posts_count, "joined_date": a.joined_date,
                "verified": a.verified, "category": a.category,
                "extra_data": json.loads(a.extra_data or "{}"),
            } for a in accounts]

    # ═══════════════════════════════════════════
    # Breaches
    # ═══════════════════════════════════════════

    def save_breach(self, breach_data: dict, profile_id: int = None, search_id: int = None) -> int:
        with get_session() as s:
            breach = Breach(
                profile_id=profile_id, search_id=search_id,
                breach_name=breach_data.get("breach_name", ""),
                breach_date=breach_data.get("breach_date"),
                breach_domain=breach_data.get("breach_domain"),
                data_types=json.dumps(breach_data.get("data_types", [])),
                affected_count=breach_data.get("affected_count"),
                description=breach_data.get("description"),
                source=breach_data.get("source"),
                severity=breach_data.get("severity", "medium"),
            )
            s.add(breach)
            s.flush()
            return breach.id

    def get_breaches(self, profile_id: int = None, search_id: int = None) -> list[dict]:
        with get_session() as s:
            q = s.query(Breach)
            if profile_id:
                q = q.filter(Breach.profile_id == profile_id)
            elif search_id:
                q = q.filter(Breach.search_id == search_id)
            breaches = q.order_by(Breach.discovered_at.desc()).all()
            return [{
                "id": b.id, "breach_name": b.breach_name,
                "breach_date": b.breach_date, "breach_domain": b.breach_domain,
                "data_types": json.loads(b.data_types or "[]"),
                "affected_count": b.affected_count, "description": b.description,
                "severity": b.severity, "source": b.source,
            } for b in breaches]

    # ═══════════════════════════════════════════
    # Locations
    # ═══════════════════════════════════════════

    def save_location(self, loc_data: dict, profile_id: int = None, search_id: int = None) -> int:
        with get_session() as s:
            loc = Location(
                profile_id=profile_id, search_id=search_id,
                name=loc_data.get("name", ""),
                address=loc_data.get("address"),
                city=loc_data.get("city"), country=loc_data.get("country"),
                lat=loc_data.get("lat"), lng=loc_data.get("lng"),
                source=loc_data.get("source"),
                confidence=loc_data.get("confidence", 0.5),
                location_type=loc_data.get("location_type"),
            )
            s.add(loc)
            s.flush()
            return loc.id

    # ═══════════════════════════════════════════
    # Cases
    # ═══════════════════════════════════════════

    def create_case(self, title: str, description: str = "", priority: str = "P3",
                    tags: list = None) -> int:
        return self.create_investigation_case(
            title=title,
            description=description,
            priority=priority,
            tags=tags,
        )["id"]

    def get_cases(self, status: str = None) -> list[dict]:
        cases = self.get_investigation_cases(status=status)
        for case in cases:
            case["item_count"] = case.get("evidence_count", 0)
        return cases

    def get_case(self, case_id: int) -> dict:
        return self.get_investigation_case(case_id=case_id)

    def update_case(self, case_id: int, updates: dict):
        self.update_investigation_case(case_id, updates)

    def add_case_item(self, case_id: int, item_type: str, title: str = "",
                      content: str = "", item_id: int = None, tags: list = None) -> int:
        from core.evidence.provenance_engine import ProvenanceEngine
        card = ProvenanceEngine(case_id=case_id).create_manual(
            title=title or item_type,
            description=content,
            evidence_type=item_type or "case_item",
            raw_data={"item_id": item_id, "content": content},
            tags=tags or [],
        )
        return card["id"]

    def get_case_items(self, case_id: int) -> list[dict]:
        return self.get_evidence_cards(case_id=case_id, limit=500)

    # ═══════════════════════════════════════════
    # Monitors & Alerts
    # ═══════════════════════════════════════════

    def create_monitor(self, query: str, search_type: str, schedule: str = "daily",
                       filters: dict = None) -> int:
        with get_session() as s:
            monitor = Monitor(
                query=query, search_type=search_type,
                schedule=schedule, filters_json=json.dumps(filters or {}),
            )
            s.add(monitor)
            s.flush()
            return monitor.id

    def get_monitors(self, active_only: bool = True) -> list[dict]:
        with get_session() as s:
            q = s.query(Monitor)
            if active_only:
                q = q.filter(Monitor.is_active == True)
            monitors = q.order_by(Monitor.created_at.desc()).all()
            return [{
                "id": m.id, "query": m.query, "search_type": m.search_type,
                "schedule": m.schedule, "is_active": m.is_active,
                "last_run": m.last_run.strftime("%Y-%m-%d %H:%M") if m.last_run else "Never",
                "total_runs": m.total_runs,
                "alert_count": len(m.alerts) if m.alerts else 0,
            } for m in monitors]

    def create_alert(self, alert_type: str, title: str, message: str = "",
                     severity: str = "info", monitor_id: int = None, data: dict = None) -> int:
        with get_session() as s:
            alert = Alert(
                monitor_id=monitor_id, alert_type=alert_type,
                title=title, message=message,
                severity=severity, data_json=json.dumps(data or {}),
            )
            s.add(alert)
            s.flush()
            return alert.id

    def get_alerts(self, unread_only: bool = False, limit: int = 50) -> list[dict]:
        with get_session() as s:
            q = s.query(Alert)
            if unread_only:
                q = q.filter(Alert.is_read == False)
            alerts = q.order_by(Alert.created_at.desc()).limit(limit).all()
            return [{
                "id": a.id, "alert_type": a.alert_type, "title": a.title,
                "message": a.message, "severity": a.severity,
                "is_read": a.is_read,
                "created_at": a.created_at.strftime("%Y-%m-%d %H:%M") if a.created_at else "",
            } for a in alerts]

    def mark_alert_read(self, alert_id: int):
        with get_session() as s:
            alert = s.query(Alert).filter(Alert.id == alert_id).first()
            if alert:
                alert.is_read = True

    # ═══════════════════════════════════════════
    # API Keys
    # ═══════════════════════════════════════════

    def save_api_key(self, service: str, key_encrypted: str, rate_limit: int = None):
        with get_session() as s:
            existing = s.query(APIKey).filter(APIKey.service == service).first()
            if existing:
                existing.key_encrypted = key_encrypted
                existing.rate_limit = rate_limit
                existing.is_active = True
            else:
                api_key = APIKey(service=service, key_encrypted=key_encrypted,
                                rate_limit=rate_limit)
                s.add(api_key)

    def get_api_key(self, service: str) -> str:
        with get_session() as s:
            key = s.query(APIKey).filter(
                APIKey.service == service, APIKey.is_active == True).first()
            if key:
                key.usage_count += 1
                key.last_used = datetime.now(timezone.utc)
                return key.key_encrypted
            return ""

    def get_all_api_keys(self) -> list[dict]:
        with get_session() as s:
            keys = s.query(APIKey).all()
            return [{
                "service": k.service, "is_active": k.is_active,
                "usage_count": k.usage_count,
                "last_used": k.last_used.strftime("%Y-%m-%d %H:%M") if k.last_used else "Never",
                "has_key": bool(k.key_encrypted),
            } for k in keys]

    # ═══════════════════════════════════════════
    # Search Presets
    # ═══════════════════════════════════════════

    def save_preset(self, name: str, filters: dict, search_type: str = None) -> int:
        with get_session() as s:
            preset = SearchPreset(
                name=name, search_type=search_type,
                filters_json=json.dumps(filters),
            )
            s.add(preset)
            s.flush()
            return preset.id

    def get_presets(self) -> list[dict]:
        with get_session() as s:
            presets = s.query(SearchPreset).order_by(SearchPreset.name).all()
            return [{
                "id": p.id, "name": p.name, "search_type": p.search_type,
                "filters": json.loads(p.filters_json or "{}"),
                "is_default": p.is_default,
            } for p in presets]

    # ═══════════════════════════════════════════
    # Tags
    # ═══════════════════════════════════════════

    def create_tag(self, name: str, color: str = "#06b6d4") -> int:
        with get_session() as s:
            tag = Tag(name=name, color=color)
            s.add(tag)
            s.flush()
            return tag.id

    def get_tags(self) -> list[dict]:
        with get_session() as s:
            tags = s.query(Tag).order_by(Tag.name).all()
            return [{"id": t.id, "name": t.name, "color": t.color,
                     "usage_count": t.usage_count} for t in tags]

    # ═══════════════════════════════════════════
    # Reports & Audit
    # ═══════════════════════════════════════════

    def log_action(self, action: str, details: str = "", severity: str = "info"):
        with get_session() as s:
            log = AuditLog(action=action, details=details, severity=severity)
            s.add(log)

    def save_report(self, title: str, fmt: str, filepath: str,
                    search_id: int = None, case_id: int = None) -> int:
        with get_session() as s:
            report = Report(title=title, format=fmt, filepath=filepath,
                            search_id=search_id, case_id=case_id)
            s.add(report)
            s.flush()
            return report.id

    # ═══════════════════════════════════════════
    # Statistics
    # ═══════════════════════════════════════════

    def get_stats(self) -> dict:
        with get_session() as s:
            return {
                "total_searches": s.query(Search).count(),
                "total_results": s.query(Result).count(),
                "total_entities": s.query(Entity).count(),
                "total_reports": s.query(Report).count(),
                "total_profiles": s.query(Profile).count(),
                "total_breaches": s.query(Breach).count(),
                "total_cases": s.query(InvestigationCase).count(),
                "total_monitors": s.query(Monitor).filter(Monitor.is_active == True).count(),
                "unread_alerts": s.query(Alert).filter(Alert.is_read == False).count(),
            }

    def get_analytics(self) -> dict:
        with get_session() as s:
            from sqlalchemy import func
            # Search type distribution
            type_dist = s.query(Search.search_type, func.count(Search.id)).group_by(
                Search.search_type).all()
            # Results by status
            status_dist = s.query(Result.status, func.count(Result.id)).group_by(
                Result.status).all()
            # Searches per day (last 30)
            daily = s.query(
                func.date(Search.timestamp), func.count(Search.id)
            ).group_by(func.date(Search.timestamp)).order_by(
                func.date(Search.timestamp).desc()).limit(30).all()

            return {
                "search_type_distribution": {t: c for t, c in type_dist},
                "result_status_distribution": {st: c for st, c in status_dist},
                "daily_searches": {str(d): c for d, c in daily},
            }

    # ═══════════════════════════════════════════
    # Investigation Cases (v2 Case-Centric)
    # ═══════════════════════════════════════════

    def create_investigation_case(self, title: str, description: str = "",
                                   priority: str = "P3", tags: list = None,
                                   investigator: str = "default") -> dict:
        """Create a new investigation case. Returns dict with id and uuid."""
        import uuid as uuid_mod
        from core.db.models import InvestigationCase
        with get_session() as s:
            case = InvestigationCase(
                uuid=str(uuid_mod.uuid4()),
                title=title,
                description=description,
                priority=priority,
                tags_json=json.dumps(tags or []),
                investigator=investigator,
            )
            s.add(case)
            s.flush()
            return {"id": case.id, "uuid": case.uuid, "title": case.title}

    def get_investigation_case(self, case_id: int = None, case_uuid: str = None) -> dict:
        from core.db.models import InvestigationCase
        with get_session() as s:
            if case_uuid:
                c = s.query(InvestigationCase).filter(
                    InvestigationCase.uuid == case_uuid).first()
            elif case_id:
                c = s.query(InvestigationCase).filter(
                    InvestigationCase.id == case_id).first()
            else:
                return {}
            if not c:
                return {}
            return {
                "id": c.id, "uuid": c.uuid, "title": c.title,
                "description": c.description, "status": c.status,
                "priority": c.priority,
                "tags": json.loads(c.tags_json or "[]"),
                "investigator": c.investigator,
                "entity_count": c.entity_count,
                "evidence_count": c.evidence_count,
                "lead_count": c.lead_count,
                "notes": c.notes,
                "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
                "updated_at": c.updated_at.strftime("%Y-%m-%d %H:%M") if c.updated_at else "",
            }

    def get_investigation_cases(self, status: str = None) -> list[dict]:
        from core.db.models import InvestigationCase
        with get_session() as s:
            q = s.query(InvestigationCase)
            if status:
                q = q.filter(InvestigationCase.status == status)
            cases = q.order_by(InvestigationCase.updated_at.desc()).all()
            return [{
                "id": c.id, "uuid": c.uuid, "title": c.title,
                "status": c.status, "priority": c.priority,
                "tags": json.loads(c.tags_json or "[]"),
                "entity_count": c.entity_count,
                "evidence_count": c.evidence_count,
                "lead_count": c.lead_count,
                "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
            } for c in cases]

    def update_investigation_case(self, case_id: int, updates: dict):
        from core.db.models import InvestigationCase
        with get_session() as s:
            case = s.query(InvestigationCase).filter(
                InvestigationCase.id == case_id).first()
            if case:
                for key, val in updates.items():
                    if key == "tags" and isinstance(val, list):
                        setattr(case, "tags_json", json.dumps(val))
                    elif hasattr(case, key):
                        setattr(case, key, val)

    # ═══════════════════════════════════════════
    # Evidence Cards (Immutable Evidence)
    # ═══════════════════════════════════════════

    def create_evidence_card(self, title: str, case_id: int = None,
                              description: str = "", evidence_type: str = "generic",
                              source_platform: str = "", source_url: str = "",
                              raw_data: dict = None, confidence: float = 0.5,
                              tags: list = None, sha256_override: str = None) -> dict:
        """Create an immutable evidence card. Returns dict with id and uuid."""
        import uuid as uuid_mod
        import hashlib
        from core.db.models import EvidenceCardDB
        with get_session() as s:
            ev_uuid = str(uuid_mod.uuid4())
            raw_json = json.dumps(raw_data or {}, default=str, ensure_ascii=False)

            # Compute SHA-256 lock
            core_payload = json.dumps({
                "uuid": ev_uuid, "title": title, "description": description,
                "source_platform": source_platform, "source_url": source_url,
                "evidence_type": evidence_type, "raw_data": raw_data or {},
            }, sort_keys=True, default=str)
            sha256 = sha256_override or hashlib.sha256(core_payload.encode("utf-8")).hexdigest()

            card = EvidenceCardDB(
                uuid=ev_uuid,
                case_id=case_id,
                title=title,
                description=description,
                evidence_type=evidence_type,
                source_platform=source_platform,
                source_url=source_url,
                raw_data_json=raw_json,
                sha256=sha256,
                confidence=confidence,
                tags_json=json.dumps(tags or []),
                provenance_json=json.dumps([{
                    "action": "collected",
                    "actor": "system",
                    "source": source_platform,
                    "details": f"Evidence locked with SHA-256: {sha256[:16]}...",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }]),
                integrity_status="verified",
            )
            s.add(card)
            s.flush()

            # Update case evidence count
            if case_id:
                from core.db.models import InvestigationCase
                case = s.query(InvestigationCase).filter(
                    InvestigationCase.id == case_id).first()
                if case:
                    case.evidence_count = (case.evidence_count or 0) + 1

            return {"id": card.id, "uuid": card.uuid, "sha256": sha256}

    def get_evidence_cards(self, case_id: int = None, pinned_only: bool = False,
                           leads_only: bool = False, limit: int = 100) -> list[dict]:
        from core.db.models import EvidenceCardDB
        with get_session() as s:
            q = s.query(EvidenceCardDB)
            if case_id:
                q = q.filter(EvidenceCardDB.case_id == case_id)
            if pinned_only:
                q = q.filter(EvidenceCardDB.is_pinned == True)
            if leads_only:
                q = q.filter(EvidenceCardDB.is_lead == True)
            q = q.filter(EvidenceCardDB.is_noise == False)
            cards = q.order_by(EvidenceCardDB.created_at.desc()).limit(limit).all()
            return [{
                "id": c.id, "uuid": c.uuid, "title": c.title,
                "description": c.description, "evidence_type": c.evidence_type,
                "source_platform": c.source_platform, "source_url": c.source_url,
                "raw_data": json.loads(c.raw_data_json or "{}"),
                "sha256": c.sha256, "confidence": c.confidence,
                "tags": json.loads(c.tags_json or "[]"),
                "provenance": json.loads(c.provenance_json or "[]"),
                "is_pinned": c.is_pinned, "is_lead": c.is_lead,
                "is_noise": c.is_noise, "version": c.version,
                "integrity_status": c.integrity_status,
                "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else "",
            } for c in cards]

    def update_evidence_card(self, evidence_uuid: str, updates: dict):
        """Update mutable fields on evidence (pin/lead/noise/tags). Does NOT alter core data."""
        from core.db.models import EvidenceCardDB
        allowed_fields = {"is_pinned", "is_lead", "is_noise", "tags_json", "confidence"}
        with get_session() as s:
            card = s.query(EvidenceCardDB).filter(
                EvidenceCardDB.uuid == evidence_uuid).first()
            if card:
                for key, val in updates.items():
                    if key == "tags" and isinstance(val, list):
                        card.tags_json = json.dumps(val)
                    elif key in allowed_fields and hasattr(card, key):
                        setattr(card, key, val)

                # Append provenance for status changes
                provenance = json.loads(card.provenance_json or "[]")
                action = None
                if "is_pinned" in updates:
                    action = "pinned" if updates["is_pinned"] else "unpinned"
                elif "is_lead" in updates and updates["is_lead"]:
                    action = "verified"
                elif "is_noise" in updates and updates["is_noise"]:
                    action = "rejected"
                if action:
                    provenance.append({
                        "action": action,
                        "actor": "investigator",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
                    card.provenance_json = json.dumps(provenance)

    # ═══════════════════════════════════════════
    # Provenance Records
    # ═══════════════════════════════════════════

    def add_provenance_record(self, entity_uuid: str, action: str,
                               case_id: int = None, entity_type: str = "",
                               actor: str = "system", source: str = "",
                               target: str = "", details: str = "",
                               metadata: dict = None) -> int:
        import uuid as uuid_mod
        from core.db.models import ProvenanceRecordDB
        with get_session() as s:
            record = ProvenanceRecordDB(
                uuid=str(uuid_mod.uuid4()),
                case_id=case_id,
                entity_uuid=entity_uuid,
                entity_type=entity_type,
                action=action,
                actor=actor,
                source=source,
                target=target,
                details=details,
                metadata_json=json.dumps(metadata or {}),
            )
            s.add(record)
            s.flush()
            return record.id

    def get_provenance_trail(self, entity_uuid: str) -> list[dict]:
        from core.db.models import ProvenanceRecordDB
        with get_session() as s:
            records = s.query(ProvenanceRecordDB).filter(
                ProvenanceRecordDB.entity_uuid == entity_uuid
            ).order_by(ProvenanceRecordDB.timestamp.asc()).all()
            return [{
                "uuid": r.uuid, "action": r.action, "actor": r.actor,
                "source": r.source, "target": r.target, "details": r.details,
                "metadata": json.loads(r.metadata_json or "{}"),
                "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S") if r.timestamp else "",
            } for r in records]

    # ═══════════════════════════════════════════
    # Investigation Events (Replay Engine)
    # ═══════════════════════════════════════════

    def log_investigation_event(self, case_id: int, action: str,
                                 actor: str = "investigator",
                                 target_entity_uuid: str = "",
                                 target_entity_type: str = "",
                                 details: str = "",
                                 metadata: dict = None) -> int:
        import uuid as uuid_mod
        from core.db.models import InvestigationEventDB
        with get_session() as s:
            event = InvestigationEventDB(
                event_id=str(uuid_mod.uuid4()),
                case_id=case_id,
                actor=actor,
                action=action,
                target_entity_uuid=target_entity_uuid,
                target_entity_type=target_entity_type,
                details=details,
                metadata_json=json.dumps(metadata or {}),
            )
            s.add(event)
            s.flush()
            return event.id

    def get_investigation_events(self, case_id: int, limit: int = 200) -> list[dict]:
        from core.db.models import InvestigationEventDB
        with get_session() as s:
            events = s.query(InvestigationEventDB).filter(
                InvestigationEventDB.case_id == case_id
            ).order_by(InvestigationEventDB.timestamp.asc()).limit(limit).all()
            return [{
                "event_id": e.event_id, "actor": e.actor, "action": e.action,
                "target_entity_uuid": e.target_entity_uuid,
                "target_entity_type": e.target_entity_type,
                "details": e.details,
                "metadata": json.loads(e.metadata_json or "{}"),
                "timestamp": e.timestamp.strftime("%Y-%m-%d %H:%M:%S") if e.timestamp else "",
            } for e in events]

    # ═══════════════════════════════════════════
    # Pipeline Definitions
    # ═══════════════════════════════════════════

    def save_pipeline(self, name: str, nodes: list, edges: list,
                      case_id: int = None, description: str = "",
                      is_template: bool = False) -> dict:
        import uuid as uuid_mod
        from core.db.models import PipelineDefinition
        with get_session() as s:
            pipeline = PipelineDefinition(
                uuid=str(uuid_mod.uuid4()),
                case_id=case_id,
                name=name,
                description=description,
                nodes_json=json.dumps(nodes),
                edges_json=json.dumps(edges),
                is_template=is_template,
            )
            s.add(pipeline)
            s.flush()
            return {"id": pipeline.id, "uuid": pipeline.uuid}

    def get_pipelines(self, case_id: int = None,
                      templates_only: bool = False) -> list[dict]:
        from core.db.models import PipelineDefinition
        with get_session() as s:
            q = s.query(PipelineDefinition)
            if case_id:
                q = q.filter(PipelineDefinition.case_id == case_id)
            if templates_only:
                q = q.filter(PipelineDefinition.is_template == True)
            pipelines = q.order_by(PipelineDefinition.updated_at.desc()).all()
            return [{
                "id": p.id, "uuid": p.uuid, "name": p.name,
                "description": p.description,
                "nodes": json.loads(p.nodes_json or "[]"),
                "edges": json.loads(p.edges_json or "[]"),
                "is_template": p.is_template,
                "run_count": p.run_count,
                "last_run": p.last_run.strftime("%Y-%m-%d %H:%M") if p.last_run else "Never",
                "created_at": p.created_at.strftime("%Y-%m-%d %H:%M") if p.created_at else "",
            } for p in pipelines]
