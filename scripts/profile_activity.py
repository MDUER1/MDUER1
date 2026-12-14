"""Publish an explicitly supplied snapshot of GitHub's 90 daily totals."""
import base64
import datetime as dt
import html
import json
import os
import re
import urllib.request

API = "https://api.github.com"
PATH = "assets/activity-90d.svg"


def api(path, payload=None):
    request = urllib.request.Request(
        API + path, data=None if payload is None else json.dumps(payload).encode(),
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "User-Agent": "profile-activity-chart",
                 "Content-Type": "application/json"},
        method="PUT" if payload is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def render(days, counts):
    total = sum(counts.values())
    title = "GitHub contributions"
    detail = f"{days[0].isoformat()} to {days[-1].isoformat()} UTC · {total} contributions"
    color = ["#263449", "#105c42", "#16815b", "#22b77f", "#54e1a3"]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="424" height="174" viewBox="0 0 424 174" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title} · last 90 days</title>',
        f'<desc id="desc">{html.escape(detail)}. Daily totals from the GitHub contribution graph.</desc>',
        '<rect x="1" y="1" width="422" height="172" rx="14" fill="#101a2b" stroke="#304058"/>',
        f'<text x="20" y="31" fill="#f3f6fc" font-family="system-ui,sans-serif" font-size="17" font-weight="650">{title} · last 90 days</text>',
        f'<text x="20" y="53" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="11">{detail}</text>',
    ]
    for i, day in enumerate(days):
        n = counts[day]
        level = 0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4
        svg.append(f'<rect x="{20 + (i % 30) * 13}" y="{70 + (i // 30) * 14}" width="10" height="10" rx="2" fill="{color[level]}"><title>{day.isoformat()}: {n}</title></rect>')
    svg.append('<text x="20" y="139" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="11">Daily totals from the GitHub contribution graph</text>')
    svg.append('<text x="20" y="156" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="10">Oldest → newest, left to right</text>')
    return "\n".join(svg + ["</svg>", ""])


def main():
    end = dt.date.fromisoformat(os.environ["SNAPSHOT_END"])
    today = dt.datetime.now(dt.timezone.utc).date()
    if not 0 <= (today - end).days <= 2:
        raise ValueError("The snapshot must end within the last two UTC days.")
    pieces = os.environ["SNAPSHOT_COUNTS"].split(",")
    if len(pieces) != 90 or any(not re.fullmatch(r"[0-9]{1,6}", p.strip()) for p in pieces):
        raise ValueError("Expected exactly 90 comma-separated daily counts.")
    days = [end - dt.timedelta(days=i) for i in range(89, -1, -1)]
    counts = dict(zip(days, [int(p) for p in pieces], strict=True))
    dest = f"/repos/{os.environ['GITHUB_REPOSITORY']}/contents/{PATH}"
    previous = api(dest)
    svg = render(days, counts).encode("utf-8")
    if base64.b64decode(previous["content"]) == svg:
        print("The 90-day snapshot is unchanged.")
        return
    api(dest, payload={"message": "Publish the 90-day GitHub contribution snapshot",
                       "sha": previous["sha"],
                       "content": base64.b64encode(svg).decode("ascii")})
    print("Published 90 verified daily contributions counts.")


if __name__ == "__main__":
    main()
