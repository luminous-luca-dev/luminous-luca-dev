import html
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


API_ROOT = "https://api.github.com"
USERNAME = os.environ.get("GITHUB_USERNAME", "luminous-luca-dev")
LANGUAGE_COLORS = {
    "Arduino": "#00979D",
    "C": "#555555",
    "C++": "#00599C",
    "CSS": "#1572B6",
    "Go": "#00ADD8",
    "HTML": "#E34F26",
    "Java": "#ED8B00",
    "JavaScript": "#F1E05A",
    "Jupyter Notebook": "#DA5B0B",
    "Kotlin": "#A97BFF",
    "Markdown": "#083FA1",
    "PHP": "#777BB4",
    "Python": "#3776AB",
    "Ruby": "#701516",
    "Rust": "#DEA584",
    "Shell": "#89E051",
    "Swift": "#F05138",
    "TypeScript": "#3178C6",
}
FALLBACK_COLORS = [
    "#6F42C1",
    "#1F6FEB",
    "#2DA44E",
    "#BF3989",
    "#9A6700",
    "#0969DA",
]
CARD_WIDTH = 700


def api_get(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "language-stats-generator",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub API request failed ({error.code}) for {url}: {detail}"
        ) from error


def fetch_repositories(owner):
    repositories = []
    page = 1
    encoded_owner = quote(owner, safe="")

    while True:
        url = (
            f"{API_ROOT}/users/{encoded_owner}/repos"
            f"?type=owner&per_page=100&page={page}"
        )
        batch = api_get(url)
        if not isinstance(batch, list):
            raise RuntimeError(f"Unexpected repository response from GitHub: {url}")
        repositories.extend(batch)
        if len(batch) < 100:
            return repositories
        page += 1


def collect_language_bytes(owner):
    repositories = fetch_repositories(owner)
    totals = {}
    included_repositories = 0

    for repository in repositories:
        if repository.get("fork"):
            continue
        name = repository.get("name")
        if not isinstance(name, str):
            raise RuntimeError("GitHub returned a repository without a valid name")

        url = f"{API_ROOT}/repos/{quote(owner, safe='')}/{quote(name, safe='')}/languages"
        languages = api_get(url)
        if not isinstance(languages, dict):
            raise RuntimeError(f"Unexpected language response from GitHub: {url}")
        if languages:
            included_repositories += 1
        for language, byte_count in languages.items():
            if not isinstance(language, str) or not isinstance(byte_count, int):
                raise RuntimeError(f"Invalid language data returned by GitHub: {url}")
            totals[language] = totals.get(language, 0) + byte_count

    if not totals:
        raise RuntimeError(f"No language data found for public repositories owned by {owner}")
    return totals, included_repositories


def render_svg(totals, repository_count, theme):
    dark = theme == "dark"
    background = "#0D1117" if dark else "#FFFFFF"
    border = "#30363D" if dark else "#D0D7DE"
    foreground = "#E6EDF3" if dark else "#1F2328"
    muted = "#8B949E" if dark else "#59636E"

    sorted_languages = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    shown = sorted_languages[:6]
    remaining = sum(byte_count for _, byte_count in sorted_languages[6:])
    if remaining:
        shown.append(("Other", remaining))

    total_bytes = sum(totals.values())
    percentages = [round(byte_count / total_bytes * 100, 1) for _, byte_count in shown]
    percentages[-1] = round(100 - sum(percentages[:-1]), 1)
    bar_x = 20
    bar_width = CARD_WIDTH - 40
    bar_y = 63
    bar_height = 12
    legend_y = 91
    row_height = 20
    height = legend_y + (len(shown) - 1) * row_height + 18

    segments = []
    labels = []
    current_x = bar_x
    for index, (language, byte_count) in enumerate(shown):
        percentage = percentages[index]
        width = (
            bar_x + bar_width - current_x
            if index == len(shown) - 1
            else round(bar_width * byte_count / total_bytes)
        )
        color = (
            "#8B949E"
            if language == "Other"
            else LANGUAGE_COLORS.get(
                language, FALLBACK_COLORS[index % len(FALLBACK_COLORS)]
            )
        )
        segments.append(
            f'<rect x="{current_x}" y="{bar_y}" width="{width}" '
            f'height="{bar_height}" fill="{color}" />'
        )
        current_x += width

        row_y = legend_y + index * row_height
        safe_language = html.escape(language)
        labels.extend(
            [
                f'<rect x="20" y="{row_y - 10}" width="10" height="10" '
                f'rx="2" fill="{color}" />',
                f'<text x="38" y="{row_y}" fill="{foreground}" '
                f'font-size="13">{safe_language}</text>',
                f'<text x="{CARD_WIDTH - 20}" y="{row_y}" fill="{muted}" '
                f'font-size="13" text-anchor="end">{percentage:.1f}%</text>',
            ]
        )

    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}" height="{height}" '
            f'viewBox="0 0 {CARD_WIDTH} {height}" role="img">',
            f'<rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{height - 1}" '
            f'rx="6" fill="{background}" stroke="{border}" />',
            f'<text x="20" y="30" fill="{foreground}" font-size="16" '
            f'font-weight="600">Language breakdown</text>',
            f'<text x="20" y="49" fill="{muted}" font-size="12">'
            f'Code by language across {repository_count} public repositories</text>',
            *segments,
            *labels,
            "</svg>",
            "",
        ]
    )


def main():
    if not USERNAME.strip():
        raise RuntimeError("GITHUB_USERNAME must not be empty")

    totals, repository_count = collect_language_bytes(USERNAME)
    output_dir = Path(__file__).resolve().parents[1] / "assets"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "language-stats-light.svg").write_text(
        render_svg(totals, repository_count, "light"), encoding="utf-8"
    )
    (output_dir / "language-stats-dark.svg").write_text(
        render_svg(totals, repository_count, "dark"), encoding="utf-8"
    )
    print(
        f"Updated language stats for {repository_count} public repositories "
        f"owned by {USERNAME}."
    )


if __name__ == "__main__":
    main()
