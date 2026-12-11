#!/usr/bin/env python3
"""Map text offsets to printed pages when the extracted text contains page anchors.

The mapper never invents page numbers. Low-confidence anchors require human review.
"""
import argparse
import bisect
import json
import pathlib
import re
import sys
from dataclasses import asdict, dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Anchor:
    position: int
    page: str
    confidence: str
    marker: str
    placement: str


@dataclass(frozen=True)
class PageMapping:
    page: Optional[str]
    confidence: str
    marker: Optional[str]


PAGE_PATTERNS = (
    (re.compile(r"<!--\s*Page\s+(\d+)\s*-->", re.I), "high", "start"),
    (re.compile(r"^\s*Page\s+(\d+)\s+of\s+\d+\s*$", re.I | re.M), "high", "start"),
    (re.compile(r"^\s*[^\n]{0,100}\bPage\s+(\d+)\b[^\n]{0,100}$", re.I | re.M), "medium", "start"),
    (re.compile(r"^\s*(\d{1,4})\s*$", re.M), "low", "end"),
)
REJECTED_MARKER = re.compile(r"page number not for citation purposes", re.I)


def build_page_map(text: str) -> List[Anchor]:
    anchors = []
    for pattern, confidence, placement in PAGE_PATTERNS:
        for match in pattern.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            line = text[line_start:len(text) if line_end < 0 else line_end]
            if REJECTED_MARKER.search(line):
                continue
            anchors.append(Anchor(match.start(), match.group(1), confidence, match.group(0).strip(), placement))
    anchors.sort(key=lambda anchor: (anchor.position, {"high": 0, "medium": 1, "low": 2}[anchor.confidence]))
    deduped = []
    for anchor in anchors:
        if deduped and anchor.position == deduped[-1].position:
            if anchor.confidence == "high":
                deduped[-1] = anchor
            continue
        deduped.append(anchor)
    return deduped


def map_position(anchors: List[Anchor], position: int) -> PageMapping:
    if position < 0:
        raise ValueError("position must be non-negative")
    start_anchors = [anchor for anchor in anchors if anchor.placement == "start"]
    footer_anchors = [anchor for anchor in anchors if anchor.placement == "end"]
    latest_start_index = bisect.bisect_right([anchor.position for anchor in start_anchors], position) - 1
    latest_start = start_anchors[latest_start_index] if latest_start_index >= 0 else None
    if latest_start:
        next_footer_index = bisect.bisect_right(
            [anchor.position for anchor in footer_anchors], latest_start.position
        )
        footers_after_start = footer_anchors[next_footer_index:]
        first_footer_after_position = next(
            (anchor for anchor in footers_after_start if anchor.position >= position), None
        )
        footer_already_passed = any(anchor.position < position for anchor in footers_after_start)
        if first_footer_after_position and not footer_already_passed:
            if first_footer_after_position.page != latest_start.page:
                return PageMapping(
                    None, "conflict",
                    f"header={latest_start.page}; footer={first_footer_after_position.page}",
                )
            return PageMapping(latest_start.page, latest_start.confidence, latest_start.marker)
        if footer_already_passed:
            next_start = next((anchor for anchor in start_anchors if anchor.position > position), None)
            if next_start:
                return PageMapping(next_start.page, next_start.confidence, next_start.marker)
            next_footer = next(
                (anchor for anchor in footer_anchors if anchor.position >= position), None
            )
            if next_footer:
                return PageMapping(next_footer.page, "low", next_footer.marker)
            return PageMapping(None, "none", None)
        return PageMapping(latest_start.page, latest_start.confidence, latest_start.marker)
    first_footer = next((anchor for anchor in footer_anchors if anchor.position >= position), None)
    if first_footer:
        return PageMapping(first_footer.page, "low", first_footer.marker)
    return PageMapping(None, "none", None)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="Extracted full text, UTF-8")
    parser.add_argument("--position", type=int, action="append", default=[],
                        help="Zero-based character offset to map; may be repeated")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        text = pathlib.Path(args.file).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print("خطأ في قراءة الملف:", exc, file=sys.stderr)
        return 2
    anchors = build_page_map(text)
    result = {
        "anchors": [asdict(anchor) for anchor in anchors],
        "mappings": [
            {"position": position, **asdict(map_position(anchors, position))}
            for position in args.position
        ],
        "warning": "تخمين الصفحات من التذييلات منخفض الثقة؛ راجع المصدر الأصلي قبل الاستشهاد.",
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for anchor in anchors:
            print(f"{anchor.position}\t{anchor.page}\t{anchor.confidence}\t{anchor.marker}")
        for mapping in result["mappings"]:
            print(f"موضع {mapping['position']}: صفحة {mapping['page'] or 'غير معروفة'} ({mapping['confidence']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
