"""
ONIX — Database Models
SQLAlchemy ORM models for all data entities
Expanded: Profiles, Accounts, Breaches, Cases, Monitors, Alerts, and more
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Float, Boolean,
    ForeignKey, JSON, create_engine, Table
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


# ═══════════════════════════════════════════
# Core Search Models
# ═══════════════════════════════════════════

class Search(Base):
    __tablename__ = "searches"
    id = Column(Integer, primary_key=True, autoincrement=True)
    query = Column(String(500), nullable=False)
    search_type = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    status = Column(String(20), default="completed")
    result_count = Column(Integer, default=0)
    filters_json = Column(Text, default="{}")
    duration_seconds = Column(Float, default=0)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True)
    results = relationship("Result", back_populates="search", cascade="all,delete-orphan")


class Result(Base):
    __tablename__ = "results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    search_id = Column(Integer, ForeignKey("searches.id"), nullable=False)
    source = Column(String(100))
    url = Column(String(1000))
    title = Column(String(500))
    description = Column(Text)
    content = Column(Text)
    status = Column(String(20))
    response_time = Column(String(20))
    status_code = Column(Integer, nullable=True)
    category = Column(String(50), nullable=True)
    country = Column(String(50), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True)
    search = relationship("Search", back_populates="results")


class Entity(Base):
    __tablename__ = "entities"
    id = Column(Integer, primary_key=True, autoincrement=True)
    text = Column(String(200))
    label = Column(String(50))
    category = Column(String(50))
    confidence = Column(Float, default=1.0)
    source_search_id = Column(Integer, ForeignKey("searches.id"))
    profile_id = Column(Integer, ForeignKey("profiles.id"), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)


# ═══════════════════════════════════════════
# Profile & Account Models
# ═══════════════════════════════════════════

class Profile(Base):
    """Aggregated profile built from multiple data sources."""
    __tablename__ = "profiles"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    query = Column(String(500), nullable=False)
    display_name = Column(String(200), nullable=True)
    real_name = Column(String(200), nullable=True)
    avatar_url = Column(String(1000), nullable=True)
    bio = Column(Text, nullable=True)
    location = Column(String(200), nullable=True)
    country = Column(String(100), nullable=True)
    email = Column(String(200), nullable=True)
    phone = Column(String(50), nullable=True)
    website = Column(String(500), nullable=True)
    estimated_age = Column(Integer, nullable=True)
    languages = Column(Text, nullable=True)  # JSON list
    interests = Column(Text, nullable=True)  # JSON list
    skills = Column(Text, nullable=True)  # JSON list
    risk_score = Column(Float, default=0)  # 0-100
    footprint_score = Column(Float, default=0)  # 0-100
    threat_level = Column(String(20), default="info")  # info/low/medium/high/critical
    total_accounts = Column(Integer, default=0)
    total_followers = Column(Integer, default=0)
    sentiment_score = Column(Float, nullable=True)  # -1 to 1
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    accounts = relationship("AccountDetail", back_populates="profile", cascade="all,delete-orphan")
    breaches = relationship("Breach", back_populates="profile", cascade="all,delete-orphan")
    locations = relationship("Location", back_populates="profile", cascade="all,delete-orphan")
    correlations_a = relationship("Correlation", foreign_keys="Correlation.entity_a_id",
                                  back_populates="entity_a", cascade="all,delete-orphan")


class AccountDetail(Base):
    """Detailed account information scraped from a platform."""
    __tablename__ = "account_details"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    profile_id = Column(Integer, ForeignKey("profiles.id"), nullable=False)
    platform = Column(String(100), nullable=False)
    username = Column(String(200))
    url = Column(String(1000))
    display_name = Column(String(200), nullable=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(1000), nullable=True)
    location = Column(String(200), nullable=True)
    followers = Column(Integer, nullable=True)
    following = Column(Integer, nullable=True)
    posts_count = Column(Integer, nullable=True)
    joined_date = Column(String(100), nullable=True)
    verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    category = Column(String(50), nullable=True)  # social, dev, gaming, etc.
    extra_data = Column(Text, nullable=True)  # JSON for platform-specific data
    last_checked = Column(DateTime, default=datetime.utcnow)
    profile = relationship("Profile", back_populates="accounts")


# ═══════════════════════════════════════════
# Breach & Security Models
# ═══════════════════════════════════════════

class Breach(Base):
    """Data breach information associated with a profile."""
    __tablename__ = "breaches"
    id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.id"), nullable=True)
    search_id = Column(Integer, ForeignKey("searches.id"), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    breach_name = Column(String(200))
    breach_date = Column(String(50), nullable=True)
    breach_domain = Column(String(200), nullable=True)
    data_types = Column(Text, nullable=True)  # JSON list: ["email", "password", "username"]
    affected_count = Column(Integer, nullable=True)
    description = Column(Text, nullable=True)
    source = Column(String(100), nullable=True)
    severity = Column(String(20), default="medium")  # low/medium/high/critical
    discovered_at = Column(DateTime, default=datetime.utcnow)
    profile = relationship("Profile", back_populates="breaches")


# ═══════════════════════════════════════════
# Location & Geospatial Models
# ═══════════════════════════════════════════

class Location(Base):
    """Geographic location associated with a profile or result."""
    __tablename__ = "locations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.id"), nullable=True)
    search_id = Column(Integer, ForeignKey("searches.id"), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    name = Column(String(200))
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    source = Column(String(100), nullable=True)
    confidence = Column(Float, default=0.5)
    location_type = Column(String(50), nullable=True)  # residence, work, visit, etc.
    timestamp = Column(DateTime, default=datetime.utcnow)
    profile = relationship("Profile", back_populates="locations")


# ═══════════════════════════════════════════
# Correlation & Relationship Models
# ═══════════════════════════════════════════

class Correlation(Base):
    """Relationship between two entities discovered during analysis."""
    __tablename__ = "correlations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    entity_a_id = Column(Integer, ForeignKey("profiles.id"), nullable=True)
    entity_a_text = Column(String(200))
    entity_b_text = Column(String(200))
    relation_type = Column(String(50))  # same_person, associated, works_at, etc.
    confidence = Column(Float, default=0.5)
    evidence = Column(Text, nullable=True)  # JSON: what supports this correlation
    source = Column(String(100), nullable=True)
    discovered_at = Column(DateTime, default=datetime.utcnow)
    entity_a = relationship("Profile", back_populates="correlations_a",
                            foreign_keys=[entity_a_id])


# ═══════════════════════════════════════════
# Case Management Models
# ═══════════════════════════════════════════

# ═══════════════════════════════════════════
# Monitoring & Alert Models
# ═══════════════════════════════════════════

class Monitor(Base):
    """Scheduled monitoring task for a specific query."""
    __tablename__ = "monitors"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    query = Column(String(500), nullable=False)
    search_type = Column(String(50), nullable=False)
    schedule = Column(String(20), default="daily")  # hourly, daily, weekly
    is_active = Column(Boolean, default=True)
    last_run = Column(DateTime, nullable=True)
    next_run = Column(DateTime, nullable=True)
    last_result_count = Column(Integer, default=0)
    total_runs = Column(Integer, default=0)
    filters_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    alerts = relationship("Alert", back_populates="monitor", cascade="all,delete-orphan")


class Alert(Base):
    """Alert triggered by monitoring changes."""
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    monitor_id = Column(Integer, ForeignKey("monitors.id"), nullable=True)
    alert_type = Column(String(50))  # new_result, change_detected, breach_found, etc.
    title = Column(String(200))
    message = Column(Text, nullable=True)
    severity = Column(String(20), default="info")  # info, low, medium, high, critical
    is_read = Column(Boolean, default=False)
    data_json = Column(Text, nullable=True)  # JSON payload
    created_at = Column(DateTime, default=datetime.utcnow)
    monitor = relationship("Monitor", back_populates="alerts")


# ═══════════════════════════════════════════
# Configuration & Preset Models
# ═══════════════════════════════════════════

class APIKey(Base):
    """Encrypted API key for external services."""
    __tablename__ = "api_keys"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    service = Column(String(100), nullable=False, unique=True)
    key_encrypted = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    usage_count = Column(Integer, default=0)
    last_used = Column(DateTime, nullable=True)
    rate_limit = Column(Integer, nullable=True)  # requests per minute
    notes = Column(String(200), nullable=True)
    added_at = Column(DateTime, default=datetime.utcnow)


class SearchPreset(Base):
    """Saved search filter presets."""
    __tablename__ = "search_presets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    name = Column(String(100), nullable=False)
    search_type = Column(String(50), nullable=True)
    filters_json = Column(Text, nullable=False)  # JSON of all filter settings
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Tag(Base):
    """Reusable tags for organizing data."""
    __tablename__ = "tags"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    name = Column(String(50), nullable=False, unique=True)
    color = Column(String(7), default="#06b6d4")  # Hex color
    usage_count = Column(Integer, default=0)


# ═══════════════════════════════════════════
# Report & Audit Models
# ═══════════════════════════════════════════

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200))
    format = Column(String(10))
    filepath = Column(String(500))
    file_size = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    search_id = Column(Integer, ForeignKey("searches.id"), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    template = Column(String(50), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    action = Column(String(100))
    details = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    user = Column(String(50), default="default")
    ip_address = Column(String(45), nullable=True)
    severity = Column(String(20), default="info")


# ═══════════════════════════════════════════
# Forensic Evidence Models (ISO 27037)
# ═══════════════════════════════════════════

class ForensicEvidence(Base):
    __tablename__ = "forensic_evidence"
    id = Column(Integer, primary_key=True, autoincrement=True)
    evidence_id = Column(String(20), unique=True, nullable=False)
    sha256 = Column(String(64), nullable=False)
    sha512 = Column(String(128), nullable=True)
    md5 = Column(String(32), nullable=True)
    evidence_type = Column(String(50), default="generic")
    size_bytes = Column(Integer, nullable=True)
    filename = Column(String(500), nullable=True)
    filepath = Column(String(1000), nullable=True)
    ntp_verified = Column(Boolean, default=False)
    ntp_offset = Column(Float, nullable=True)
    collected_at = Column(DateTime, default=datetime.utcnow)
    search_id = Column(Integer, ForeignKey("searches.id"), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    custody_chain_id = Column(String(20), nullable=True)
    integrity_status = Column(String(30), default="verified")
    metadata_json = Column(Text, nullable=True)


class CustodyRecord(Base):
    __tablename__ = "custody_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    evidence_id = Column(String(20), ForeignKey("forensic_evidence.evidence_id"), nullable=False)
    action = Column(String(50), nullable=False)
    actor = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    previous_hash = Column(String(64), default="GENESIS")
    link_hash = Column(String(64), nullable=False)
    chain_id = Column(String(20), nullable=True)


# ═══════════════════════════════════════════
# Case-Centric Investigation Models (v2)
# ═══════════════════════════════════════════

class InvestigationCase(Base):
    """
    Enhanced Case model for the Case-Centric architecture.
    Every investigation starts by creating an InvestigationCase.
    All entities, evidence, and reports are owned by a case.
    """
    __tablename__ = "investigation_cases"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=False)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(30), default="open")  # open, active, paused, closed, archived
    priority = Column(String(10), default="P3")  # P1, P2, P3, P4
    tags_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    investigator = Column(String(100), default="default")
    entity_count = Column(Integer, default=0)
    evidence_count = Column(Integer, default=0)
    lead_count = Column(Integer, default=0)
    # Relationships
    evidence_cards = relationship("EvidenceCardDB", back_populates="case",
                                  cascade="all,delete-orphan")
    provenance_records = relationship("ProvenanceRecordDB", back_populates="case",
                                      cascade="all,delete-orphan")
    investigation_events = relationship("InvestigationEventDB", back_populates="case",
                                         cascade="all,delete-orphan")
    pipelines = relationship("PipelineDefinition", back_populates="case",
                             cascade="all,delete-orphan")


class EvidenceCardDB(Base):
    """
    Immutable evidence record in the database.
    Once created, evidence is cryptographically locked with SHA-256.
    Modifications create new EvidenceVersion rows, preserving originals.
    ISO 27037 compliant.
    """
    __tablename__ = "evidence_cards"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id"), nullable=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    entity_type = Column(String(50), default="evidence")
    evidence_type = Column(String(50), default="generic")  # text, image, profile, breach, location
    source_platform = Column(String(200), nullable=True)
    source_url = Column(String(1000), nullable=True)
    raw_data_json = Column(Text, nullable=True)
    sha256 = Column(String(64), nullable=True)
    confidence = Column(Float, default=0.5)
    tags_json = Column(Text, default="[]")
    provenance_json = Column(Text, default="[]")
    is_pinned = Column(Boolean, default=False)
    is_lead = Column(Boolean, default=False)
    is_noise = Column(Boolean, default=False)
    version = Column(Integer, default=1)
    parent_version_uuid = Column(String(36), nullable=True)
    ntp_verified = Column(Boolean, default=False)
    ntp_offset = Column(Float, nullable=True)
    integrity_status = Column(String(30), default="pending")  # pending, verified, compromised
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Relationships
    case = relationship("InvestigationCase", back_populates="evidence_cards")
    versions = relationship("EvidenceVersionDB", back_populates="evidence_card",
                            cascade="all,delete-orphan")


class EvidenceVersionDB(Base):
    """
    Version history for evidence mutations.
    Every time evidence is modified, a new version is created.
    The original is never altered.
    """
    __tablename__ = "evidence_versions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=False)
    evidence_card_id = Column(Integer, ForeignKey("evidence_cards.id", ondelete="CASCADE"), nullable=False)
    version_number = Column(Integer, nullable=False)
    change_description = Column(Text, nullable=True)
    previous_data_json = Column(Text, nullable=True)
    new_data_json = Column(Text, nullable=True)
    changed_by = Column(String(100), default="system")
    sha256_before = Column(String(64), nullable=True)
    sha256_after = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    # Relationships
    evidence_card = relationship("EvidenceCardDB", back_populates="versions")


class ProvenanceRecordDB(Base):
    """
    Tracks the full lifecycle of every entity/evidence in the investigation.
    Immutable and append-only.
    """
    __tablename__ = "provenance_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True)
    entity_uuid = Column(String(36), nullable=False)   # UUID of the entity this tracks
    entity_type = Column(String(50), nullable=True)
    action = Column(String(50), nullable=False)         # ProvenanceAction value
    actor = Column(String(100), default="system")
    source = Column(String(500), nullable=True)
    target = Column(String(500), nullable=True)
    details = Column(Text, nullable=True)
    metadata_json = Column(Text, default="{}")
    timestamp = Column(DateTime, default=datetime.utcnow)
    # Relationships
    case = relationship("InvestigationCase", back_populates="provenance_records")


class InvestigationEventDB(Base):
    """
    Semantic investigation event for the Replay Engine.
    Records only meaningful actions — not mouse movements.
    """
    __tablename__ = "investigation_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(36), unique=True, nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True)
    actor = Column(String(100), default="investigator")
    action = Column(String(100), nullable=False)
    target_entity_uuid = Column(String(36), nullable=True)
    target_entity_type = Column(String(50), nullable=True)
    details = Column(Text, nullable=True)
    metadata_json = Column(Text, default="{}")
    timestamp = Column(DateTime, default=datetime.utcnow)
    # Relationships
    case = relationship("InvestigationCase", back_populates="investigation_events")


class PipelineDefinition(Base):
    """
    Saved pipeline configuration for the Pipeline Composer.
    Stores the node graph as JSON.
    """
    __tablename__ = "pipeline_definitions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    nodes_json = Column(Text, nullable=False)     # JSON: list of node definitions
    edges_json = Column(Text, nullable=False)     # JSON: list of edge connections
    is_template = Column(Boolean, default=False)  # True = reusable template
    last_run = Column(DateTime, nullable=True)
    run_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Relationships
    case = relationship("InvestigationCase", back_populates="pipelines")

