#!/usr/bin/env python3
"""Show numeric claims beside their source context for mandatory human confirmation."""
import argparse
import bisect
import json
import pathlib
import re
import sys
from typing import List, Set


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
NUMBER = re.compile(r"(?<![\w.])[+\-−]?[0-9٠-٩]+(?:[.,٫][0-9٠-٩]+)?[٪%]?")


def normalize_number(value: str) -> str:
    value = value.translate(DIGITS).replace("٪", "%")
    percent = value.endswith("%")
    number = value[:-1] if percent else value
    number = number.replace("−", "-")
    number = number.replace(",", ".").replace("٫", ".")
    return number + ("%" if percent else "")


def contexts_for(text: str, number: str, window: int) -> List[dict]:
    wanted = normalize_number(number)
    found = []
    boundaries = [match.span() for match in re.finditer(r"(?<!\d)[.!?؟\n](?!\d)", text)]
    boundary_ends = [end for _, end in boundaries]
    boundary_starts = [start for start, _ in boundaries]
    for match in NUMBER.finditer(text):
        if normalize_number(match.group()) != wanted:
            continue
        start, end = max(0, match.start() - window), min(len(text), match.end() + window)
        boundary_index = bisect.bisect_right(boundary_ends, match.start()) - 1
        sentence_start = boundary_ends[boundary_index] if boundary_index >= 0 else 0
        next_boundary = bisect.bisect_left(boundary_starts, match.end())
        sentence_end = boundary_starts[next_boundary] if next_boundary < len(boundaries) else len(text)
        found.append({
            "position": match.start(),
            "number_in_source": match.group(),
            "context": text[start:end].replace("\n", " "),
            "sentence_context": text[sentence_start:sentence_end].strip(),
        })
    return found


def token_set(text: str) -> Set[str]:
    stopwords = {
        "table", "population", "recorded", "reports", "separate", "the", "of", "in", "for", "and",
        "at", "under", "within",
    }
    tokens = set(re.findall(r"[^\W\d_]+", text.casefold(), flags=re.UNICODE))
    return {token for token in tokens if token not in stopwords}


def unrelated_contexts(contexts: List[dict]) -> bool:
    if len(contexts) < 2:
        return False
    sets = [token_set(item["sentence_context"]) for item in contexts]
    for i, left in enumerate(sets):
        for right in sets[i + 1:]:
            union = left | right
            if union and len(left & right) / len(union) < 0.08:
                return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Full source text or PDF-extracted text (UTF-8)")
    parser.add_argument("--claims", help="File containing claims whose numbers should be audited")
    parser.add_argument("--window", type=int, default=150)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.window < 1:
        parser.error("--window must be positive")
    try:
        source = pathlib.Path(args.source).read_text(encoding="utf-8")
        claims = pathlib.Path(args.claims).read_text(encoding="utf-8") if args.claims else source
    except (OSError, UnicodeError) as exc:
        print("خطأ في قراءة الملف:", exc, file=sys.stderr)
        return 2

    unique_numbers = {}
    for match in NUMBER.finditer(claims):
        unique_numbers.setdefault(normalize_number(match.group()), match.group())
    report = []
    for normalized, original in unique_numbers.items():
        contexts = contexts_for(source, original, args.window)
        report.append({
            "claim_number": original,
            "normalized": normalized,
            "source_occurrences": len(contexts),
            "unrelated_contexts": unrelated_contexts(contexts),
            "contexts": contexts,
            "reviewed": False,
            "confirmed": None,
            "required_action": "Compare the row, population, unit, period, and claim; confirm explicitly.",
        })
    output = {
        "status": "manual_confirmation_required",
        "numbers": report,
        "warning": "Presence of a number in the source does not prove it supports the claim.",
    }
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        for item in report:
            repeated = "؛ تكرر في سياقات مختلفة" if item["unrelated_contexts"] else ""
            print(f"\n{item['claim_number']}: {item['source_occurrences']} موضع{repeated}")
            for context in item["contexts"]:
                print(f"  [{context['position']}] {context['context']}")
            print("  يلزم تأكيد بشري لمطابقة الصف/المجتمع/الوحدة/الفترة.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
