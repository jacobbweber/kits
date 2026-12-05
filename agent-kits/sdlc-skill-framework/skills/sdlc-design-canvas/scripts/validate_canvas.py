#!/usr/bin/env python3
"""
Deterministic validator for sdlc-design-canvas outputs (.canvas and .html).

Checks Obsidian JSON Canvas 1.0 (.canvas):
  1. Strict JSON Canvas 1.0 schema, integer coordinates, positive dimensions, valid colors
  2. Global ID uniqueness across nodes and edges
  3. Z-index ordering (groups must appear before child cards they enclose)
  4. Zero group-group overlap, zero card-card overlap, strict group containment & padding
  5. Edge referential integrity (valid fromNode/toNode, no self-loops, valid sides/ends)

Checks Interactive HTML Canvas (.html):
  1. Zero external CDNs (<script src>, <link href>, CSS @import, proprietary host URLs)
  2. Embedded <script id="canvas-data" type="application/json"> JSON integrity
  3. Valid rows/layers, unique node IDs, valid kind/status, folderGroup 1-to-1 sync
  4. Zero dangling IDs in plugsFrom, plugsTo, seams, flows, and defaultSelectedId
  5. Bidirectional plugsFrom/plugsTo symmetry, flow narrative alignment, safe HTML escaping

Usage:
    python scripts/validate_canvas.py <file> [<file2> ...] [--format auto|canvas|html] [--strict] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

VALID_NODE_TYPES = {"text", "file", "link", "group"}
VALID_SIDES = {"top", "right", "bottom", "left"}
VALID_ENDS = {"none", "arrow"}
VALID_BG_STYLES = {"cover", "ratio", "repeat"}
VALID_HTML_KINDS = {"design", "engineering"}
VALID_HTML_STATUSES = {"projected", "added", "modified", "existing"}
VALID_HTML_SCOPES = {"spec", "diff", "code"}
SCOPE_ALLOWED_STATUSES = {
    "spec": {"projected"},
    "diff": {"added", "modified", "existing"},
    "code": {"existing"},
}
VALID_ROW_LAYOUTS = {"full", "split"}

PRESET_COLOR_RE = re.compile(r"^[1-6]$")
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
EXTERNAL_URL_RE = re.compile(r"^\s*(https?:|//)", re.IGNORECASE)
CSS_EXTERNAL_IMPORT_RE = re.compile(r"@import\s+(?:url\(\s*)?['\"]?(https?:|//)", re.IGNORECASE)
CSS_EXTERNAL_URL_RE = re.compile(r"url\(\s*['\"]?(https?:|//)", re.IGNORECASE)
FORBIDDEN_HTML_TOKENS = [
    ("gstatic.com/antigravity", "External host CDN URL found"),
    ("tailwindcss.min.js", "External Tailwind script reference found"),
    ("cdn.tailwindcss.com", "External Tailwind CDN URL found"),
    ("cdn.jsdelivr.net", "External jsDelivr CDN URL found"),
    ("unpkg.com", "External unpkg CDN URL found"),
    ("cdnjs.cloudflare.com", "External cdnjs CDN URL found"),
]
VAGUE_BREAKS_RE = re.compile(
    r"\b(harder to maintain|tighter coupling|bad practice|violates clean architecture|less maintainable|code smell|messy code)\b",
    re.IGNORECASE,
)
INLINE_JS_ONCLICK_RE = re.compile(r"""\bonclick\s*=\s*['"]""", re.IGNORECASE)
UNESCAPED_FIELD_INTERP_RE = re.compile(
    r"\$\{\s*[A-Za-z_$][\w$]*\.(?:code|breaks|why|summary|title|file|shortFile|layerLabel|kindLabel)\s*\}"
)
CANVAS_DATA_SCRIPT_RE = re.compile(
    r"""<script\b[^>]*\bid\s*=\s*['"]canvas-data['"][^>]*>.*?</script>""",
    re.IGNORECASE | re.DOTALL,
)
GRID_SVG_TRAP_RE = re.compile(
    r"\.connector-overlay[^{]*\{[^}]*grid-area\s*:",
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class ValidationResult:
    path: Path
    fmt: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)

    def ok(self, strict: bool = False) -> bool:
        if self.errors:
            return False
        if strict and self.warnings:
            return False
        return True


def is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def is_valid_canvas_color(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    return bool(PRESET_COLOR_RE.match(val) or HEX_COLOR_RE.match(val))


def boxes_overlap(a: dict[str, int], b: dict[str, int]) -> bool:
    return (
        a["x"] < b["x"] + b["width"]
        and a["x"] + a["width"] > b["x"]
        and a["y"] < b["y"] + b["height"]
        and a["y"] + a["height"] > b["y"]
    )


def box_inside(child: dict[str, int], parent: dict[str, int]) -> bool:
    return (
        child["x"] >= parent["x"]
        and child["y"] >= parent["y"]
        and child["x"] + child["width"] <= parent["x"] + parent["width"]
        and child["y"] + child["height"] <= parent["y"] + parent["height"]
    )


def estimate_obsidian_text_height(text: str, width: int) -> int:
    """Conservative wrapped-line height estimate (px) for Obsidian default theme (16px font)."""
    inner_w = max(120, width - 48)
    cpl_body = max(18, int(inner_w / 8.3))
    cpl_h3 = max(14, int(inner_w / 10.5))
    total_px = 40
    for raw_line in text.splitlines():
        s = raw_line.strip()
        if not s:
            total_px += 12
            continue
        if s == "---":
            total_px += 20
            continue
        if s.startswith("### "):
            wlines = max(1, math.ceil(len(s[4:]) / cpl_h3))
            total_px += wlines * 28 + 8
        elif s.startswith("## "):
            wlines = max(1, math.ceil(len(s[3:]) / max(12, int(cpl_h3 * 0.9))))
            total_px += wlines * 32 + 10
        elif s.startswith("# "):
            wlines = max(1, math.ceil(len(s[2:]) / max(10, int(cpl_h3 * 0.8))))
            total_px += wlines * 36 + 12
        else:
            plain = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
            plain = re.sub(r"\*(.*?)\*", r"\1", plain)
            code_chars = sum(len(m.group(1)) for m in re.finditer(r"`([^`]+)`", plain))
            eff_len = len(plain) + int(code_chars * 0.15)
            eff_cpl = max(14, cpl_body - 3) if (s.startswith(("- ", "* ")) or re.match(r"^\d+\.\s", s)) else cpl_body
            wlines = max(1, math.ceil(eff_len / eff_cpl))
            total_px += wlines * 24 + 4
    return total_px


SIDE_NORMALS: dict[str, tuple[float, float]] = {
    "top": (0.0, -1.0),
    "bottom": (0.0, 1.0),
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
}


def side_anchor_point(rect: dict[str, int], side: str) -> tuple[float, float]:
    cx = rect["x"] + rect["width"] / 2.0
    cy = rect["y"] + rect["height"] / 2.0
    if side == "top":
        return (cx, float(rect["y"]))
    if side == "bottom":
        return (cx, float(rect["y"] + rect["height"]))
    if side == "left":
        return (float(rect["x"]), cy)
    if side == "right":
        return (float(rect["x"] + rect["width"]), cy)
    return (cx, cy)


def sample_obsidian_bezier(
    p0: tuple[float, float],
    fs: str,
    p3: tuple[float, float],
    ts: str,
    handle: float,
    steps: int = 64,
) -> list[tuple[float, float]]:
    d0 = SIDE_NORMALS[fs]
    d3 = SIDE_NORMALS[ts]
    p1 = (p0[0] + d0[0] * handle, p0[1] + d0[1] * handle)
    p2 = (p3[0] + d3[0] * handle, p3[1] + d3[1] * handle)
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (
            mt * mt * mt * p0[0]
            + 3.0 * mt * mt * t * p1[0]
            + 3.0 * mt * t * t * p2[0]
            + t * t * t * p3[0]
        )
        y = (
            mt * mt * mt * p0[1]
            + 3.0 * mt * mt * t * p1[1]
            + 3.0 * mt * t * t * p2[1]
            + t * t * t * p3[1]
        )
        pts.append((x, y))
    return pts


def validate_obsidian_canvas(path: Path) -> ValidationResult:
    res = ValidationResult(path=path, fmt="canvas")
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        res.errors.append(f"Cannot read UTF-8 file: {exc}")
        return res

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        res.errors.append(f"Invalid JSON at line {exc.lineno}, col {exc.colno}: {exc.msg}")
        return res

    if not isinstance(data, dict):
        res.errors.append("Root JSON value must be an object with 'nodes' and 'edges'")
        return res

    nodes = data.get("nodes")
    if not isinstance(nodes, list):
        res.errors.append("Missing or invalid 'nodes' array")
        return res
    if not nodes:
        res.errors.append("'nodes' array is empty")
        return res

    edges = data.get("edges")
    if edges is None:
        res.warnings.append("Top-level 'edges' array is omitted; defaulting to empty list")
        edges = []
    elif not isinstance(edges, list):
        res.errors.append("Top-level 'edges' must be an array")
        edges = []

    seen_ids: set[str] = set()
    node_ids: set[str] = set()
    node_rects: dict[str, dict[str, int]] = {}
    groups: list[tuple[int, str, dict[str, int]]] = []
    cards: list[tuple[int, str, dict[str, int]]] = []

    for idx, node in enumerate(nodes):
        prefix = f"nodes[{idx}]"
        if not isinstance(node, dict):
            res.errors.append(f"{prefix}: node must be an object")
            continue

        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip():
            res.errors.append(f"{prefix}: missing non-empty string 'id'")
            nid_label = prefix
        else:
            nid_label = f"node '{nid}'"
            if nid in seen_ids:
                res.errors.append(f"{prefix}: duplicate global id '{nid}'")
            seen_ids.add(nid)
            node_ids.add(nid)

        ntype = node.get("type")
        if ntype not in VALID_NODE_TYPES:
            res.errors.append(f"{nid_label}: invalid 'type' {ntype!r} (must be one of {sorted(VALID_NODE_TYPES)})")

        coords_valid = True
        for coord in ("x", "y"):
            val = node.get(coord)
            if not is_strict_int(val):
                res.errors.append(f"{nid_label}: '{coord}' must be an integer (got {val!r})")
                coords_valid = False
        for dim in ("width", "height"):
            val = node.get(dim)
            if not is_strict_int(val) or val <= 0:
                res.errors.append(f"{nid_label}: '{dim}' must be a positive integer (got {val!r})")
                coords_valid = False

        if "color" in node and not is_valid_canvas_color(node["color"]):
            res.errors.append(
                f"{nid_label}: invalid 'color' {node['color']!r} (expected preset '1'-'6' or 6-digit '#RRGGBB')"
            )

        if ntype == "text":
            txt = node.get("text")
            if not isinstance(txt, str) or not txt.strip():
                res.errors.append(f"{nid_label}: text node requires non-empty string 'text'")
            elif coords_valid:
                est_h = estimate_obsidian_text_height(txt, node["width"])
                if est_h > node["height"]:
                    res.warnings.append(
                        f"{nid_label}: Markdown text likely overflows height={node['height']}px at width={node['width']}px (estimated ~{est_h}px needed)"
                    )
        elif ntype == "file":
            fval = node.get("file")
            if not isinstance(fval, str) or not fval.strip():
                res.errors.append(f"{nid_label}: file node requires non-empty string 'file'")
            if "subpath" in node:
                sub = node["subpath"]
                if not isinstance(sub, str) or not sub.startswith("#"):
                    res.errors.append(f"{nid_label}: file 'subpath' must be a string starting with '#'")
        elif ntype == "link":
            uval = node.get("url")
            if not isinstance(uval, str) or not uval.strip():
                res.errors.append(f"{nid_label}: link node requires non-empty string 'url'")
            elif not re.match(r"^https?://", uval.strip(), re.IGNORECASE):
                res.warnings.append(f"{nid_label}: link 'url' {uval!r} should start with http:// or https://")
        elif ntype == "group":
            if "label" in node and not isinstance(node["label"], str):
                res.errors.append(f"{nid_label}: group 'label' must be a string")
            if "background" in node and not isinstance(node["background"], str):
                res.errors.append(f"{nid_label}: group 'background' must be a string")
            if "backgroundStyle" in node:
                if node["backgroundStyle"] not in VALID_BG_STYLES:
                    res.errors.append(
                        f"{nid_label}: invalid 'backgroundStyle' {node['backgroundStyle']!r}"
                    )
                if not node.get("background"):
                    res.warnings.append(f"{nid_label}: 'backgroundStyle' set without 'background'")

        if coords_valid and isinstance(nid, str) and nid.strip():
            rect = {
                "x": node["x"],
                "y": node["y"],
                "width": node["width"],
                "height": node["height"],
            }
            node_rects[nid] = rect
            if ntype == "group":
                groups.append((idx, nid, rect))
            elif ntype in VALID_NODE_TYPES:
                cards.append((idx, nid, rect))

    if not cards:
        res.errors.append("Canvas contains zero content cards (text/file/link)")

    # Z-index warning if any group appears after any card
    if groups and cards:
        first_card_idx, first_card_id, _ = cards[0]
        for g_idx, g_id, _ in groups:
            if g_idx > first_card_idx:
                res.warnings.append(
                    f"Group '{g_id}' (index {g_idx}) appears after card '{first_card_id}' (index {first_card_idx}); emit all groups before cards"
                )

    # Group-Group overlap & spacing checks
    for i in range(len(groups)):
        _, gid1, r1 = groups[i]
        for j in range(i + 1, len(groups)):
            _, gid2, r2 = groups[j]
            if boxes_overlap(r1, r2):
                res.errors.append(f"Overlapping groups: '{gid1}' and '{gid2}' intersect")
            else:
                y_overlap = r1["y"] < r2["y"] + r2["height"] and r1["y"] + r1["height"] > r2["y"]
                x_overlap = r1["x"] < r2["x"] + r2["width"] and r1["x"] + r1["width"] > r2["x"]
                if y_overlap:
                    dx = max(r1["x"] - (r2["x"] + r2["width"]), r2["x"] - (r1["x"] + r1["width"]))
                    if dx < 40:
                        res.warnings.append(f"Tight horizontal gap ({dx}px < 40px) between groups '{gid1}' and '{gid2}'")
                if x_overlap:
                    dy = max(r1["y"] - (r2["y"] + r2["height"]), r2["y"] - (r1["y"] + r1["height"]))
                    if dy < 60:
                        res.warnings.append(f"Tight vertical gap ({dy}px < 60px) between groups '{gid1}' and '{gid2}'")

    # Card-Card overlap checks
    for i in range(len(cards)):
        _, cid1, r1 = cards[i]
        for j in range(i + 1, len(cards)):
            _, cid2, r2 = cards[j]
            if boxes_overlap(r1, r2):
                res.errors.append(f"Overlapping cards: '{cid1}' and '{cid2}' intersect")

    # Card-Group containment, padding, and z-index inversion checks
    for c_idx, cid, cr in cards:
        for g_idx, gid, gr in groups:
            if boxes_overlap(cr, gr):
                if g_idx > c_idx:
                    res.errors.append(
                        f"Z-index inversion: group '{gid}' (index {g_idx}) appears after enclosed card '{cid}' (index {c_idx})"
                    )
                if not box_inside(cr, gr):
                    res.errors.append(
                        f"Card '{cid}' partially bleeds across border of group '{gid}'"
                    )
                else:
                    pad_left = cr["x"] - gr["x"]
                    pad_right = (gr["x"] + gr["width"]) - (cr["x"] + cr["width"])
                    pad_top = cr["y"] - gr["y"]
                    pad_bottom = (gr["y"] + gr["height"]) - (cr["y"] + cr["height"])
                    if pad_top < 40:
                        res.warnings.append(
                            f"Card '{cid}' top clearance in group '{gid}' is {pad_top}px (recommended >= 40px)"
                        )
                    min_side = min(pad_left, pad_right, pad_bottom)
                    if min_side < 20:
                        res.warnings.append(
                            f"Card '{cid}' side/bottom padding in group '{gid}' is {min_side}px (recommended >= 20px)"
                        )

    # Edge checks
    seen_edges: set[tuple[str, str, str | None, str | None]] = set()
    labeled_midpoints: list[tuple[str, str, float, float, float]] = []
    for idx, edge in enumerate(edges):
        prefix = f"edges[{idx}]"
        if not isinstance(edge, dict):
            res.errors.append(f"{prefix}: edge must be an object")
            continue

        eid = edge.get("id")
        if not isinstance(eid, str) or not eid.strip():
            res.errors.append(f"{prefix}: missing non-empty string 'id'")
            eid_label = prefix
        else:
            eid_label = f"edge '{eid}'"
            if eid in seen_ids:
                res.errors.append(f"{prefix}: duplicate global id '{eid}'")
            seen_ids.add(eid)

        fn = edge.get("fromNode")
        tn = edge.get("toNode")
        if not isinstance(fn, str) or fn not in node_ids:
            res.errors.append(f"{eid_label}: dangling 'fromNode' {fn!r} (not found in nodes)")
        if not isinstance(tn, str) or tn not in node_ids:
            res.errors.append(f"{eid_label}: dangling 'toNode' {tn!r} (not found in nodes)")
        if isinstance(fn, str) and fn == tn:
            res.errors.append(f"{eid_label}: self-loop edge on node '{fn}'")

        for side_key in ("fromSide", "toSide"):
            if side_key in edge and edge[side_key] not in VALID_SIDES:
                res.errors.append(f"{eid_label}: invalid '{side_key}' {edge[side_key]!r}")

        for end_key in ("fromEnd", "toEnd"):
            if end_key in edge and edge[end_key] not in VALID_ENDS:
                res.errors.append(f"{eid_label}: invalid '{end_key}' {edge[end_key]!r}")

        if "color" in edge and not is_valid_canvas_color(edge["color"]):
            res.errors.append(f"{eid_label}: invalid 'color' {edge['color']!r}")

        lbl = edge.get("label")
        if "label" in edge:
            if not isinstance(lbl, str):
                res.errors.append(f"{eid_label}: 'label' must be a string")
            elif len(lbl) > 60:
                res.warnings.append(f"{eid_label}: edge label is {len(lbl)} chars (keep <= 60 chars)")

        if isinstance(fn, str) and isinstance(tn, str) and fn in node_rects and tn in node_rects:
            fs = edge.get("fromSide") if edge.get("fromSide") in VALID_SIDES else None
            ts = edge.get("toSide") if edge.get("toSide") in VALID_SIDES else None
            edge_sig = (fn, tn, fs, ts)
            if edge_sig in seen_edges:
                res.warnings.append(f"{eid_label}: duplicate edge ({fn} -> {tn})")
            seen_edges.add(edge_sig)
            if fs and ts:
                p1 = side_anchor_point(node_rects[fn], fs)
                p2 = side_anchor_point(node_rects[tn], ts)
                dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                if isinstance(lbl, str) and lbl.strip():
                    if dist < 36.0:
                        res.warnings.append(
                            f"{eid_label}: labeled edge spans only {dist:.0f}px between '{fn}' ({fs}) and '{tn}' ({ts}); increase card gap >= 44px"
                        )
                    c_mid = max(50.0, min(250.0, dist * 0.4))
                    mid_pt = sample_obsidian_bezier(p1, fs, p2, ts, c_mid, steps=2)[1]
                    lbl_w = len(lbl.strip()) * 7.5 + 18.0
                    labeled_midpoints.append((eid_label, lbl.strip(), mid_pt[0], mid_pt[1], lbl_w))

                # Cubic Bezier non-endpoint card crossing check across Obsidian's handle range
                c_adapt = max(50.0, min(250.0, dist * 0.4))
                handles = [c_adapt]
                if dist > 180.0:
                    handles.append(min(250.0, max(120.0, dist * 0.5)))
                crossed_cards: list[str] = []
                for h_len in handles:
                    pts = sample_obsidian_bezier(p1, fs, p2, ts, h_len, steps=64)
                    for _, cid, cr in cards:
                        if cid in (fn, tn) or cid in crossed_cards:
                            continue
                        for px, py in pts[2:-2]:
                            if (
                                cr["x"] + 1 < px < cr["x"] + cr["width"] - 1
                                and cr["y"] + 1 < py < cr["y"] + cr["height"] - 1
                            ):
                                crossed_cards.append(cid)
                                break
                for cid in crossed_cards:
                    res.warnings.append(
                        f"{eid_label}: cubic Bezier path ({fn}.{fs} -> {tn}.{ts}) crosses non-endpoint card '{cid}'; reroute sides or adjust card placement"
                    )

    # Check labeled edge midpoint collisions (e.g. X-crossing edges stacking labels on top of each other)
    for i in range(len(labeled_midpoints)):
        e1, l1, x1, y1, w1 = labeled_midpoints[i]
        for j in range(i + 1, len(labeled_midpoints)):
            e2, l2, x2, y2, w2 = labeled_midpoints[j]
            if abs(x1 - x2) < (w1 + w2) * 0.5 and abs(y1 - y2) < 26.0:
                res.warnings.append(
                    f"Edge label overlap: {e1} ({l1!r}) and {e2} ({l2!r}) collide near ({(x1 + x2) / 2:.0f}, {(y1 + y2) / 2:.0f})"
                )

    res.stats = {"groups": len(groups), "cards": len(cards), "edges": len(edges)}
    return res


class CanvasHTMLScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.external_scripts: list[str] = []
        self.external_links: list[str] = []
        self.external_media: list[tuple[str, str]] = []
        self.inline_external_styles: list[str] = []
        self.style_blocks: list[str] = []
        self.inline_js_blocks: list[str] = []
        self.canvas_data_blocks: list[str] = []
        self.inline_event_attrs: list[tuple[str, str]] = []
        self._current_tag: str | None = None
        self._current_is_json_data: bool = False
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag_l == "script":
            src = attr_map.get("src", "")
            if src and EXTERNAL_URL_RE.match(src):
                self.external_scripts.append(src)
            self._current_tag = "script"
            self._current_is_json_data = (
                attr_map.get("id") == "canvas-data"
                and attr_map.get("type", "").lower().split(";")[0].strip() == "application/json"
            )
            self._buf = []
        elif tag_l == "link":
            href = attr_map.get("href", "")
            if href and EXTERNAL_URL_RE.match(href):
                self.external_links.append(href)
        elif tag_l == "style":
            self._current_tag = "style"
            self._buf = []
        elif tag_l in ("img", "iframe", "source"):
            src = attr_map.get("src", "")
            if src and EXTERNAL_URL_RE.match(src):
                self.external_media.append((tag_l, src))
        elif tag_l == "object":
            data_url = attr_map.get("data", "")
            if data_url and EXTERNAL_URL_RE.match(data_url):
                self.external_media.append((tag_l, data_url))

        inline_style = attr_map.get("style", "")
        if inline_style and CSS_EXTERNAL_URL_RE.search(inline_style):
            self.inline_external_styles.append(tag_l)

        for attr_name in attr_map:
            if attr_name.startswith("on") and len(attr_name) > 2:
                self.inline_event_attrs.append((tag_l, attr_name))

    def handle_data(self, data: str) -> None:
        if self._current_tag in ("script", "style"):
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "script" and self._current_tag == "script":
            body = "".join(self._buf)
            if self._current_is_json_data:
                self.canvas_data_blocks.append(body)
            elif body.strip():
                self.inline_js_blocks.append(body)
            self._current_tag = None
            self._current_is_json_data = False
            self._buf = []
        elif tag_l == "style" and self._current_tag == "style":
            self.style_blocks.append("".join(self._buf))
            self._current_tag = None
            self._buf = []


def validate_html_canvas(path: Path) -> ValidationResult:
    res = ValidationResult(path=path, fmt="html")
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        res.errors.append(f"Cannot read UTF-8 file: {exc}")
        return res

    scanner = CanvasHTMLScanner()
    scanner.feed(raw)
    scanner.close()

    # Zero-CDN and portability checks
    for src in scanner.external_scripts:
        res.errors.append(f"External CDN <script src='{src}'> is forbidden (must be 100% offline)")
    for href in scanner.external_links:
        res.errors.append(f"External CDN <link href='{href}'> is forbidden (must be 100% offline)")
    for tag_l, url in scanner.external_media:
        res.errors.append(f"External resource <{tag_l} ...='{url}'> is forbidden (must be 100% offline)")
    for tag_l in scanner.inline_external_styles:
        res.errors.append(f"Inline style on <{tag_l}> references external url(...) (must be 100% offline)")
    for css in scanner.style_blocks:
        if CSS_EXTERNAL_IMPORT_RE.search(css):
            res.errors.append("External CSS @import URL is forbidden (must be 100% offline)")
        if CSS_EXTERNAL_URL_RE.search(css):
            res.errors.append("External CSS url(...) resource is forbidden (must be 100% offline)")
        if GRID_SVG_TRAP_RE.search(css):
            res.warnings.append(
                "CSS places .connector-overlay in CSS Grid flow (grid-area); use position: absolute; inset: 0 to prevent SVG viewBox height feedback gaps"
            )

    # Scan HTML/CSS/JS outside #canvas-data so legitimate code snippets mentioning CDN URLs do not false-positive
    raw_without_data = CANVAS_DATA_SCRIPT_RE.sub("", raw).lower()
    for token, msg in FORBIDDEN_HTML_TOKENS:
        if token in raw_without_data:
            res.errors.append(f"Portability violation: {msg} ({token})")

    # Check JS HTML escaping safety and event delegation
    combined_js = "\n".join(scanner.inline_js_blocks)
    has_basic_escape = "&amp;" in combined_js and "&lt;" in combined_js and "&gt;" in combined_js
    if not has_basic_escape:
        res.errors.append("Inline JavaScript is missing HTML entity escaping (&amp;, &lt;, &gt;)")
    elif "&quot;" not in combined_js or ("&#39;" not in combined_js and "&#039;" not in combined_js):
        res.warnings.append("HTML escaping helper should also escape quotes (&quot; and &#39;)")

    unescaped_hits = UNESCAPED_FIELD_INTERP_RE.findall(combined_js)
    if unescaped_hits:
        sample = ", ".join(sorted(set(unescaped_hits))[:4])
        res.errors.append(f"Unescaped template interpolation in inline JS ({sample}); wrap in escapeHtml(...)")

    if scanner.inline_event_attrs or INLINE_JS_ONCLICK_RE.search(combined_js):
        res.warnings.append("Detected inline event handler (e.g. onclick=...); prefer delegated data-* attributes")

    # Parse embedded JSON data block
    if not scanner.canvas_data_blocks:
        res.errors.append("Missing required <script id=\"canvas-data\" type=\"application/json\"> block")
        return res
    if len(scanner.canvas_data_blocks) > 1:
        res.errors.append("Found multiple <script id=\"canvas-data\"> blocks (expected exactly 1)")

    raw_json = scanner.canvas_data_blocks[0]
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        res.errors.append(f"Invalid JSON inside #canvas-data at line {exc.lineno}, col {exc.colno}: {exc.msg}")
        return res

    if not isinstance(data, dict):
        res.errors.append("#canvas-data root must be a JSON object")
        return res

    # Meta validation
    meta = data.get("meta")
    scope_val: str | None = None
    if not isinstance(meta, dict):
        res.errors.append("Missing or invalid 'meta' object")
        meta = {}
    else:
        if not isinstance(meta.get("title"), str) or not meta["title"].strip():
            res.errors.append("'meta.title' must be a non-empty string")
        raw_scope = meta.get("scope")
        if raw_scope is not None:
            if not isinstance(raw_scope, str) or raw_scope not in VALID_HTML_SCOPES:
                res.errors.append(
                    f"'meta.scope' invalid {raw_scope!r} (expected one of {sorted(VALID_HTML_SCOPES)})"
                )
            else:
                scope_val = raw_scope

    # Rows & layers validation
    rows = data.get("rows")
    layer_ids: set[str] = set()
    if not isinstance(rows, list) or not rows:
        res.errors.append("Missing or empty 'rows' array")
        rows = []
    else:
        for r_idx, row in enumerate(rows):
            if not isinstance(row, dict):
                res.errors.append(f"rows[{r_idx}]: row must be an object")
                continue
            layout = row.get("layout")
            if layout not in VALID_ROW_LAYOUTS:
                res.errors.append(f"rows[{r_idx}]: invalid layout {layout!r} (expected 'full' or 'split')")
            layers = row.get("layers")
            if not isinstance(layers, list) or not layers:
                res.errors.append(f"rows[{r_idx}]: 'layers' must be a non-empty array")
                continue
            if layout == "split" and len(layers) < 2:
                res.errors.append(f"rows[{r_idx}]: 'split' row requires at least 2 layers")
            for l_idx, layer in enumerate(layers):
                if not isinstance(layer, dict):
                    res.errors.append(f"rows[{r_idx}].layers[{l_idx}]: layer must be an object")
                    continue
                lid = layer.get("id")
                if not isinstance(lid, str) or not lid.strip():
                    res.errors.append(f"rows[{r_idx}].layers[{l_idx}]: missing non-empty string 'id'")
                elif lid in layer_ids:
                    res.errors.append(f"rows[{r_idx}].layers[{l_idx}]: duplicate layer id '{lid}'")
                else:
                    layer_ids.add(lid)
                if not isinstance(layer.get("title"), str) or not layer["title"].strip():
                    res.errors.append(f"layer '{lid}': missing non-empty string 'title'")

    # Folder groups validation
    folder_groups = data.get("folderGroups")
    folder_group_set: set[str] | None = None
    if folder_groups is None:
        res.warnings.append("Missing 'folderGroups' array for Left Repo Folder Scaffold ordering")
    elif not isinstance(folder_groups, list) or not folder_groups:
        res.errors.append("'folderGroups' must be a non-empty array of strings")
    else:
        folder_group_set = set()
        for fg in folder_groups:
            if not isinstance(fg, str) or not fg.strip():
                res.errors.append(f"Invalid folderGroup entry {fg!r}")
            elif fg in folder_group_set:
                res.warnings.append(f"Duplicate entry '{fg}' in folderGroups")
            else:
                folder_group_set.add(fg)

    # Nodes validation
    nodes = data.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        res.errors.append("Missing or empty 'nodes' array")
        return res

    if len(nodes) < 6:
        res.warnings.append(f"Canvas has only {len(nodes)} nodes (recommended 6-16)")
    elif len(nodes) > 18:
        res.warnings.append(f"Canvas has {len(nodes)} nodes (hard cap 18 for cognitive load)")

    node_map: dict[str, dict[str, Any]] = {}
    used_folder_groups: set[str] = set()
    used_layers: set[str] = set()
    req_str_fields = (
        "title", "layer", "layerLabel", "kind", "kindLabel",
        "file", "folderGroup", "shortFile", "summary", "why", "breaks", "code",
    )

    for idx, node in enumerate(nodes):
        prefix = f"nodes[{idx}]"
        if not isinstance(node, dict):
            res.errors.append(f"{prefix}: node must be an object")
            continue

        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip():
            res.errors.append(f"{prefix}: missing non-empty string 'id'")
            continue
        if nid in node_map:
            res.errors.append(f"{prefix}: duplicate node id '{nid}'")
            continue
        node_map[nid] = node

        for key in req_str_fields:
            val = node.get(key)
            if not isinstance(val, str) or not val.strip():
                res.errors.append(f"node '{nid}': missing non-empty string '{key}'")

        kind = node.get("kind")
        if kind not in VALID_HTML_KINDS:
            res.errors.append(f"node '{nid}': invalid kind {kind!r} (expected 'design' or 'engineering')")

        layer = node.get("layer")
        if isinstance(layer, str) and layer.strip():
            used_layers.add(layer)
            if layer_ids and layer not in layer_ids:
                res.errors.append(f"node '{nid}': layer '{layer}' not defined in 'rows'")

        status = node.get("status")
        if status is None:
            res.warnings.append(f"node '{nid}': missing 'status' ('projected' | 'added' | 'modified' | 'existing')")
        elif status not in VALID_HTML_STATUSES:
            res.errors.append(f"node '{nid}': invalid status {status!r}")
        elif scope_val and status not in SCOPE_ALLOWED_STATUSES[scope_val]:
            res.warnings.append(
                f"node '{nid}': status '{status}' conflicts with meta.scope='{scope_val}' (expected {sorted(SCOPE_ALLOWED_STATUSES[scope_val])})"
            )

        fg = node.get("folderGroup")
        if isinstance(fg, str) and fg.strip():
            used_folder_groups.add(fg)
            if folder_group_set is not None and fg not in folder_group_set:
                res.errors.append(f"node '{nid}': folderGroup '{fg}' not listed in 'folderGroups'")

        for rel_key in ("plugsFrom", "plugsTo"):
            rel = node.get(rel_key)
            if not isinstance(rel, list):
                res.errors.append(f"node '{nid}': '{rel_key}' must be an array")
            else:
                seen_rel: set[str] = set()
                for target in rel:
                    if not isinstance(target, str) or not target.strip():
                        res.errors.append(f"node '{nid}': invalid entry {target!r} in '{rel_key}'")
                    elif target == nid:
                        res.errors.append(f"node '{nid}': self-reference in '{rel_key}'")
                    elif target in seen_rel:
                        res.warnings.append(f"node '{nid}': duplicate target '{target}' in '{rel_key}'")
                    else:
                        seen_rel.add(target)

        breaks = node.get("breaks", "")
        if isinstance(breaks, str) and breaks.strip():
            if len(breaks.strip()) < 25:
                res.warnings.append(f"node '{nid}': 'breaks' note is very short (< 25 chars); specify trigger + failure")
            elif VAGUE_BREAKS_RE.search(breaks):
                res.warnings.append(f"node '{nid}': 'breaks' note uses vague cliche; name concrete failure mode")

    for empty_layer in sorted(layer_ids - used_layers):
        res.warnings.append(f"layer '{empty_layer}' has zero mapped nodes")

    if folder_group_set is not None:
        unused_fg = sorted(folder_group_set - used_folder_groups)
        for fg in unused_fg:
            res.warnings.append(f"folderGroup '{fg}' has zero mapped nodes")

    # Cross-node reference & symmetry checks
    for nid, node in node_map.items():
        for rel_key in ("plugsFrom", "plugsTo"):
            rel = node.get(rel_key, [])
            if not isinstance(rel, list):
                continue
            for target in rel:
                if isinstance(target, str) and target not in node_map:
                    res.errors.append(f"node '{nid}': dangling id '{target}' in '{rel_key}'")

        plugs_to = node.get("plugsTo", [])
        if isinstance(plugs_to, list):
            for target in plugs_to:
                if target in node_map:
                    t_from = node_map[target].get("plugsFrom", [])
                    if isinstance(t_from, list) and nid not in t_from:
                        res.warnings.append(
                            f"Asymmetric wiring: '{nid}'.plugsTo contains '{target}', but '{target}'.plugsFrom lacks '{nid}'"
                        )

        plugs_from = node.get("plugsFrom", [])
        if isinstance(plugs_from, list):
            for caller in plugs_from:
                if caller in node_map:
                    c_to = node_map[caller].get("plugsTo", [])
                    if isinstance(c_to, list) and nid not in c_to:
                        res.warnings.append(
                            f"Asymmetric wiring: '{nid}'.plugsFrom contains '{caller}', but '{caller}'.plugsTo lacks '{nid}'"
                        )

    default_sel = meta.get("defaultSelectedId")
    if default_sel is not None:
        if not isinstance(default_sel, str) or default_sel not in node_map:
            res.errors.append(f"meta.defaultSelectedId '{default_sel}' does not exist in nodes")

    # Seams validation
    seams = data.get("seams", [])
    seam_item_count = 0
    if not isinstance(seams, list):
        res.errors.append("'seams' must be an array")
    else:
        for s_idx, strip in enumerate(seams):
            if not isinstance(strip, dict):
                res.errors.append(f"seams[{s_idx}]: seam strip must be an object")
                continue
            after_row = strip.get("afterRow")
            if not is_strict_int(after_row) or after_row < 0 or (rows and after_row >= len(rows)):
                res.errors.append(f"seams[{s_idx}]: invalid 'afterRow' {after_row!r}")
            elif rows and len(rows) > 1 and after_row == len(rows) - 1:
                res.warnings.append(
                    f"seams[{s_idx}]: afterRow={after_row} places seam strip below the final row instead of between rows"
                )
            items = strip.get("items")
            if not isinstance(items, list) or not items:
                res.errors.append(f"seams[{s_idx}]: 'items' must be a non-empty array")
                continue
            for i_idx, item in enumerate(items):
                seam_item_count += 1
                if not isinstance(item, dict):
                    res.errors.append(f"seams[{s_idx}].items[{i_idx}]: item must be an object")
                    continue
                target_id = item.get("nodeId")
                if not isinstance(target_id, str) or target_id not in node_map:
                    res.errors.append(f"seams[{s_idx}].items[{i_idx}]: dangling nodeId {target_id!r}")
                if not isinstance(item.get("label"), str) or not item["label"].strip():
                    res.errors.append(f"seams[{s_idx}].items[{i_idx}]: missing non-empty string 'label'")

    # Flows validation (supports list of flow objects or dict keyed by flow ID)
    flows = data.get("flows", [])
    flow_entries: list[tuple[str, Any]] = []
    if isinstance(flows, list):
        seen_flow_ids: set[str] = set()
        for f_idx, fl in enumerate(flows):
            fid = fl.get("id") if isinstance(fl, dict) else f"flows[{f_idx}]"
            if isinstance(fl, dict):
                if not isinstance(fid, str) or not fid.strip():
                    res.errors.append(f"flows[{f_idx}]: missing non-empty string 'id'")
                    fid = f"flows[{f_idx}]"
                elif fid in seen_flow_ids:
                    res.errors.append(f"flows[{f_idx}]: duplicate flow id '{fid}'")
                else:
                    seen_flow_ids.add(fid)
            flow_entries.append((str(fid), fl))
    elif isinstance(flows, dict):
        flow_entries = list(flows.items())
    else:
        res.errors.append("'flows' must be an array or object")

    if not flow_entries:
        res.warnings.append("Canvas defines zero end-to-end flows (recommended 1-3)")

    for fid, fl in flow_entries:
        if not isinstance(fl, dict):
            res.errors.append(f"flow '{fid}': must be an object")
            continue
        if not isinstance(fl.get("title"), str) or not fl["title"].strip():
            res.errors.append(f"flow '{fid}': missing non-empty string 'title'")
        order = fl.get("order")
        narrative = fl.get("narrative")
        if not isinstance(order, list) or not order:
            res.errors.append(f"flow '{fid}': 'order' must be a non-empty array of node IDs")
            continue
        if len(order) < 2:
            res.warnings.append(f"flow '{fid}': 'order' has fewer than 2 steps")
        for step_idx, step_id in enumerate(order):
            if not isinstance(step_id, str) or step_id not in node_map:
                res.errors.append(f"flow '{fid}': order[{step_idx}] references missing node id {step_id!r}")
            elif step_idx > 0 and order[step_idx - 1] == step_id:
                res.warnings.append(f"flow '{fid}': consecutive duplicate step '{step_id}' at indices {step_idx - 1} and {step_idx}")
        if not isinstance(narrative, list) or len(narrative) != len(order):
            res.errors.append(
                f"flow '{fid}': 'narrative' length ({len(narrative) if isinstance(narrative, list) else 'invalid'}) must match 'order' length ({len(order)})"
            )
        else:
            for n_idx, note in enumerate(narrative):
                if not isinstance(note, str) or not note.strip():
                    res.errors.append(f"flow '{fid}': narrative[{n_idx}] must be a non-empty string")

    res.stats = {
        "layers": len(layer_ids),
        "nodes": len(node_map),
        "seams": seam_item_count,
        "flows": len(flow_entries),
    }
    return res


def detect_format(path: Path, explicit: str) -> str:
    if explicit != "auto":
        return explicit
    ext = path.suffix.lower()
    if ext in (".canvas", ".json"):
        return "canvas"
    if ext in (".html", ".htm"):
        return "html"
    return "canvas"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministically validate sdlc-design-canvas .canvas (JSON Canvas 1.0) and .html outputs."
    )
    parser.add_argument("files", nargs="+", help="One or more .canvas or .html files to validate")
    parser.add_argument(
        "--format",
        choices=("auto", "canvas", "html"),
        default="auto",
        help="Force output format instead of inferring from file extension (default: auto)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (asymmetric wiring, tight padding, missing status, vague breakage notes) as errors",
    )
    parser.add_argument(
        "--json",
        dest="json_out",
        action="store_true",
        help="Emit machine-readable JSON validation report",
    )
    args = parser.parse_args()

    results: list[ValidationResult] = []
    any_failed = False

    for raw_path in args.files:
        p = Path(raw_path).resolve()
        fmt = detect_format(p, args.format)
        if not p.is_file():
            r = ValidationResult(path=p, fmt=fmt, errors=[f"File not found: {p}"])
        elif fmt == "canvas":
            r = validate_obsidian_canvas(p)
        else:
            r = validate_html_canvas(p)
        results.append(r)
        if not r.ok(strict=args.strict):
            any_failed = True

    if args.json_out:
        payload = [
            {
                "file": str(r.path),
                "format": r.fmt,
                "status": "PASS" if r.ok(strict=args.strict) else "FAIL",
                "stats": r.stats,
                "errors": r.errors,
                "warnings": r.warnings,
            }
            for r in results
        ]
        print(json.dumps(payload, indent=2))
    else:
        for r in results:
            status = "PASS" if r.ok(strict=args.strict) else "FAIL"
            stat_str = ", ".join(f"{k}={v}" for k, v in r.stats.items())
            print(f"{status} [{r.fmt}] {r.path.name}" + (f" ({stat_str})" if stat_str else ""))
            for err in r.errors:
                print(f"  ERROR: {err}")
            for warn in r.warnings:
                label = "ERROR (strict)" if args.strict else "WARN"
                print(f"  {label}: {warn}")

    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
