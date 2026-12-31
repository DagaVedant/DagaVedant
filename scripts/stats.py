"""Writes stats.svg and the README contribution list. Needs GH_TOKEN."""

import json
import os
import urllib.request
from html import escape

USER = "DagaVedant"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": "bearer " + os.environ["GH_TOKEN"]},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]


def grade(commits, prs, issues, reviews, stars, followers):
    """Same formula and cut-offs as github-readme-stats."""
    exp = lambda x: 1 - 2**-x
    lognorm = lambda x: x / (1 + x)
    parts = [(2, exp(commits / 250)), (3, exp(prs / 50)), (1, exp(issues / 25)),
             (1, exp(reviews / 2)), (4, lognorm(stars / 50)), (1, lognorm(followers / 10))]
    top = (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)) * 100
    levels = zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100],
                 ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"])
    return next(name for limit, name in levels if top <= limit), top


def merged_elsewhere():
    """Public pull requests merged into other people's repositories."""
    query = """query($q: String!, $after: String) {
      search(type: ISSUE, query: $q, first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { ... on PullRequest { repository { nameWithOwner } } } } }"""
    repos, after = [], None
    while True:
        page = gql(query, q=f"author:{USER} is:pr is:merged is:public -user:{USER}", after=after)["search"]
        repos += [n["repository"]["nameWithOwner"] for n in page["nodes"]]
        if not page["pageInfo"]["hasNextPage"]:
            return len(repos), len(set(repos))
        after = page["pageInfo"]["endCursor"]


def contributions():
    """Markdown table of pull requests and issues in other people's public repos."""
    query = """query($q: String!, $after: String) {
      search(type: ISSUE, query: $q, first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { __typename
          ... on PullRequest { number url state repository { nameWithOwner } }
          ... on Issue { number url repository { nameWithOwner } } } } }"""
    repos, after = {}, None
    while True:
        page = gql(query, q=f"author:{USER} is:public -user:{USER} sort:created-asc", after=after)["search"]
        for n in page["nodes"]:
            if n["__typename"] == "Issue":
                col = 2
            elif n["state"] == "CLOSED":  # closed without merging
                continue
            else:
                col = 0 if n["state"] == "MERGED" else 1
            cols = repos.setdefault(n["repository"]["nameWithOwner"], ([], [], []))
            cols[col].append(f"[#{n['number']}]({n['url']})")
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    rows = sorted(repos.items(), key=lambda r: (-len(r[1][0]), -len(r[1][1]), r[0].lower()))
    return "\n".join(
        ["| Repository | Merged PRs | Open PRs | Issues |", "|---|---|---|---|"]
        + [f"| [{name}](https://github.com/{name}) | " + " | ".join(" ".join(c) or "-" for c in cols) + " |"
           for name, cols in rows])


def write_readme(table):
    start, end = "<!-- contributions:start -->", "<!-- contributions:end -->"
    with open("README.md", encoding="utf-8", newline="") as f:
        text = f.read()
    nl = "\r\n" if "\r\n" in text else "\n"
    head, rest = text.split(start)
    tail = rest.split(end)[1]
    with open("README.md", "w", encoding="utf-8", newline="") as f:
        f.write(head + start + nl + table.replace("\n", nl) + nl + end + tail)


def main():
    u = gql("""query($u: String!) { user(login: $u) {
      followers { totalCount }
      pullRequests { totalCount }
      issues { totalCount }
      contributionsCollection { totalCommitContributions totalPullRequestReviewContributions }
      repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
        totalCount
        nodes { stargazerCount languages(first: 10) { edges { size node { name color } } } } } } }""",
            u=USER)["user"]
    repos = u["repositories"]["nodes"]  # shortcut: first 100 repos, paginate past that
    stars = sum(r["stargazerCount"] for r in repos)
    commits = u["contributionsCollection"]["totalCommitContributions"]
    letter, top = grade(commits, u["pullRequests"]["totalCount"], u["issues"]["totalCount"],
                        u["contributionsCollection"]["totalPullRequestReviewContributions"],
                        stars, u["followers"]["totalCount"])
    merged, merged_repos = merged_elsewhere()

    rows = [("Open source projects with a merged PR", merged_repos),
            ("PRs merged into other projects", merged),
            ("Pull requests opened", u["pullRequests"]["totalCount"]),
            ("Issues opened", u["issues"]["totalCount"]),
            ("Commits in the last year", commits),
            ("Public repos (not forks)", u["repositories"]["totalCount"]),
            ("Stars earned", stars)]

    sizes, colors = {}, {}
    for r in repos:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            sizes[name] = sizes.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or "#8b949e"
    langs = sorted(sizes, key=sizes.get, reverse=True)[:6]
    total = sum(sizes[n] for n in langs) or 1

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="495" height="330" viewBox="0 0 495 330" '
           'font-family="Segoe UI, Ubuntu, Helvetica, Arial, sans-serif" role="img">',
           f"<title>GitHub stats: grade {letter}, "
           + ", ".join(f"{escape(k)} {v}" for k, v in rows) + "</title>",
           '<rect width="495" height="330" rx="6" fill="#1a1b27"/>',
           '<text x="25" y="36" font-size="18" font-weight="600" fill="#70a5fd">GitHub stats</text>']
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 25
        out.append(f'<text x="25" y="{y}" font-size="14" fill="#a9b1d6">{escape(label)}</text>'
                   f'<text x="340" y="{y}" font-size="14" font-weight="600" fill="#c0caf5" '
                   f'text-anchor="end">{value:,}</text>')
    out.append('<circle cx="420" cy="134" r="46" fill="none" stroke="#2f334d" stroke-width="6"/>'
               f'<circle cx="420" cy="134" r="46" fill="none" stroke="#70a5fd" stroke-width="6" '
               f'pathLength="100" stroke-dasharray="{100 - top:.1f} 100" transform="rotate(-90 420 134)"/>'
               f'<text x="420" y="145" font-size="30" font-weight="700" fill="#c0caf5" text-anchor="middle">{letter}</text>'
               '<text x="420" y="204" font-size="12" fill="#a9b1d6" text-anchor="middle">Overall grade</text>')
    x = 25.0
    for i, name in enumerate(langs):
        w = 445 * sizes[name] / total
        out.append(f'<rect x="{x:.1f}" y="255" width="{w:.1f}" height="8" fill="{colors[name]}"/>')
        x += w
        lx, ly = 25 + (i % 3) * 155, 288 + (i // 3) * 22
        out.append(f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{colors[name]}"/>'
                   f'<text x="{lx + 16}" y="{ly}" font-size="12" fill="#a9b1d6">'
                   f"{escape(name)} {100 * sizes[name] / total:.1f}%</text>")
    out.append("</svg>")
    with open("stats.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    write_readme(contributions())
    print(letter, round(top, 1), rows, langs)


if __name__ == "__main__":
    assert grade(0, 0, 0, 0, 0, 0)[0] == "C" and grade(10**6, 10**6, 10**6, 10**6, 10**6, 10**6)[0] == "S"
    main()
