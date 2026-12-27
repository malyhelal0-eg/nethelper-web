#!/usr/bin/env python3
"""Build the NetHelper download page.

config.json is the only file to touch when a new exe is published. Everything
the page states about the build (version, file name, SHA-256, release date,
download URL) and everything it lists (facts, supported equipment, what it
does, what it deliberately leaves out, the site map) is read from there.

    python3 build.py            # writes dist/index.html and dist/changelog.html

Stdlib only, no dependencies.
"""

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"
SRC = ROOT / "src"
DIST = ROOT / "dist"

HEX64 = re.compile(r"^[0-9a-f]{64}$")
TOKEN = re.compile(r"\{\{[A-Z0-9_]+\}\}")
STATES = {"ok", "down", "idle"}
# nethelper.app came from the design mockup. It is a live site belonging to
# somebody else's product now, so a download button must never point at it.
PLACEHOLDER_HOSTS = {"nethelper.app", "www.nethelper.app"}


def fail(msg):
    print("build failed: " + msg, file=sys.stderr)
    sys.exit(1)


def esc(value, quote=True):
    return html.escape(str(value), quote=quote)


# --------------------------------------------------------------------------- config

def check_map(cfg):
    m = cfg.get("map")
    if not isinstance(m, dict):
        fail("config.json needs a 'map' object")
    for key in ("width", "height", "aria", "caption", "nodes", "edges", "stack"):
        if not m.get(key):
            fail("config.json map is missing '%s'" % key)

    nodes = {}
    for n in m["nodes"]:
        for key in ("id", "label", "sub", "state", "x", "y", "w", "h"):
            if key not in n:
                fail("map node %r is missing '%s'" % (n.get("id", "?"), key))
        if n["state"] not in STATES:
            fail("map node %s has state %r, expected one of %s"
                 % (n["id"], n["state"], ", ".join(sorted(STATES))))
        if n["id"] in nodes:
            fail("map node id %r is used twice" % n["id"])
        nodes[n["id"]] = n

    for edge in m["edges"]:
        if len(edge) != 2:
            fail("map edge %r must be a pair of node ids" % (edge,))
        for end in edge:
            if end not in nodes:
                fail("map edge %r points at unknown node %r" % (edge, end))

    if sorted(m["stack"]) != sorted(nodes):
        fail("map stack must list every node exactly once")

    # depth of every node, from the edges: root is the node nobody points at
    parent = {}
    for a, b in m["edges"]:
        if b in parent:
            fail("map node %s is reached from two parents" % b)
        parent[b] = a
    roots = [nid for nid in nodes if nid not in parent]
    if len(roots) != 1:
        fail("map needs exactly one root node, found %d" % len(roots))
    depth = {roots[0]: 0}
    for nid in m["stack"]:
        d = 0
        cur = nid
        seen = set()
        while cur in parent:
            if cur in seen:
                fail("map edges form a loop at %s" % cur)
            seen.add(cur)
            cur = parent[cur]
            d += 1
        depth[nid] = d
    return nodes, depth


def load_config():
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail("config.json is missing")
    except json.JSONDecodeError as e:
        fail("config.json is not valid JSON: %s" % e)

    for key in ("version", "released", "sha256", "download_url", "windows", "arch", "size"):
        if not str(cfg.get(key, "")).strip():
            fail("config.json is missing '%s'" % key)

    # The exe file name follows the version unless the config overrides it.
    cfg.setdefault("filename", "NetHelper-{}-win-x64.exe".format(cfg["version"]))
    cfg.setdefault("status", "")
    cfg.setdefault("signature", "unsigned build: Windows warns about an unknown publisher")
    cfg.setdefault("changelog_url", "changelog.html")
    cfg.setdefault("equipment_note", "")
    cfg.setdefault("changelog", [])

    if not HEX64.match(cfg["sha256"]):
        fail("sha256 must be 64 lowercase hex characters, got %r" % cfg["sha256"])
    if "/" in cfg["filename"]:
        fail("filename must be a bare file name, not a path: %r" % cfg["filename"])
    if cfg["version"] not in cfg["filename"]:
        print(
            "warning: the version (%s) does not appear in the file name (%s). "
            "Check that the two match." % (cfg["version"], cfg["filename"]),
            file=sys.stderr,
        )
    url = cfg["download_url"].strip()
    host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", url, flags=re.I)
    host = host.split("/")[0].split("?")[0].split("#")[0]
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    host = host.split(":")[0].lower()
    if host in PLACEHOLDER_HOSTS:
        fail("download_url still points at %s, the placeholder domain from the "
             "mockup: a different company's product is published there, so the "
             "button would send visitors to it. Set download_url to the real exe "
             "URL, or to a bare file name served next to index.html." % host)
    if url.lower().startswith("http://"):
        print("warning: download_url is plain http. Serve the exe over https.",
              file=sys.stderr)

    if cfg.get("sha256_is_placeholder"):
        print(
            "warning: sha256 in config.json is still the placeholder from the mockup. "
            "Replace it with the hash of the exe you are publishing "
            "(certutil -hashfile <file> SHA256, or sha256sum <file>).",
            file=sys.stderr,
        )

    for key in ("facts", "equipment", "does", "not_included"):
        if not cfg.get(key):
            fail("config.json needs a non-empty '%s' list" % key)

    check_map(cfg)
    return cfg


# --------------------------------------------------------------------------- blocks

def facts_html(cfg):
    out = []
    for f in cfg["facts"]:
        note = ' <em>%s</em>' % esc(f["note"]) if f.get("note") else ""
        out.append(
            '        <li><span>%s</span><div><b>%s</b>%s</div></li>\n'
            % (esc(f["label"]), esc(f["value"]), note)
        )
    return "".join(out)


def equipment_html(cfg):
    out = []
    for e in cfg["equipment"]:
        out.append(
            "        <tr>\n"
            '          <td class="gear">%s<small>%s</small></td>\n'
            '          <td class="access">%s</td>\n'
            '          <td class="why">%s</td>\n'
            "        </tr>\n"
            % (esc(e["name"]), esc(e["models"]), esc(e["access"]), esc(e["does"]))
        )
    return "".join(out)


def does_html(cfg):
    return "".join(
        '        <li><span>%s</span>%s</li>\n' % (esc(d["label"]), esc(d["text"]))
        for d in cfg["does"]
    )


def not_included_html(cfg):
    return "".join(
        '        <li><b>%s</b><em>%s</em></li>\n' % (esc(n["name"]), esc(n["text"]))
        for n in cfg["not_included"]
    )


def edge_path(pa, pb):
    """Route a link between two cards: straight down, one elbow, or sideways."""
    pcx = pa["x"] + pa["w"] / 2.0
    pcy = pa["y"] + pa["h"] / 2.0
    ccx = pb["x"] + pb["w"] / 2.0
    ccy = pb["y"] + pb["h"] / 2.0

    # same row: a straight horizontal run from one card's side to the other's
    if abs(pcy - ccy) < min(pa["h"], pb["h"]) / 2.0:
        if pcx > ccx:
            x1, x2 = pa["x"], pb["x"] + pb["w"]
        else:
            x1, x2 = pa["x"] + pa["w"], pb["x"]
        return "M%.1f %.1fH%.1f" % (x1, pcy, x2)

    y1 = pa["y"] + pa["h"]
    y2 = pb["y"]
    if abs(pcx - ccx) < 1:
        return "M%.1f %.1fV%.1f" % (pcx, y1, y2)
    mid = (y1 + y2) / 2.0
    return "M%.1f %.1fV%.1fH%.1fV%.1f" % (pcx, y1, mid, ccx, y2)


def map_svg(cfg):
    m = cfg["map"]
    nodes = {n["id"]: n for n in m["nodes"]}
    w, h = m["width"], m["height"]
    out = [
        '        <svg class="map-svg" viewBox="0 0 %d %d" role="img" aria-label="%s">'
        % (w, h, esc(m["aria"])),
        "          <defs>",
        '            <radialGradient id="glow" cx="50%" cy="50%" r="50%">',
        '              <stop offset="0%" stop-color="#4aa8d8" stop-opacity=".13"/>',
        '              <stop offset="100%" stop-color="#4aa8d8" stop-opacity="0"/>',
        "            </radialGradient>",
        '            <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">',
        '              <path d="M40 0H0V40" fill="none" stroke="#131c24" stroke-width="1"/>',
        "            </pattern>",
        "          </defs>",
        '          <rect width="%d" height="%d" fill="url(#grid)"/>' % (w, h),
    ]

    core = nodes[m["edges"][0][1]]
    out.append(
        '          <ellipse cx="%.0f" cy="%.0f" rx="215" ry="120" fill="url(#glow)"/>'
        % (core["x"] + core["w"] / 2.0, core["y"] + core["h"] / 2.0)
    )

    root = nodes[m["edges"][0][0]]
    if m.get("wan"):
        rcx = root["x"] + root["w"] / 2.0
        out.append(
            '          <path class="wan" d="M%.1f 0V%.1f"/>' % (rcx, root["y"])
        )
        out.append('          <text class="tag" x="%.1f" y="%.1f">WAN</text>'
                   % (rcx + 10, root["y"] - 10))

    out.append('          <g class="links">')
    for a, b in m["edges"]:
        pa, pb = nodes[a], nodes[b]
        dead = pa["state"] != "ok" or pb["state"] != "ok"
        cls = "link dead" if dead else "link flow"
        out.append('            <path class="%s" d="%s"/>' % (cls, edge_path(pa, pb)))
    out.append("          </g>")

    out.append('          <g class="nodes">')
    for n in m["nodes"]:
        state = n["state"]
        sub_cls = "sub down" if state == "down" else ("sub idle" if state == "idle" else "sub")
        out.append('            <g class="node %s">' % state)
        out.append(
            '              <rect class="card" x="%d" y="%d" width="%d" height="%d" rx="4"/>'
            % (n["x"], n["y"], n["w"], n["h"])
        )
        out.append('              <text class="nm" x="%d" y="%d">%s</text>'
                   % (n["x"] + 13, n["y"] + 23, esc(n["label"])))
        out.append('              <text class="%s" x="%d" y="%d">%s</text>'
                   % (sub_cls, n["x"] + 13, n["y"] + 40, esc(n["sub"])))
        dotx, doty = n["x"] + n["w"] - 15, n["y"] + 17
        if state == "down":
            out.append('              <circle class="pulse" cx="%d" cy="%d" r="3.4"/>'
                       % (dotx, doty))
        out.append('              <circle class="dot %s" cx="%d" cy="%d" r="3.4"/>'
                   % (state, dotx, doty))
        out.append("            </g>")
    out.append("          </g>")
    out.append("        </svg>")
    return "\n".join(out) + "\n"


def map_stack(cfg):
    """The phone version of the map: the same nodes, stacked as a tree."""
    m = cfg["map"]
    nodes = {n["id"]: n for n in m["nodes"]}
    check_map(cfg)
    children = {nid: [] for nid in nodes}
    parent = {}
    for a, b in m["edges"]:
        parent[b] = a
        children[a].append(b)
    root = [nid for nid in nodes if nid not in parent][0]

    def card(nid):
        n = nodes[nid]
        return (
            '<div class="snode %s"><span class="sname">%s</span>'
            '<span class="smeta">%s</span><span class="sdot %s"></span></div>'
            % (n["state"], esc(n["label"]), esc(n["sub"]), n["state"])
        )

    def branch(nid):
        out = card(nid)
        kids = children[nid]
        if kids:
            out += "<ul>" + "".join("<li>%s</li>" % branch(k) for k in kids) + "</ul>"
        return out

    return (
        '        <div class="stack" role="img" aria-label="%s">\n'
        '          <ul class="tree"><li>%s</li></ul>\n'
        "        </div>\n" % (esc(m["aria"]), branch(root))
    )


def changelog_entries(cfg):
    rows = []
    for rel in cfg.get("changelog", []):
        version = esc(rel.get("version", ""))
        date = esc(rel.get("date", ""))
        notes = [str(n).strip() for n in rel.get("notes", []) if str(n).strip()]
        summary = str(rel.get("summary", "")).strip()
        if summary:
            body = '        <p class="note">%s</p>\n' % esc(summary)
        elif notes:
            body = "        <ul>\n" + "".join(
                "          <li>%s</li>\n" % esc(n) for n in notes
            ) + "        </ul>\n"
        else:
            body = ('        <p class="empty">Release notes for this build are not '
                    "written yet.</p>\n")
        rows.append(
            '      <div class="rel">\n'
            '        <div class="relhead"><span class="v">v%s</span>'
            '<span class="d">%s</span></div>\n'
            "%s"
            "      </div>\n" % (version, date, body)
        )
    if not rows:
        return '      <p class="empty">No builds listed yet.</p>\n'
    return "".join(rows)


# --------------------------------------------------------------------------- build

def tokens(cfg):
    return {
        "VERSION": esc(cfg["version"]),
        "FILENAME": esc(cfg["filename"]),
        "SHA256": esc(cfg["sha256"]),
        "SIZE": esc(cfg["size"]),
        "DOWNLOAD_URL": esc(cfg["download_url"], quote=True),
        "PORTABLE_URL": esc(cfg["portable_url"], quote=True),
        "PORTABLE_NAME": esc(cfg["portable_name"]),
        "PORTABLE_SIZE": esc(cfg["portable_size"]),
        "MANUAL_URL": esc(cfg["manual_url"], quote=True),
        "MANUAL_SIZE": esc(cfg["manual_size"]),
        "CHANGELOG_URL": esc(cfg["changelog_url"], quote=True),
        "RELEASED": esc(cfg["released"]),
        "STATUS": esc(cfg["status"]),
        "WINDOWS": esc(cfg["windows"]),
        "ARCH": esc(cfg["arch"]),
        "SIGNATURE": esc(cfg["signature"]),
        "FACTS": facts_html(cfg),
        "EQUIPMENT": equipment_html(cfg),
        "EQUIPMENT_NOTE": esc(cfg["equipment_note"]),
        "DOES": does_html(cfg),
        "NOT_INCLUDED": not_included_html(cfg),
        "MAP_SVG": map_svg(cfg),
        "MAP_STACK": map_stack(cfg),
        "MAP_CAPTION": esc(cfg["map"]["caption"]),
        "ENTRIES": changelog_entries(cfg),
    }


def render(template_name, values, out_name):
    src = (SRC / template_name).read_text(encoding="utf-8")
    page = src
    for key, value in values.items():
        page = page.replace("{{%s}}" % key, value)
    leftover = sorted(set(TOKEN.findall(page)))
    if leftover:
        fail("%s still has unfilled placeholders: %s"
             % (template_name, ", ".join(leftover)))
    if "{{" in page:
        fail("%s has a malformed placeholder" % template_name)
    DIST.mkdir(parents=True, exist_ok=True)
    out = DIST / out_name
    out.write_text(page, encoding="utf-8")
    print("wrote %s (%d bytes)" % (out.relative_to(ROOT), len(page.encode("utf-8"))))


def main():
    cfg = load_config()
    values = tokens(cfg)
    render("index.template.html", values, "index.html")
    render("changelog.template.html", values, "changelog.html")
    print("version %s, %s, sha256 %s"
          % (cfg["version"], cfg["filename"], cfg["sha256"][:16] + "..."))


if __name__ == "__main__":
    main()

