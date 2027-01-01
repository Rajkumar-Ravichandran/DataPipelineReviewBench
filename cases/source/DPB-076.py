from collections import defaultdict
from statistics import mean

as_of = 2
snapshots = [
    {"story_id": "story-a", "source_id": "rss", "observed_at": 1, "engagement": 10},
    {"story_id": "story-a", "source_id": "rss", "observed_at": 2, "engagement": 30},
    {"story_id": "story-a", "source_id": "forum", "observed_at": 1, "engagement": 15},
    {"story_id": "story-a", "source_id": "forum", "observed_at": 2, "engagement": 20},
    {"story_id": "story-b", "source_id": "rss", "observed_at": 1, "engagement": 23},
    {"story_id": "story-b", "source_id": "rss", "observed_at": 2, "engagement": 24},
    {"story_id": "story-b", "source_id": "forum", "observed_at": 1, "engagement": 23},
    {"story_id": "story-b", "source_id": "forum", "observed_at": 2, "engagement": 24},
    {"story_id": "story-a", "source_id": "rss", "observed_at": 3, "engagement": 1000},
]

latest_by_story_source = {}
for row in snapshots:
    if row["observed_at"] > as_of:
        continue
    key = (row["story_id"], row["source_id"])
    previous = latest_by_story_source.get(key)
    if previous is None or row["observed_at"] > previous["observed_at"]:
        latest_by_story_source[key] = row

engagement_by_story = defaultdict(list)
for (story_id, _source_id), row in latest_by_story_source.items():
    engagement_by_story[story_id].append(row["engagement"])
scores = {story_id: mean(values) for story_id, values in engagement_by_story.items()}
ranked = sorted(scores.items(), key=lambda row: (-row[1], row[0]))
assert ranked[0] == ("story-a", 25), f"expected story-a to rank first at 25, got {ranked}"
