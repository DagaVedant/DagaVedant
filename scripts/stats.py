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
    order = sorted(repos.items(), key=lambda r: (-len(r[1][0]), -len(r[1][1]), r[0].lower()))
    out = ["| Project | Merged | Open | Issues |", "|:--|--:|--:|--:|"]
    out += [f"| [{name}](https://github.com/{name}) | " + " | ".join(str(len(c)) if c else "-" for c in cols) + " |"
            for name, cols in order]
    out += ["", "<details>", "<summary>Every PR and issue number</summary>", ""]
    for name, cols in order:
        out += [f"**{name}**", ""]
        out += [f"- {label}: " + ", ".join(c)
                for label, c in zip(["Merged PRs", "Open PRs", "Issues"], cols) if c]
        out.append("")
    return "\n".join(out + ["</details>"])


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

    big = [("projects merged into", merged_repos), ("PRs merged upstream", merged),
           ("pull requests opened", u["pullRequests"]["totalCount"])]
    small = [("commits this year", commits), ("issues opened", u["issues"]["totalCount"]),
             ("public repos", u["repositories"]["totalCount"]), ("stars", stars)]

    sizes, colors = {}, {}
    for r in repos:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            sizes[name] = sizes.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or "#8b949e"
    langs = sorted(sizes, key=sizes.get, reverse=True)[:6]
    total = sum(sizes[n] for n in langs) or 1

    def text(x, y, size, fill, body, weight=400, anchor="start", extra=""):
        return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
                f'text-anchor="{anchor}"{extra}>{body}</text>')

    ink, muted, line, accent = "#e6edf3", "#8b949e", "#30363d", "#58a6ff"
    summary = ", ".join(f"{v} {k}" for k, v in big + small)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="840" height="320" viewBox="0 0 840 320" '
           'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" role="img">',
           f"<title>GitHub stats: grade {letter}, {summary}</title>",
           f'<rect x="0.5" y="0.5" width="839" height="319" rx="12" fill="#0d1117" stroke="{line}"/>',
           f'<circle cx="104" cy="96" r="56" fill="none" stroke="#21262d" stroke-width="7"/>',
           f'<circle cx="104" cy="96" r="56" fill="none" stroke="{accent}" stroke-width="7" stroke-linecap="round" '
           f'pathLength="100" stroke-dasharray="{100 - top:.1f} 100" transform="rotate(-90 104 96)"/>',
           text(104, 109, 38, ink, letter, 700, "middle"),
           text(104, 176, 12, muted, "overall grade", anchor="middle")]
    for i, (label, value) in enumerate(big):
        x = 220 + i * 200
        out += [text(x, 96, 44, ink, f"{value:,}", 600), text(x, 122, 13, muted, label)]
    out.append(f'<path d="M220 142H808" stroke="{line}"/>')
    for i, (label, value) in enumerate(small):
        x = 220 + i * 150
        out += [text(x, 172, 20, ink, f"{value:,}", 600), text(x, 192, 12, muted, label)]

    out.append('<clipPath id="bar"><rect x="32" y="226" width="776" height="10" rx="5"/></clipPath>'
               '<g clip-path="url(#bar)">')
    x = 32.0
    for name in langs:
        w = 776 * sizes[name] / total
        out.append(f'<rect x="{x:.1f}" y="226" width="{w:.1f}" height="10" fill="{colors[name]}"/>')
        x += w
    out.append("</g>")
    for i, name in enumerate(langs):
        lx, ly = 32 + (i % 3) * 270, 266 + (i // 3) * 26
        share = f'<tspan dx="8" fill="{muted}">{100 * sizes[name] / total:.1f}%</tspan>'
        out += [f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{colors[name]}"/>',
                text(lx + 18, ly, 13, ink, escape(name) + share)]
    out.append("</svg>")
    with open("stats.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    write_readme(contributions())
    print(letter, round(top, 1), big, small, langs)


if __name__ == "__main__":
    assert grade(0, 0, 0, 0, 0, 0)[0] == "C" and grade(10**6, 10**6, 10**6, 10**6, 10**6, 10**6)[0] == "S"
    main()
