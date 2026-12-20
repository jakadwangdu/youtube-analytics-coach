from statistics import median

METRICS = (
    "views",
    "estimatedMinutesWatched",
    "averageViewDuration",
    "averageViewPercentage",
    "likes",
    "comments",
    "shares",
    "subscribersGained",
    "subscribersLost",
)


def as_number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def row_to_metrics(headers, row):
    values = dict(zip(headers, row))
    return {metric: as_number(values.get(metric)) for metric in METRICS}


def channel_baseline(rows):
    if not rows:
        return {}
    return {
        metric: median(as_number(row.get(metric)) for row in rows)
        for metric in METRICS
    }


def _comparison(name, value, baseline, unit=""):
    if baseline <= 0:
        return f"{name}: {value:.1f}{unit}; no positive channel median is available for comparison."
    change = (value - baseline) / baseline * 100
    direction = "above" if change >= 0 else "below"
    return f"{name}: {abs(change):.0f}% {direction} the channel median ({value:.1f}{unit} vs {baseline:.1f}{unit})."


def build_analysis(video_id, title, target, peers, audience, topic, date_range, peers_truncated=False):
    baseline = channel_baseline(peers)
    views = target["views"]
    minutes = target["estimatedMinutesWatched"]
    avg_duration = target["averageViewDuration"]
    avg_percentage = target["averageViewPercentage"]
    engagement_rate = ((target["likes"] + target["comments"] + target["shares"]) / views * 100) if views else 0
    net_subscribers = target["subscribersGained"] - target["subscribersLost"]

    insights = [
        _comparison("Views", views, baseline.get("views", 0)),
        _comparison("Average view percentage", avg_percentage, baseline.get("averageViewPercentage", 0), "%"),
        _comparison("Average view duration", avg_duration, baseline.get("averageViewDuration", 0), " sec"),
        _comparison("Watch time", minutes, baseline.get("estimatedMinutesWatched", 0), " min"),
    ]
    peer_views = baseline.get("views", 0)
    if peer_views > 0 and views < peer_views:
        insights.append("Reach is below the channel median for this date window. Check topic demand, packaging, and distribution before concluding the content itself underperformed.")
    if baseline.get("averageViewPercentage", 0) > 0 and avg_percentage < baseline["averageViewPercentage"]:
        insights.append("Average viewed percentage is below the channel median. Test a faster opening and clearer early payoff; this aggregate does not reveal the exact retention drop-off point.")
    if views and engagement_rate < 1:
        insights.append("Likes, comments, and shares total less than 1% of views. Consider a specific, easy-to-answer student question, while treating this as a prompt for testing rather than a universal benchmark.")
    if not peers:
        insights.append("There are no other videos with reportable data in this date window, so channel-relative comparisons are unavailable.")
    if peers_truncated:
        insights.append("The channel comparison is limited to the 1,000 highest-view videos returned for this date window; other videos may be omitted.")

    prompt = f"""Act as a careful YouTube education-video strategist. Use the evidence below to propose experiments for a future video, not guarantees of virality. Distinguish observed metrics from hypotheses; do not invent audience research or causal explanations.

CHANNEL CONTEXT
- Intended student audience: {audience or 'Not specified; ask me before making assumptions'}
- Subject/topic: {topic or 'Not specified'}
- Video reviewed: {title} ({video_id})
- Analytics window: {date_range}

OBSERVED PERFORMANCE
- Views: {views:.0f}
- Estimated watch time: {minutes:.1f} minutes
- Average view duration: {avg_duration:.1f} seconds
- Average viewed: {avg_percentage:.1f}%
- Likes / comments / shares: {target['likes']:.0f} / {target['comments']:.0f} / {target['shares']:.0f}
- Subscribers gained / lost / net: {target['subscribersGained']:.0f} / {target['subscribersLost']:.0f} / {net_subscribers:.0f}
- Engagement actions per view: {engagement_rate:.2f}%
- Channel medians (same report window, per video): {', '.join(f'{key}={value:.1f}' for key, value in baseline.items()) or 'not available'}

ANALYSIS NOTES
{chr(10).join('- ' + item for item in insights)}

Create a practical plan for one next video:
1. State what the numbers support, what they do not prove, and the 2-3 highest-priority lessons.
2. Suggest three differentiated student-centered angles and recommend one with a rationale.
3. Draft 3 honest title options and a thumbnail concept that accurately represents the lesson (no clickbait).
4. Write a 20-second opening hook that establishes the student problem and payoff without exaggeration.
5. Outline a clear lesson structure with examples, checkpoints, and a concise recap.
6. Recommend one specific engagement question and one measurable A/B-style experiment for the next upload.
7. Include accessibility/discovery suggestions (captions, terminology, description) relevant to the stated audience.
8. List what additional data would improve the diagnosis. Do not claim to know CTR, traffic sources, or moment-by-moment retention from this report; those metrics were not retrieved.
"""

    return {
        "title": title,
        "video_id": video_id,
        "date_range": date_range,
        "metrics": target,
        "engagement_rate": engagement_rate,
        "net_subscribers": net_subscribers,
        "insights": insights,
        "baseline": baseline,
        "prompt": prompt,
    }
