"""
ONIX — Unified Entity Schema (Pure Python)
==========================================
Defines all entity types used across the Case-Centric investigation model.
These are lightweight data containers used by agents, pipelines, and the
evidence system to exchange typed objects without ORM coupling.

Design:
  - Every entity has: uuid, created_at, updated_at, confidence, tags, provenance
  - Evidence is immutable: once created, mutations produce new versions
  - Provenance tracks the full lifecycle (Copied From / Pushed To / Pasted Into)
  - Confidence is computed via the 4-factor matrix (see confidence_matrix.py)
"""
import uuid
import json
import hashlib
from enum import Enum
from datetime import datetime, timezone
from dataclasses import dataclass, field, asdict
from typing import Optional, Any


# ═══════════════════════════════════════════════════════════════
# Entity Type Enumeration
# ═══════════════════════════════════════════════════════════════

class EntityType(str, Enum):
    """All entity types in the ONIX investigation schema."""
    PERSON = "person"
    ACCOUNT = "account"
    LOCATION = "location"
    MEDIA = "media"
    LEAD = "lead"
    NOTE = "note"
    REPORT = "report"
    EVIDENCE = "evidence"
    ORGANIZATION = "organization"
    PHONE = "phone"
    EMAIL = "email"
    DOMAIN = "domain"
    DEVICE = "device"


class ProvenanceAction(str, Enum):
    """Tracks how an entity moved through the investigation."""
    COLLECTED = "collected"           # Gathered from external source
    PINNED = "pinned"                 # Investigator marked as important
    SENT_TO_AGENT = "sent_to_agent"   # Forwarded to an AI agent
    EXTRACTED = "extracted"           # Data extracted by agent
    PUSHED_TO_GEO = "pushed_to_geo"   # Sent to geospatial engine
    PUSHED_TO_TIMELINE = "pushed_to_timeline"
    PUSHED_TO_GRAPH = "pushed_to_graph"
    CORRELATED = "correlated"         # Linked to another entity
    VERIFIED = "verified"             # Investigator manually verified
    REJECTED = "rejected"             # Investigator marked as noise
    MODIFIED = "modified"             # Content was updated (creates new version)
    EXPORTED = "exported"             # Included in a report
    ARCHIVED = "archived"             # Moved to archive


# ═══════════════════════════════════════════════════════════════
# Provenance Record
# ═══════════════════════════════════════════════════════════════

@dataclass
class Provenance:
    """
    A single provenance record documenting one step in an entity's lifecycle.
    These are immutable and append-only.
    """
    action: str               # ProvenanceAction value
    timestamp: str = ""       # ISO-8601 UTC timestamp
    actor: str = "system"     # Who performed this (investigator / agent name)
    source: str = ""          # Where the data came from (URL, platform, agent)
    target: str = ""          # Where the data went (agent name, map, timeline)
    details: str = ""         # Human-readable note
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Provenance":
        return cls(**{k: v for k, v in data.items()
                      if k in cls.__dataclass_fields__})


# ═══════════════════════════════════════════════════════════════
# Base Entity
# ═══════════════════════════════════════════════════════════════

@dataclass
class BaseEntity:
    """
    Abstract base for all entities in the ONIX investigation schema.
    
    Every entity MUST have:
      - uuid: Unique identifier (UUID4)
      - entity_type: EntityType enum value
      - created_at: ISO-8601 creation timestamp
      - updated_at: ISO-8601 last-update timestamp
      - confidence: Float 0.0-1.0 (computed via ConfidenceMatrix)
      - tags: List of string tags for filtering
      - provenance: List of Provenance records (append-only)
      - case_id: Optional FK to the investigation case
    """
    entity_type: str = ""
    uuid: str = ""
    created_at: str = ""
    updated_at: str = ""
    confidence: float = 0.5
    tags: list = field(default_factory=list)
    provenance: list = field(default_factory=list)
    case_id: Optional[str] = None
    is_pinned: bool = False
    is_lead: bool = False
    is_noise: bool = False

    def __post_init__(self):
        if not self.uuid:
            self.uuid = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()
        if not self.updated_at:
            self.updated_at = self.created_at

    def add_provenance(self, action: str, actor: str = "system",
                       source: str = "", target: str = "",
                       details: str = "", metadata: dict = None):
        """Append a provenance record. Never mutates existing records."""
        record = Provenance(
            action=action, actor=actor, source=source,
            target=target, details=details,
            metadata=metadata or {},
        )
        self.provenance.append(record)
        self.updated_at = datetime.now(timezone.utc).isoformat()

    def pin(self, actor: str = "investigator"):
        self.is_pinned = True
        self.add_provenance(ProvenanceAction.PINNED, actor=actor)

    def unpin(self):
        self.is_pinned = False

    def mark_as_lead(self, actor: str = "investigator"):
        self.is_lead = True
        self.is_noise = False
        self.add_provenance(ProvenanceAction.VERIFIED, actor=actor,
                           details="Marked as investigative lead")

    def mark_as_noise(self, actor: str = "investigator"):
        self.is_noise = True
        self.is_lead = False
        self.add_provenance(ProvenanceAction.REJECTED, actor=actor,
                           details="Marked as noise / irrelevant")

    def to_dict(self) -> dict:
        data = asdict(self)
        # Serialize provenance records
        data["provenance"] = [
            p.to_dict() if isinstance(p, Provenance) else p
            for p in self.provenance
        ]
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict):
        # Deserialize provenance
        provenance_data = data.pop("provenance", [])
        provenance = [
            Provenance.from_dict(p) if isinstance(p, dict) else p
            for p in provenance_data
        ]
        data["provenance"] = provenance
        # Filter only known fields
        known = cls.__dataclass_fields__
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)

    def compute_hash(self) -> str:
        """SHA-256 hash of the entity's core data for integrity verification."""
        core = json.dumps(self.to_dict(), sort_keys=True, default=str)
        return hashlib.sha256(core.encode("utf-8")).hexdigest()


# ═══════════════════════════════════════════════════════════════
# Concrete Entity Types
# ═══════════════════════════════════════════════════════════════

@dataclass
class EntityPerson(BaseEntity):
    """A person entity — the primary subject or target of investigation."""
    entity_type: str = EntityType.PERSON
    display_name: str = ""
    real_name: str = ""
    aliases: list = field(default_factory=list)
    bio: str = ""
    location: str = ""
    country: str = ""
    email: str = ""
    phone: str = ""
    website: str = ""
    estimated_age: Optional[int] = None
    languages: list = field(default_factory=list)
    interests: list = field(default_factory=list)
    skills: list = field(default_factory=list)
    avatar_url: str = ""
    risk_score: float = 0.0          # 0-100
    footprint_score: float = 0.0     # 0-100
    threat_level: str = "info"       # info/low/medium/high/critical
    total_accounts: int = 0
    total_followers: int = 0
    sentiment_score: Optional[float] = None   # -1.0 to 1.0
    summary: str = ""
    accounts: list = field(default_factory=list)  # List of EntityAccount UUIDs


@dataclass
class EntityAccount(BaseEntity):
    """A social media or web platform account."""
    entity_type: str = EntityType.ACCOUNT
    platform: str = ""
    username: str = ""
    url: str = ""
    display_name: str = ""
    bio: str = ""
    avatar_url: str = ""
    location: str = ""
    followers: Optional[int] = None
    following: Optional[int] = None
    posts_count: Optional[int] = None
    joined_date: str = ""
    is_verified: bool = False
    is_active: bool = True
    category: str = ""               # social, dev, gaming, etc.
    extra_data: dict = field(default_factory=dict)
    person_uuid: str = ""            # FK to EntityPerson


@dataclass
class EntityLocation(BaseEntity):
    """A geographic location associated with the investigation."""
    entity_type: str = EntityType.LOCATION
    name: str = ""
    address: str = ""
    city: str = ""
    country: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None
    source: str = ""                 # text_mention / exif / verified_visit
    location_type: str = ""          # residence, work, visit, mentioned
    layer: str = "text"              # text / exif / verified — for map layering
    first_seen: str = ""
    last_seen: str = ""
    visit_count: int = 1


@dataclass
class EntityMedia(BaseEntity):
    """An image, video, or audio file associated with evidence."""
    entity_type: str = EntityType.MEDIA
    filename: str = ""
    filepath: str = ""
    url: str = ""
    media_type: str = ""             # image, video, audio, document
    file_size: int = 0
    sha256: str = ""
    exif_data: dict = field(default_factory=dict)
    ocr_text: str = ""
    faces_detected: int = 0
    face_hashes: list = field(default_factory=list)
    ai_probability: float = 0.0      # 0-100
    trust_score: float = 50.0        # 0-100
    manipulation_score: float = 0.0  # 0-100


@dataclass
class EntityLead(BaseEntity):
    """An actionable investigative lead generated by agents or the investigator."""
    entity_type: str = EntityType.LEAD
    title: str = ""
    description: str = ""
    source_agent: str = ""           # Which agent generated this
    priority: str = "P3"             # P1 (critical) - P4 (low)
    status: str = "open"             # open, investigating, confirmed, dismissed
    related_entities: list = field(default_factory=list)  # List of entity UUIDs
    suggested_actions: list = field(default_factory=list)
    evidence_supporting: list = field(default_factory=list)  # Evidence UUIDs


@dataclass
class EntityNote(BaseEntity):
    """An investigator's note attached to the case."""
    entity_type: str = EntityType.NOTE
    title: str = ""
    content: str = ""
    note_type: str = "general"       # general, hypothesis, observation, warning
    related_entities: list = field(default_factory=list)  # Entity UUIDs
    author: str = "investigator"


@dataclass
class EntityReport(BaseEntity):
    """A generated investigation report."""
    entity_type: str = EntityType.REPORT
    title: str = ""
    format: str = "html"             # html, pdf, json
    filepath: str = ""
    file_size: int = 0
    template: str = "standard"
    sections: list = field(default_factory=list)  # Section names included
    entity_count: int = 0
    evidence_count: int = 0


@dataclass
class EntityOrganization(BaseEntity):
    entity_type: str = EntityType.ORGANIZATION
    name: str = ""
    legal_name: str = ""
    domain: str = ""
    country: str = ""
    identifiers: dict = field(default_factory=dict)
    related_people: list = field(default_factory=list)


@dataclass
class EntityPhone(BaseEntity):
    entity_type: str = EntityType.PHONE
    number: str = ""
    normalized: str = ""
    country_code: str = ""
    carrier: str = ""
    line_type: str = ""
    owner_hint: str = ""


@dataclass
class EntityEmail(BaseEntity):
    entity_type: str = EntityType.EMAIL
    address: str = ""
    local_part: str = ""
    domain: str = ""
    mx_records: list = field(default_factory=list)
    breach_refs: list = field(default_factory=list)


@dataclass
class EntityDomain(BaseEntity):
    entity_type: str = EntityType.DOMAIN
    domain: str = ""
    registrar: str = ""
    nameservers: list = field(default_factory=list)
    ips: list = field(default_factory=list)
    ssl_fingerprints: list = field(default_factory=list)


@dataclass
class EntityDevice(BaseEntity):
    entity_type: str = EntityType.DEVICE
    device_id: str = ""
    device_type: str = ""
    os: str = ""
    user_agent: str = ""
    ip_addresses: list = field(default_factory=list)
    fingerprints: dict = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════
# Evidence Card (Immutable)
# ═══════════════════════════════════════════════════════════════

@dataclass
class EvidenceCard(BaseEntity):
    """
    An immutable evidence record in the Investigation Evidence Workspace.
    
    Once created, EvidenceCards are cryptographically locked with SHA-256.
    Any modification creates a new EvidenceVersion, preserving the original.
    
    ISO 27037 Compliance:
      - SHA-256 hash computed at creation
      - NTP-synchronized timestamps (when available)
      - Immutable audit trail via provenance
      - Chain of custody via version history
    """
    entity_type: str = EntityType.EVIDENCE
    title: str = ""
    description: str = ""
    source_platform: str = ""        # Where was this collected from
    source_url: str = ""
    evidence_type: str = "generic"   # text, image, profile, breach, location, etc.
    raw_data: dict = field(default_factory=dict)
    sha256: str = ""                 # Cryptographic lock
    version: int = 1
    parent_version_uuid: str = ""    # UUID of previous version (if mutated)
    ntp_verified: bool = False
    ntp_offset: float = 0.0
    integrity_status: str = "pending"  # pending, verified, compromised

    def lock(self):
        """
        Cryptographically lock this evidence card.
        Must be called after creation, before any further use.
        """
        # Compute hash over the core evidence fields
        core_data = {
            "uuid": self.uuid,
            "title": self.title,
            "description": self.description,
            "source_platform": self.source_platform,
            "source_url": self.source_url,
            "evidence_type": self.evidence_type,
            "raw_data": self.raw_data,
            "version": self.version,
            "created_at": self.created_at,
        }
        payload = json.dumps(core_data, sort_keys=True, default=str)
        self.sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.integrity_status = "verified"
        self.add_provenance(
            ProvenanceAction.COLLECTED,
            source=self.source_platform,
            details=f"Evidence locked with SHA-256: {self.sha256[:16]}...",
        )

    def verify_integrity(self) -> bool:
        """Verify the evidence has not been tampered with."""
        core_data = {
            "uuid": self.uuid,
            "title": self.title,
            "description": self.description,
            "source_platform": self.source_platform,
            "source_url": self.source_url,
            "evidence_type": self.evidence_type,
            "raw_data": self.raw_data,
            "version": self.version,
            "created_at": self.created_at,
        }
        payload = json.dumps(core_data, sort_keys=True, default=str)
        computed = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        is_valid = computed == self.sha256
        self.integrity_status = "verified" if is_valid else "compromised"
        return is_valid


# ═══════════════════════════════════════════════════════════════
# Investigation Event (for Replay Engine)
# ═══════════════════════════════════════════════════════════════

@dataclass
class InvestigationEvent:
    """
    A semantic event in the investigation timeline.
    Used by the Replay Engine to reconstruct investigation history.
    
    Only meaningful actions are recorded — not mouse movements.
    """
    event_id: str = ""
    timestamp: str = ""
    case_id: str = ""
    actor: str = "investigator"
    action: str = ""                 # pin_evidence, connect_nodes, run_agent, etc.
    target_entity_uuid: str = ""
    target_entity_type: str = ""
    details: str = ""
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.event_id:
            self.event_id = str(uuid.uuid4())
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "InvestigationEvent":
        known = cls.__dataclass_fields__
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


# ═══════════════════════════════════════════════════════════════
# Entity Factory
# ═══════════════════════════════════════════════════════════════

ENTITY_TYPE_MAP = {
    EntityType.PERSON: EntityPerson,
    EntityType.ACCOUNT: EntityAccount,
    EntityType.LOCATION: EntityLocation,
    EntityType.MEDIA: EntityMedia,
    EntityType.LEAD: EntityLead,
    EntityType.NOTE: EntityNote,
    EntityType.REPORT: EntityReport,
    EntityType.EVIDENCE: EvidenceCard,
}


def create_entity(entity_type: str, **kwargs) -> BaseEntity:
    """Factory function to create an entity of the specified type."""
    cls = ENTITY_TYPE_MAP.get(entity_type)
    if cls is None:
        raise ValueError(f"Unknown entity type: {entity_type}")
    return cls(**kwargs)


def entity_from_dict(data: dict) -> BaseEntity:
    """Deserialize an entity from a dictionary."""
    entity_type = data.get("entity_type", "")
    cls = ENTITY_TYPE_MAP.get(entity_type, BaseEntity)
    return cls.from_dict(data)
