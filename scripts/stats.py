"""Writes stats.svg and the README contribution list. Needs GH_TOKEN."""

import json
import os
import urllib.request
from collections import Counter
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
    """Merged public pull requests per repository owned by someone else."""
    query = """query($q: String!, $after: String) {
      search(type: ISSUE, query: $q, first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { ... on PullRequest { repository { nameWithOwner } } } } }"""
    repos, after = [], None
    while True:
        page = gql(query, q=f"author:{USER} is:pr is:merged is:public -user:{USER}", after=after)["search"]
        repos += [n["repository"]["nameWithOwner"] for n in page["nodes"]]
        if not page["pageInfo"]["hasNextPage"]:
            return Counter(repos).most_common()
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


MERGE_ICON = ("M5.45 5.154A4.25 4.25 0 0 0 9.25 7.5h1.378a2.251 2.251 0 1 1 0 1.5H9.25A5.734 5.734 0 0 1 5 "
              "7.123v3.505a2.25 2.25 0 1 1-1.5 0V5.372a2.25 2.25 0 1 1 1.95-.218ZM4.25 13.5a.75.75 0 1 0 0-1.5.75.75 "
              "0 0 0 0 1.5Zm8.5-4.5a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5ZM5 3.25a.75.75 0 1 0 0 .005V3.25Z")


def card(projects, merged, letter, footer, langs, rows=7):
    """SVG led by the projects with merged pull requests. 600 wide so text stays readable when scaled down."""
    ink, muted, line, purple = "#e6edf3", "#9198a1", "#30363d", "#a371f7"

    def text(x, y, size, fill, body, weight=400, anchor="start"):
        return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
                f'text-anchor="{anchor}">{body}</text>')

    shown, rest = projects[:rows], projects[rows:]
    out = [text(28, 48, 24, ink, f"Merged into {len(projects)} projects", 600),
           text(28, 76, 17, muted, f"{merged} pull requests merged"),
           text(572, 48, 17, muted, f'Grade <tspan fill="{ink}" font-weight="600">{letter}</tspan>', anchor="end"),
           f'<path d="M28 96H572" stroke="{line}"/>']
    y = 128
    for name, count in shown:
        out += [f'<path transform="translate(28 {y - 14})" fill="{purple}" d="{MERGE_ICON}"/>',
                text(56, y, 18, ink, escape(name)),
                text(572, y, 18, ink, count, 600, "end")]
        y += 32
    if rest:
        out.append(text(56, y, 17, muted, f"{len(rest)} more in the list below"))
        y += 32
    out.append(f'<path d="M28 {y - 8}H572" stroke="{line}"/>')
    y += 24
    out += [text(x, y, 17, muted, f'<tspan fill="{ink}" font-weight="600">{v:,}</tspan> {label}')
            for x, (v, label) in zip((28, 316), footer)]
    y += 22
    # languages stay grey so the projects lead
    x = 28.0
    for (_, share), grey in zip(langs, ["#8b949e", "#6e7681", "#545d68", "#3d444d"]):
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(544 * share - 2, 0):.1f}" height="6" fill="{grey}"/>')
        x += 544 * share
    out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(572 - x, 0):.1f}" height="6" fill="#262c36"/>')
    y += 32
    names = [f'{escape(n.replace("Jupyter Notebook", "Jupyter"))} {100 * share:.0f}%' for n, share in langs]
    out.append(text(28, y, 16, muted, "".join(f'<tspan dx="{18 if i else 0}">{n}</tspan>' for i, n in enumerate(names))))
    height = y + 24
    summary = ", ".join(f"{n} {c}" for n, c in shown)
    head = ('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="{h}" viewBox="0 0 600 {h}" '
            'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif" role="img">'
            ).format(h=height)
    frame = [head, f"<title>{merged} pull requests merged into {len(projects)} projects: {escape(summary)}</title>",
             f'<rect x="0.5" y="0.5" width="599" height="{height - 1}" rx="12" fill="#0d1117" stroke="{line}"/>']
    return "\n".join(frame + out + ["</svg>"]) + "\n"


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
    projects = merged_elsewhere()
    merged = sum(n for _, n in projects)

    sizes = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
    total = sum(sizes.values()) or 1
    langs = sorted(sizes, key=sizes.get, reverse=True)[:4]
    footer = [(commits, "commits this year"), (u["issues"]["totalCount"], "issues opened")]
    svg = card(projects, merged, letter, footer, [(n, sizes[n] / total) for n in langs])
    with open("stats.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    write_readme(contributions())
    print(letter, round(top, 1), projects, footer, langs)


if __name__ == "__main__":
    assert "1 more in the list below" in card([("a/b", 2), ("c/d", 1)], 3, "B", [], [], rows=1)
    assert grade(0, 0, 0, 0, 0, 0)[0] == "C" and grade(10**6, 10**6, 10**6, 10**6, 10**6, 10**6)[0] == "S"
    main()
