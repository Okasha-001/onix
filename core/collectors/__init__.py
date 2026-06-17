from core.collectors.tiktok_collector import TikTokCollector
from core.collectors.facebook_collector import FacebookCollector
from core.collectors.instagram_collector import InstagramCollector
from core.collectors.youtube_collector import YouTubeCollector
from core.collectors.github_collector import GitHubCollector

COLLECTOR_MAP = {
    "tiktok": TikTokCollector,
    "facebook": FacebookCollector,
    "instagram": InstagramCollector,
    "youtube": YouTubeCollector,
    "github": GitHubCollector,
}
