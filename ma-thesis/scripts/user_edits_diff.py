#!/usr/bin/env python3
"""Compare Arabic user-edited text with passport draft versions without assuming the newest base."""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import unicodedata
from typing import List, Optional


ARABIC_DIACRITICS = {chr(code) for code in range(0x064B, 0x065F)} | {"ـ"}
FOLD = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و",
    "ﻻ": "لا", "ﻷ": "لا", "ﻹ": "لا", "ﻵ": "لا",
})
MIN_ALIGNMENT_SCORE = 0.12


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(FOLD)
    return "".join(ch for ch in text if ch not in ARABIC_DIACRITICS and not ch.isspace())


def char_grams(text: str, size: int = 3) -> collections.Counter:
    normalized = normalize(text)
    if len(normalized) < size:
        return collections.Counter({normalized: 1}) if normalized else collections.Counter()
    return collections.Counter(normalized[i:i + size] for i in range(len(normalized) - size + 1))


def containment(left: str, right: str) -> float:
    a, b = char_grams(left), char_grams(right)
    total = sum(a.values())
    if not total:
        return 0.0
    return sum((a & b).values()) / total


def split_paragraphs(text: str) -> List[str]:
    return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]


def split_sentences(text: str) -> List[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?؟])\s+|\n+", text) if part.strip()]


def align_sentences(before: str, after: str) -> List[dict]:
    old, new = split_sentences(before), split_sentences(after)
    pairs = sorted(
        ((containment(left, right), i, j) for i, left in enumerate(old) for j, right in enumerate(new)),
        reverse=True,
    )
    matched_old, matched_new, result = set(), set(), []
    for score, i, j in pairs:
        if score < MIN_ALIGNMENT_SCORE:
            break
        if i in matched_old or j in matched_new:
            continue
        matched_old.add(i)
        matched_new.add(j)
        result.append({
            "operation": "unchanged" if score >= 0.92 else "modified",
            "similarity": round(score, 4), "before": old[i], "after": new[j],
        })
    result.extend({"operation": "deleted", "before": sentence, "after": None}
                  for i, sentence in enumerate(old) if i not in matched_old)
    result.extend({"operation": "added", "before": None, "after": sentence}
                  for j, sentence in enumerate(new) if j not in matched_new)
    return result


def load_drafts(passport: pathlib.Path, name: Optional[str]):
    index = json.loads((passport / "index.json").read_text(encoding="utf-8"))
    candidates = []
    for draft in index.get("drafts", []):
        if name and draft.get("name") != name:
            continue
        path = (passport / draft["file"]).resolve()
        if passport.resolve() not in path.parents:
            raise ValueError(f"Draft path escapes passport: {draft['file']}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != draft.get("sha256"):
            raise ValueError(f"Draft hash mismatch: {draft['file']}")
        candidates.append({**draft, "text": data.decode("utf-8")})
    return candidates


def compare_to_draft(edited: str, draft: dict) -> dict:
    edit_paragraphs = split_paragraphs(edited)
    base_paragraphs = split_paragraphs(draft["text"])
    pairs = sorted(
        ((containment(base, edit), base_index, edit_index)
         for base_index, base in enumerate(base_paragraphs, 1)
         for edit_index, edit in enumerate(edit_paragraphs)),
        reverse=True,
    )
    matched_base, matched_edit, aligned = set(), set(), []
    for score, base_index, edit_index in pairs:
        if score < MIN_ALIGNMENT_SCORE:
            break
        if base_index in matched_base or edit_index in matched_edit:
            continue
        matched_base.add(base_index)
        matched_edit.add(edit_index)
        base, edit = base_paragraphs[base_index - 1], edit_paragraphs[edit_index]
        aligned.append({
            "operation": "unchanged" if score >= 0.92 else "modified",
            "edited_paragraph": edit,
            "base_paragraph_number": base_index,
            "similarity": round(score, 4),
            "base_paragraph": base,
            "sentence_changes": align_sentences(base, edit),
        })
    aligned.extend({
        "operation": "added", "edited_paragraph": edit, "base_paragraph_number": None,
        "similarity": 0.0, "base_paragraph": None, "sentence_changes": align_sentences("", edit),
    } for edit_index, edit in enumerate(edit_paragraphs) if edit_index not in matched_edit)
    aligned.extend({
        "operation": "deleted", "edited_paragraph": None, "base_paragraph_number": base_index,
        "similarity": 0.0, "base_paragraph": base, "sentence_changes": align_sentences(base, ""),
    } for base_index, base in enumerate(base_paragraphs, 1) if base_index not in matched_base)
    comparable = [item["similarity"] for item in aligned if item["operation"] != "added"]
    average = sum(comparable) / len(comparable) if comparable else 0.0
    return {
        "name": draft["name"], "version": draft["version"], "file": draft["file"],
        "score": round(average, 4), "paragraphs": aligned,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edited", help="User-edited UTF-8 text file")
    parser.add_argument("--passport", default="passport")
    parser.add_argument("--name", help="Limit search to a draft name")
    parser.add_argument("--base-version", type=int, help="Explicitly select the correct base draft version")
    parser.add_argument("--out", help="Write the report as JSON")
    parser.add_argument("--save-draft", action="store_true",
                        help="Save the JSON report using passport draft save as a corrections-log draft")
    args = parser.parse_args()
    try:
        edited = pathlib.Path(args.edited).read_text(encoding="utf-8")
        drafts = load_drafts(pathlib.Path(args.passport), args.name)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print("خطأ:", exc, file=sys.stderr)
        return 2
    if not drafts:
        print("لم توجد مسودات مطابقة في الجواز.", file=sys.stderr)
        return 2
    results = [compare_to_draft(edited, draft) for draft in drafts]
    results.sort(key=lambda item: (item["score"], item["version"]), reverse=True)
    selected = None
    if args.base_version is not None:
        version_matches = [item for item in results if item["version"] == args.base_version]
        if args.name:
            version_matches = [item for item in version_matches if item["name"] == args.name]
        if len(version_matches) != 1:
            parser.error("--base-version must identify exactly one draft; add --name")
        selected = version_matches[0]
    margin = results[0]["score"] - results[1]["score"] if len(results) > 1 else 1.0
    ambiguous = not args.base_version and (results[0]["score"] < 0.25 or margin < 0.015)
    report = {
        "status": "base_selection_required" if ambiguous else "matched",
        "selected_base": selected or (None if ambiguous else results[0]),
        "ranked_candidates": results,
        "top_score_margin": round(margin, 4),
        "method": "Arabic-normalized character trigram containment; this detects likely bases, not semantic equivalence.",
        "limitations": [
            "Word-to-Markdown conversion and word-order changes can make the base ambiguous.",
            "Review the aligned passages manually; this report is not a trusted correction log.",
        ],
        "corrections": [
            {"kind": "review", "before": sentence["before"], "after": sentence["after"],
             "accepted": None, "draft_name": candidate["name"], "draft_version": candidate["version"]}
            for candidate in ([selected] if selected else results[:1])
            for paragraph in candidate["paragraphs"]
            for sentence in paragraph.get("sentence_changes", [])
            if sentence["operation"] in ("modified", "added", "deleted")
        ],
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        pathlib.Path(args.out).write_text(serialized, encoding="utf-8")
    print(serialized, end="")
    if args.save_draft:
        if ambiguous:
            print("لم يُحفظ التقرير: اختر نسخة الأساس صراحةً باستخدام --base-version.", file=sys.stderr)
            return 1
        output = pathlib.Path(args.out) if args.out else pathlib.Path(args.edited).with_suffix(".corrections-draft.json")
        if not args.out:
            output.write_text(serialized, encoding="utf-8")
        command = [
            sys.executable, str(pathlib.Path(__file__).with_name("passport.py")),
            "--dir", args.passport, "draft", "save", "corrections-log",
            "--file", str(output), "--note", "Unreviewed user-edits comparison; do not activate without approval.",
        ]
        result = subprocess.run(command, check=False)
        if result.returncode:
            return result.returncode
    return 1 if ambiguous else 0


if __name__ == "__main__":
    raise SystemExit(main())
