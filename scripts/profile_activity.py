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
    start, end = days[0], days[-1]
    first = start - dt.timedelta(days=(start.weekday() + 1) % 7)
    period = (f"{start:%b} {start.day} – {end:%b} {end.day}, {end:%Y}"
              if start.year == end.year else
              f"{start:%b} {start.day}, {start:%Y} – {end:%b} {end.day}, {end:%Y}")
    positive = sorted(n for n in counts.values() if n > 0)

    def level(n):
        if not n:
            return 0
        # Evenly divide nonzero days while keeping equal counts the same color.
        return 1 + sum(n > positive[(len(positive) - 1) * q // 4] for q in (1, 2, 3))

    def cell(x, y, color, label=""):
        hint = f"<title>{html.escape(label)}</title>" if label else ""
        return f'<rect class="cell l{color}" x="{x}" y="{y}" width="12" height="12" rx="2">{hint}</rect>'

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="310" height="206" viewBox="0 0 310 206" role="img" aria-labelledby="title description">',
        f'<title id="title">{total:,} GitHub contributions in 90 days</title>',
        f'<desc id="description">{html.escape(period)} (UTC). Each square shows one day; columns start on Sunday.</desc>',
        '<style>',
        'svg{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-size:10px;color-scheme:light dark}',
        '.panel{fill:#fff;stroke:#d0d7de}.primary{fill:#1f2328}.secondary{fill:#59636e}',
        '.cell{stroke:#1f2328;stroke-opacity:.08}.l0{fill:#ebedf0}.l1{fill:#9be9a8}.l2{fill:#40c463}.l3{fill:#30a14e}.l4{fill:#216e39}',
        '@media(prefers-color-scheme:dark){.panel{fill:#0d1117;stroke:#30363d}.primary{fill:#f0f6fc}.secondary{fill:#9198a1}.cell{stroke:#f0f6fc;stroke-opacity:.09}.l0{fill:#161b22}.l1{fill:#0e4429}.l2{fill:#006d32}.l3{fill:#26a641}.l4{fill:#39d353}}',
        '</style>',
        '<rect class="panel" x=".5" y=".5" width="309" height="205" rx="8"/>',
        f'<text class="primary" x="16" y="25" font-size="15" font-weight="600">{total:,} contributions</text>',
        f'<text class="secondary" x="16" y="44" font-size="11">{period} · 90 days</text>',
        '<path d="M16 53H294" stroke="currentColor" opacity=".14"/>',
    ]
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        svg.append(f'<text class="secondary" x="16" y="{83 + row * 15}">{name}</text>')

    last_column = None
    for date in days:
        column, row = divmod((date - first).days, 7)
        x, y = 44 + 17 * column, 74 + 15 * row
        if (date == start or date.day == 1) and (last_column is None or column - last_column >= 2):
            svg.append(f'<text class="secondary" x="{x}" y="66">{date:%b}</text>')
            last_column = column
        n = counts[date]
        svg.append(cell(x, y, level(n), f"{date.isoformat()}: {n}"))

    svg.append('<text class="secondary" x="177" y="188">Less</text>')
    svg.extend(cell(201 + 14 * i, 178, i) for i in range(5))
    svg.append('<text class="secondary" x="274" y="188">More</text>')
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
    result = api(dest, payload={"message": "Publish the 90-day GitHub contribution snapshot",
                                "sha": previous["sha"],
                                "content": base64.b64encode(svg).decode("ascii")})
    # Address each SVG by its commit so GitHub never reuses a cached older image.
    revision = result["commit"]["sha"]
    repo = os.environ["GITHUB_REPOSITORY"]
    readme_path = f"/repos/{repo}/contents/README.md"
    readme = api(readme_path)
    old = base64.b64decode(readme["content"]).decode("utf-8")
    prefix = f"https://raw.githubusercontent.com/{repo}/"
    pattern = re.escape(prefix) + r"[A-Za-z0-9._-]+/" + re.escape(PATH)
    new, replaced = re.subn(pattern, f"{prefix}{revision}/{PATH}", old)
    if replaced != 1:
        raise RuntimeError("Could not uniquely find the profile chart image in README.md.")
    api(readme_path, payload={"message": "Point the profile to the current contribution chart",
                              "sha": readme["sha"],
                              "content": base64.b64encode(new.encode("utf-8")).decode("ascii")})
    print("Published 90 verified daily contribution counts and refreshed the profile image link.")


if __name__ == "__main__":
    main()
