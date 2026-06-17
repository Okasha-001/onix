"""
ONIX — Unified Entity Schema Package
Case-Centric Investigation Data Model
"""
from core.schema.base_entity import (
    EntityType, EntityPerson, EntityAccount, EntityLocation,
    EntityMedia, EntityLead, EntityNote, EntityReport,
    EntityOrganization, EntityPhone, EntityEmail, EntityDomain, EntityDevice,
    EvidenceCard, Provenance, InvestigationEvent,
)
from core.schema.confidence_matrix import ConfidenceMatrix
from core.schema.unified_result import (
    UnifiedResult,
    ConfidenceFactor,
    EvidenceRef,
    RelationshipRef,
    Provenance as ResultProvenance,
)

Location = EntityLocation

__all__ = [
    "EntityType", "EntityPerson", "EntityAccount", "EntityLocation",
    "EntityMedia", "EntityLead", "EntityNote", "EntityReport",
    "EntityOrganization", "EntityPhone", "EntityEmail", "EntityDomain", "EntityDevice",
    "EvidenceCard", "Provenance", "InvestigationEvent", "Location",
    "ConfidenceMatrix",
    "UnifiedResult", "ConfidenceFactor", "EvidenceRef", "RelationshipRef", "ResultProvenance",
]
