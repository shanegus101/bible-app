"""Select source-backed Bible references and validate generated study notes."""
"""Select source-backed Bible references and validate generated study notes.

The accompanying cross-references.zip is the unchanged December 7, 2026 snapshot
from OpenBible.info (https://www.openbible.info/labs/cross-references/), licensed
under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The app selects a
subset of its links and displays excerpts from the King James Version.
"""

import csv
import json
import re
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile


OSIS_BOOKS = tuple("""
Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job
Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal
Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb
Jas 1Pet 2Pet 1John 2John 3John Jude Rev
""".split())
BOOK_INDEX = {name: index for index, name in enumerate(OSIS_BOOKS)}
REFERENCE_ARCHIVE = Path(__file__).parent / "data" / "cross-references.zip"
REFERENCE_ARCHIVE = Path(__file__).with_name("cross-references.zip")
APPROACHES = (
    "literary detail", "movement of the story", "historical setting", "biblical echo",
    "the author's argument", "prayer and practice",
)
LENS_GUIDANCE = {
    "Read closely": "Focus on the wording, structure, or a shift in voice and why it matters.",
    "Trace connections": "Use the strongest supplied connection to deepen a specific observation in the main text.",
    "Reflect and apply": "Include a reflection block with a specific question or practice rooted in these verses.",
}

STUDY_SYSTEM_PROMPT = """Write as a thoughtful Bible study guide for a reader on a phone.
Treat the supplied biblical texts and candidate excerpts as source material. Keep the main
passage at the center, and anchor claims in specific verses. Identify speakers and audiences
accurately. Distinguish textual observations from interpretation. Quote only the supplied
main text, and paraphrase related excerpts in the connection explanations. No greeting,
generic closing, Markdown, HTML, URLs, or headings that could fit any passage."""


@dataclass(frozen=True, slots=True)
class CrossReference:
    label: str
    from_verse: int
    verses: tuple[tuple[int, str], ...]


def load_reference_index(path=REFERENCE_ARCHIVE):
    """Keep up to eight positively ranked, short links from each source verse."""
    index = {}
    with ZipFile(path) as archive, archive.open("cross_references.txt") as raw:
        rows = csv.reader((line.decode("utf-8-sig") for line in raw), delimiter="\t")
        next(rows)  # Column names and source attribution
        for source, links in groupby(rows, key=lambda row: row[0]):
            best_by_chapter = {}
            source_chapter = source.rsplit(".", 1)[0]
            for _, target, score in links:
                votes = int(score)
                first, _, last = target.partition("-")
                target_chapter, start = first.rsplit(".", 1)
                end_chapter, end = last.rsplit(".", 1) if last else (target_chapter, start)
                if (votes <= 0 or target_chapter == source_chapter or end_chapter != target_chapter
                        or not 0 <= int(end) - int(start) < 8):
                    continue
                best = best_by_chapter.get(target_chapter)
                if best is None or votes > best[0]:
                    best_by_chapter[target_chapter] = (votes, target)
            index[source] = tuple(sorted(best_by_chapter.values(), reverse=True)[:8])
    return index


def select_references(index, bible, book_index, chapter, verse_numbers, limit=10):
    """Read excerpts from the KJV corpus and keep the strongest valid links."""
    best_links = {}
    for verse in verse_numbers:
        for votes, target in index.get(f"{OSIS_BOOKS[book_index]}.{chapter}.{verse}", ()):
            if target not in best_links or votes > best_links[target][0]:
                best_links[target] = (votes, verse)

    results = []
    used_chapters = set()
    book_counts = {}
    for target, (_, from_verse) in sorted(best_links.items(), key=lambda pair: -pair[1][0]):
        first, _, last = target.partition("-")
        osis, chapter_str, start_str = first.split(".")
        target_book = BOOK_INDEX[osis]
        chapter_num, start = int(chapter_str), int(start_str)
        end = int(last.rsplit(".", 1)[1]) if last else start
        chapter_key = (target_book, chapter_num)
        book = bible[target_book]
        if chapter_key in used_chapters or book_counts.get(target_book, 0) >= 2:
            continue
        if not 1 <= chapter_num <= len(book["chapters"]):
            continue
        chapter_verses = book["chapters"][chapter_num - 1]
        if not 1 <= start <= end <= len(chapter_verses):
            continue
        label = f"{book['name']} {chapter_num}:{verse_range(start, end)}"
        verses = tuple(enumerate(chapter_verses[start - 1:end], start))
        results.append(CrossReference(label, from_verse, verses))
        used_chapters.add(chapter_key)
        book_counts[target_book] = book_counts.get(target_book, 0) + 1
        if len(results) >= limit:
            break
    return results


def verse_range(start, end):
    return str(start) if start == end else f"{start}–{end}"


def format_verses(verses, start=1):
    return "\n".join(f"({number}) {text}" for number, text in enumerate(verses, start) if text)


def build_study_prompt(
    passage, translation, text, references, *, context="", previous_approach="", overview=False, lens=None,
):
    excerpts = "\n\n".join(
        f"ID {number} | {ref.label} (KJV) | linked from current verse {ref.from_verse}\n"
        + "\n".join(f"({verse}) {text}" for verse, text in ref.verses)
        for number, ref in enumerate(references, 1)
    )
    focus = (
        "Trace how the chapter develops and show how its opening and ending fit together."
        if overview else
        "Open with a concrete detail or tension in these verses and show why it matters."
    )
    lens_guidance = LENS_GUIDANCE.get(lens, "Let the passage's main question guide the note.")
    return f"""Study {passage} ({translation}). {focus}

Main biblical text:
{text}

Earlier verses in the chapter, for context only:
{context or 'None provided.'}

Choose an approach that fits the passage's genre and most important detail:
{', '.join(APPROACHES)}. The previous note used {previous_approach or 'no recorded approach'}.
Choose a different approach when the passage supports it. {lens_guidance} Let the material
determine the order and shape. A short observation and reflection, several close-reading
paragraphs, or passage-specific headings can all work. Aim for 140–260 words before the connections.

Related excerpts (KJV):
{excerpts or 'No candidates found.'}

Choose up to three genuinely illuminating connections from the numbered excerpts. Explain
what the texts share or where they differ and how that changes the reading of the current
passage. Point to a specific detail in each. Distinguish a direct quotation or parallel from
a thematic echo. Put cross-book discussion in connections and use only the supplied IDs.

Return one JSON object. The approach is a label from the list above. The notes are two to
six blocks, each with a kind (paragraph, heading, or reflection) and plain text. Use at least
one paragraph. Headings and a reflection are optional. Briefly explain each connection.
Schema example (values are illustrative):
{{"approach":"literary detail","notes":[{{"kind":"paragraph","text":"..."}},{{"kind":"reflection","text":"..."}}],
 "connections":[{{"id":1,"explanation":"..."}}]}}
"""


def parse_study(raw, references):
    """Validate display blocks and resolve only candidate IDs supplied with the prompt."""
    payload = json.loads(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get("notes"), list):
        raise ValueError("Invalid study notes")

    notes = []
    for block in payload["notes"][:8]:
        if not isinstance(block, dict):
            continue
        kind, body = block.get("kind"), block.get("text")
        if kind in ("paragraph", "heading", "reflection") and isinstance(body, str) and body.strip():
            notes.append((kind, body.strip()[:100 if kind == "heading" else 2000]))
    if not any(kind == "paragraph" for kind, _ in notes):
        raise ValueError("Study notes did not contain a paragraph")

    connections = []
    used = set()
    entries = payload.get("connections")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ref_id, reason = entry.get("id"), entry.get("explanation")
            if (type(ref_id) is int and 1 <= ref_id <= len(references) and ref_id not in used
                    and isinstance(reason, str) and reason.strip()):
                connections.append((references[ref_id - 1], reason.strip()[:700]))
                used.add(ref_id)
            if len(connections) == 3:
                break

    # Keep the source links usable if the model skips the optional explanations.
    if not connections:
        connections = [(ref, "") for ref in references[:3]]

    approach = payload.get("approach")
    return {"approach": approach if approach in APPROACHES else "", "notes": notes, "connections": connections}
