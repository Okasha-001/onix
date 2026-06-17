"""
Central registry of all investigation agents.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Type

from core.agents.agent_base import BaseAgent, ExecutionMode


@dataclass(frozen=True)
class AgentRegistration:
    name: str
    factory: Callable[[ExecutionMode], BaseAgent]
    layer: str
    description: str


def _all_registrations() -> list[AgentRegistration]:
    from core.agents.cybint_agent import CybintAgent
    from core.agents.social_media_agent import SocialMediaAgent
    from core.agents.username_correlation_agent import UsernameCorrelationAgent
    from core.agents.contradiction_agent import ContradictionAgent
    from core.agents.lead_generation_agent import LeadGenerationAgent
    from core.agents.media.ocr_agent import OCRAgent
    from core.agents.media.face_match_agent import FaceMatchAgent
    from core.agents.intelligence.cross_platform_correlator import CrossPlatformCorrelator
    from core.agents.collectors.tiktok_collector_agent import TikTokCollectorAgent
    from core.agents.collectors.facebook_collector_agent import FacebookCollectorAgent
    from core.agents.collectors.instagram_collector_agent import InstagramCollectorAgent
    from core.agents.collectors.youtube_collector_agent import YouTubeCollectorAgent
    from core.agents.collectors.github_collector_agent import GitHubCollectorAgent
    from core.agents.intelligence.platform_discovery_agent import PlatformDiscoveryAgent
    from core.agents.intelligence.dataset_search_agent import DatasetSearchAgent
    from core.agents.intelligence.egypt_intel_agent import EgyptIntelAgent
    from core.agents.intelligence.cross_case_agent import CrossCaseAgent
    from core.agents.intelligence.post_nlp_agent import PostNlpAgent
    from core.agents.intelligence.place_vision_agent import PlaceVisionAgent
    from core.agents.intelligence.geo_extract_agent import GeoExtractAgent
    from core.agents.media.video_segment_agent import VideoSegmentAgent
    from core.agents.media.image_psych_agent import ImagePsychAgent
    from core.agents.media.voice_local_agent import VoiceLocalAgent
    from core.agents.fusion.dossier_agent import DossierAgent

    reg = [
        AgentRegistration("PlatformDiscoveryAgent", PlatformDiscoveryAgent, "collector", "Multi-platform search discovery"),
        AgentRegistration("TikTokCollectorAgent", TikTokCollectorAgent, "collector", "TikTok profile collector"),
        AgentRegistration("FacebookCollectorAgent", FacebookCollectorAgent, "collector", "Facebook collector"),
        AgentRegistration("InstagramCollectorAgent", InstagramCollectorAgent, "collector", "Instagram collector"),
        AgentRegistration("YouTubeCollectorAgent", YouTubeCollectorAgent, "collector", "YouTube collector"),
        AgentRegistration("GitHubCollectorAgent", GitHubCollectorAgent, "collector", "GitHub API collector"),
        AgentRegistration("DatasetSearchAgent", DatasetSearchAgent, "collector", "Local + indexed dataset search"),
        AgentRegistration("CybintAgent", CybintAgent, "collector", "DNS/WHOIS/SSL"),
        AgentRegistration("UsernameCorrelationAgent", UsernameCorrelationAgent, "collector", "Username variants"),
        AgentRegistration("OCRAgent", OCRAgent, "media", "Local OCR"),
        AgentRegistration("FaceMatchAgent", FaceMatchAgent, "media", "Face/hash matching"),
        AgentRegistration("ImagePsychAgent", ImagePsychAgent, "media", "Image behavioral cues"),
        AgentRegistration("VideoSegmentAgent", VideoSegmentAgent, "media", "Video segment analysis"),
        AgentRegistration("VoiceLocalAgent", VoiceLocalAgent, "media", "Local transcription"),
        AgentRegistration("SocialMediaAgent", SocialMediaAgent, "intel", "Social correlation"),
        AgentRegistration("CrossPlatformCorrelator", CrossPlatformCorrelator, "intel", "Cross-platform correlator"),
        AgentRegistration("ContradictionAgent", ContradictionAgent, "intel", "Contradiction detection"),
        AgentRegistration("PostNlpAgent", PostNlpAgent, "intel", "Post NLP"),
        AgentRegistration("EgyptIntelAgent", EgyptIntelAgent, "intel", "Egypt phone/ISP"),
        AgentRegistration("CrossCaseAgent", CrossCaseAgent, "intel", "Cross-case memory"),
        AgentRegistration("PlaceVisionAgent", PlaceVisionAgent, "intel", "Landmark matching"),
        AgentRegistration("GeoExtractAgent", GeoExtractAgent, "intel", "Place extraction"),
        AgentRegistration("LeadGenerationAgent", LeadGenerationAgent, "fusion", "Lead generation"),
        AgentRegistration("DossierAgent", DossierAgent, "fusion", "Full dossier composer"),
    ]
    return reg


class AgentRegistry:
    @staticmethod
    def list_agents() -> list[AgentRegistration]:
        return _all_registrations()

    @staticmethod
    def create_all(mode: ExecutionMode = ExecutionMode.LOW_NOISE) -> list[BaseAgent]:
        return [r.factory(mode) for r in _all_registrations()]

    @staticmethod
    def create_by_layer(layer: str, mode: ExecutionMode = ExecutionMode.LOW_NOISE) -> list[BaseAgent]:
        return [r.factory(mode) for r in _all_registrations() if r.layer == layer]
