"""Render the last 90 UTC days of public GitHub account activity."""
import base64
import collections
import datetime as dt
import html
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
PATH = "assets/activity-90d.svg"


def api(path, args=None, payload=None):
    url = API + path
    if args:
        url += "?" + urllib.parse.urlencode(args)
    request = urllib.request.Request(
        url, data=None if payload is None else json.dumps(payload).encode(),
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "User-Agent": "profile-activity-chart",
                 "Content-Type": "application/json"},
        method="PUT" if payload is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def search(path, query):
    for page in range(1, 11):
        result = api(path, {"q": query, "per_page": 100, "page": page})
        if result.get("incomplete_results") or result["total_count"] > 1000:
            raise RuntimeError("GitHub search results were incomplete; leaving chart unchanged.")
        yield from result["items"]
        if len(result["items"]) < 100:
            return


def paged(path, params):
    for page in range(1, 21):
        data = api(path, {**params, "per_page": 100, "page": page})
        yield from data
        if len(data) < 100:
            return
    raise RuntimeError("Too many results; leaving chart unchanged.")


def render(days, counts):
    total = sum(counts.values())
    title = "Public GitHub activity"
    detail = f"{days[0].isoformat()} to {days[-1].isoformat()} UTC · {total} activities"
    color = ["#263449", "#105c42", "#16815b", "#22b77f", "#54e1a3"]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="424" height="174" viewBox="0 0 424 174" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title} · last 90 days</title>',
        f'<desc id="desc">{html.escape(detail)}. Public commits, opened pull requests and issues.</desc>',
        '<rect x="1" y="1" width="422" height="172" rx="14" fill="#101a2b" stroke="#304058"/>',
        f'<text x="20" y="31" fill="#f3f6fc" font-family="system-ui,sans-serif" font-size="17" font-weight="650">{title} · last 90 days</text>',
        f'<text x="20" y="53" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="11">{detail}</text>',
    ]
    for i, day in enumerate(days):
        n = counts[day]
        level = 0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4
        svg.append(f'<rect x="{20 + (i % 30) * 13}" y="{70 + (i // 30) * 14}" width="10" height="10" rx="2" fill="{color[level]}"><title>{day.isoformat()}: {n}</title></rect>')
    svg.append('<text x="20" y="139" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="11">Public commits, opened pull requests and issues</text>')
    svg.append('<text x="20" y="156" fill="#b9c9de" font-family="system-ui,sans-serif" font-size="10">Oldest → newest, left to right</text>')
    return "\n".join(svg + ["</svg>", ""])


def main():
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    end = dt.datetime.now(dt.timezone.utc).date()
    days = [end - dt.timedelta(days=i) for i in range(89, -1, -1)]
    counts = collections.Counter(dict.fromkeys(days, 0))

    def add(stamp):
        day = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(dt.timezone.utc).date()
        if day in counts:
            counts[day] += 1

    seen = set()
    # Use UTC-padded search bounds, then filter exact UTC days locally.
    since = (days[0] - dt.timedelta(days=1)).isoformat()
    repos = paged(f"/users/{owner}/repos", {"type": "owner"})
    for repo in repos:
        if repo.get("private") is not False or repo.get("fork") or repo["size"] == 0:
            continue
        try:
            for item in paged(f"/repos/{repo['full_name']}/commits",
                              {"author": owner, "since": since + "T00:00:00Z"}):
                if item["sha"] not in seen:
                    seen.add(item["sha"])
                    add(item["commit"]["author"]["date"])
        except urllib.error.HTTPError as error:
            if error.code != 409:  # GitHub represents an empty repository as 409.
                raise

    for kind in ("issue", "pr"):
        for item in search("/search/issues", f"author:{owner} is:public is:{kind} created:>={since}"):
            add(item["created_at"])

    repo = os.environ["GITHUB_REPOSITORY"]
    dest = f"/repos/{repo}/contents/{PATH}"
    try:
        previous = api(dest)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        previous = None
    svg = render(days, counts).encode("utf-8")
    if previous and base64.b64decode(previous["content"]) == svg:
        print("Chart is current.")
        return
    payload = {"message": "Refresh the 90-day public activity chart",
               "content": base64.b64encode(svg).decode("ascii")}
    if previous:
        payload["sha"] = previous["sha"]
    api(dest, payload=payload)
    print(f"Published {len(days)} UTC days of public activity.")


if __name__ == "__main__":
    main()
