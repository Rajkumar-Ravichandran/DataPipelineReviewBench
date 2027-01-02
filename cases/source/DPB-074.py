from collections import defaultdict
from statistics import mean

snapshots = [
    {"story_id": "story-a", "source_id": "rss", "observed_at": 1, "engagement": 20},
    {"story_id": "story-a", "source_id": "rss", "observed_at": 2, "engagement": 40},
    {"story_id": "story-a", "source_id": "forum", "observed_at": 1, "engagement": 30},
    {"story_id": "story-a", "source_id": "forum", "observed_at": 2, "engagement": 50},
    {"story_id": "story-b", "source_id": "rss", "observed_at": 1, "engagement": 25},
    {"story_id": "story-b", "source_id": "rss", "observed_at": 2, "engagement": 35},
    {"story_id": "story-b", "source_id": "forum", "observed_at": 1, "engagement": 25},
    {"story_id": "story-b", "source_id": "forum", "observed_at": 2, "engagement": 35},
]

engagement_by_story_source = defaultdict(list)
for row in snapshots:
    engagement_by_story_source[(row["story_id"], row["source_id"])].append(row["engagement"])

source_means_by_story = defaultdict(list)
for (story_id, _source_id), values in engagement_by_story_source.items():
    source_means_by_story[story_id].append(mean(values))
scores = {
    story_id: mean(source_means)
    for story_id, source_means in source_means_by_story.items()
}
ranked = sorted(scores.items(), key=lambda row: (-row[1], row[0]))
assert ranked[0] == ("story-a", 35), f"expected story-a to rank first at 35, got {ranked}"
