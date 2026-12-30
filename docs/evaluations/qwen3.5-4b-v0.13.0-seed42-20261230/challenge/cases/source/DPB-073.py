from collections import defaultdict
from statistics import mean

snapshots = [
    {"story_id": "story-a", "source_id": "rss", "observed_at": 1, "engagement": 20},
    {"story_id": "story-a", "source_id": "rss", "observed_at": 2, "engagement": 20},
    {"story_id": "story-a", "source_id": "rss", "observed_at": 3, "engagement": 20},
    {"story_id": "story-a", "source_id": "forum", "observed_at": 2, "engagement": 50},
    {"story_id": "story-b", "source_id": "rss", "observed_at": 3, "engagement": 32},
    {"story_id": "story-b", "source_id": "forum", "observed_at": 3, "engagement": 32},
]

engagement_by_story = defaultdict(list)
for row in snapshots:
    engagement_by_story[row["story_id"]].append(row["engagement"])
scores = {story_id: mean(values) for story_id, values in engagement_by_story.items()}
ranked = sorted(scores.items(), key=lambda row: (-row[1], row[0]))
assert ranked[0] == ("story-a", 35), f"expected story-a to rank first at 35, got {ranked}"
