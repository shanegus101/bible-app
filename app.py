from contextlib import contextmanager
from html import escape, unescape
import json
import os
import re
import time
from zipfile import BadZipFile

import requests
import streamlit as st
from groq import APIConnectionError, APIStatusError, Groq

from study_notes import (
    STUDY_SYSTEM_PROMPT,
    build_study_prompt,
    format_verses,
    load_reference_index,
    parse_study,
    select_references,
    verse_range,
)

# --- PAGE SETUP ---
st.set_page_config(page_title="Heirloom Bible Study", page_icon="📜", layout="centered")

# --- CUSTOM VINTAGE / HEIRLOOM CSS ---
st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,400&family=Inter:wght@400;500;600&display=swap');

#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}

.stApp {
    background-color: #FAF6F0;
    color: #2C221E;
    font-family: 'Inter', sans-serif;
}

h1, h2, h3, h4 {
    font-family: 'Cormorant Garamond', Georgia, serif !important;
    color: #2C221E !important;
    font-weight: 700 !important;
    letter-spacing: -0.01em;
    margin-top: 0.6rem !important;
}

:where(.stMarkdown, .vintage-card, .insight-card, .crossref-reading) :is(p, li) {
    font-family: 'Inter', sans-serif;
    color: #3D3228;
    line-height: 1.68;
    font-size: 0.97rem;
}

:where(.stMarkdown, .vintage-card, .insight-card) strong {
    color: #231A14;
    font-weight: 600;
}

/* Use the same parchment palette for current and legacy Streamlit selectboxes. */
:root {
    --heirloom-select-paper: #FFF9EF;
    --heirloom-select-ink: #2C221E;
    --heirloom-select-hover: #F2DCC1;
    --heirloom-select-selected: #E8CEAD;
    --heirloom-select-border: #94765A;
}

/* Field labels render in their own Markdown element above the selectbox. */
[data-testid="stSelectbox"] [data-testid="stWidgetLabel"],
[data-testid="stSelectbox"] [data-testid="stWidgetLabel"] :is(p, span) {
    color: var(--heirloom-select-ink) !important;
}

[data-testid="stSelectbox"] :is([role="group"], .react-aria-Group),
[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    color-scheme: light;
    min-height: 44px;
    background-color: var(--heirloom-select-paper) !important;
    border-color: var(--heirloom-select-border) !important;
}

[data-testid="stSelectbox"] :is([role="group"], .react-aria-Group):focus-within,
[data-testid="stSelectbox"] [data-baseweb="select"]:focus-within > div {
    outline: 2px solid #7E5835;
    outline-offset: 1px;
}

[data-testid="stSelectbox"] :is(input, svg),
[data-testid="stSelectbox"] [data-baseweb="select"] :is(div, span) {
    color: var(--heirloom-select-ink) !important;
}

[data-testid="stSelectbox"] input {
    background-color: transparent;
    caret-color: var(--heirloom-select-ink);
}

[data-testid="stSelectboxVirtualDropdown"],
[data-testid="stSelectboxVirtualDropdown"] [role="listbox"],
[data-baseweb="popover"] [role="listbox"],
[data-baseweb="popover"]:has([role="listbox"]) {
    color-scheme: light;
    background-color: var(--heirloom-select-paper) !important;
    color: var(--heirloom-select-ink) !important;
}

:is([data-testid="stSelectboxVirtualDropdown"], [data-baseweb="popover"] [role="listbox"])
    :is([role="option"], li) {
    background-color: var(--heirloom-select-paper) !important;
    color: var(--heirloom-select-ink) !important;
}

:is([data-testid="stSelectboxVirtualDropdown"], [data-baseweb="popover"] [role="listbox"])
    :is([role="option"], li) :is(div, span, p) {
    color: var(--heirloom-select-ink) !important;
}

:is([data-testid="stSelectboxVirtualDropdown"], [data-baseweb="popover"] [role="listbox"])
    :is([role="option"], li):is([aria-selected="true"], [data-selected="true"]) {
    background-color: var(--heirloom-select-selected) !important;
}

:is([data-testid="stSelectboxVirtualDropdown"], [data-baseweb="popover"] [role="listbox"])
    :is([role="option"], li):is(:hover, :focus-visible, [data-focused="true"], [data-hovered="true"]) {
    background-color: var(--heirloom-select-hover) !important;
}

/* Preserve wrapping in the legacy menu on narrow screens. */
div[data-baseweb="popover"] li,
ul[data-testid="stSelectboxVirtualDropdown"] li,
ul[data-testid="stSelectboxVirtualDropdown"] li div,
ul[data-testid="stSelectboxVirtualDropdown"] li span {
    white-space: normal !important;
    overflow-wrap: anywhere !important;
    text-overflow: unset !important;
    line-height: 1.35 !important;
    height: auto !important;
    font-size: 0.92rem !important;
}

.vintage-card {
    background: linear-gradient(135deg, #FBF6E9 0%, #F5DEC0 55%, #F2CFAA 100%);
    border-radius: 22px;
    padding: 30px 26px;
    margin: 22px 0 14px 0;
    border: 1px solid #E6D2B5;
    box-shadow: 0 8px 24px rgba(139, 98, 59, 0.08);
}

.vintage-label {
    font-family: 'Inter', sans-serif;
    font-size: 0.72rem;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #73583F;
    margin-bottom: 6px;
    font-weight: 600;
}

.vintage-subheader {
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: 1.65rem;
    font-weight: 700;
    color: #2C221E;
    margin-top: 0;
    margin-bottom: 16px;
    border-bottom: 1px solid rgba(140, 115, 91, 0.25);
    padding-bottom: 8px;
}

.vintage-verse-text {
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: 1.45rem;
    line-height: 1.55;
    color: #2C221E;
    margin-bottom: 18px;
    font-weight: 500;
}

.vintage-verse-num {
    font-size: 0.85rem;
    color: #785637;
    vertical-align: super;
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    margin-right: 4px;
}

.vintage-ref {
    font-family: 'Inter', sans-serif;
    font-size: 0.75rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #73583F;
    font-weight: 600;
}

.insight-card {
    background-color: #FFFDF9;
    border-radius: 18px;
    padding: 26px 26px;
    margin-bottom: 30px;
    border: 1px solid #EFE6D8;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.03);
}

.insight-card h3 {
    font-size: 1.52rem;
    line-height: 1.2;
    margin-bottom: 0.4rem;
}

.insight-card p:last-child { margin-bottom: 0; }

.chapter-complete {
    text-align: center;
    margin: 1.5rem 0 0.75rem;
    font: italic 700 1.55rem 'Cormorant Garamond', Georgia, serif;
    color: #6E4B2A;
}

[data-testid="stProgress"] [role="progressbar"] > div > div {
    background: linear-gradient(90deg, #9B754C, #B78952);
}

.study-reflection {
    border-left: 2px solid #BA915F;
    padding-left: 0.9rem;
    margin: 1rem 0 0;
    font-style: italic;
}

.study-lens-description {
    color: #73583F;
    font-size: 0.9rem;
    line-height: 1.5;
    margin: 0;
}

.crossref-reading {
    margin: 0.75rem 0 0;
    padding-left: 0.9rem;
    border-left: 1px solid #D8B891;
}

.crossref-reading p {
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: 1.2rem;
    line-height: 1.4;
    margin-bottom: 0.35rem;
}

.study-wait {
    position: relative;
    overflow: hidden;
    display: flex;
    align-items: center;
    gap: 1.05rem;
    padding: 1rem 1.15rem;
    border: 1px solid #E6D2B5;
    border-radius: 18px;
    background: linear-gradient(117deg, #FFFDF8, #F6E8D6);
    box-shadow: 0 4px 20px #6E4B2A14;
    animation: study-arrive 240ms ease-out both;
}

.study-wait::after {
    content: '';
    position: absolute;
    inset: auto 0 0;
    height: 2px;
    background: linear-gradient(90deg, transparent, #C89C61, transparent);
    animation: study-sweep 2.7s ease-in-out infinite;
}

.study-wait .study-wait-label {
    margin: 0;
    font-family: 'Cormorant Garamond', Georgia, serif;
    font-size: 1.4rem;
    font-weight: 700;
    line-height: 1.13;
}

.study-book {
    position: relative;
    flex: 0 0 3.5rem;
    height: 3rem;
    display: grid;
    grid-template-columns: 1fr 1fr;
    align-items: center;
    perspective: 100px;
}

.study-leaf {
    display: block;
    height: 2.1rem;
    border: 1px solid #9D7147;
    background: repeating-linear-gradient(#FFF8EC 0 4px, #DBC09F 4px 5px, #FFF8EC 5px 7px);
    box-shadow: inset 0 0 0 4px #FFF8EC, 0 2px 0 #B78A56;
}

.study-leaf:first-child { border-radius: 5px 1px 1px 5px; transform: skewY(7deg); }
.study-leaf:nth-child(2) { border-radius: 1px 5px 5px 1px; transform: skewY(-7deg); }

.study-leaf:last-child {
    position: absolute;
    inset: 0.45rem auto auto 50%;
    width: 50%;
    border-radius: 1px 5px 5px 1px;
    transform-origin: left center;
    animation: study-turn 1.9s ease-in-out infinite;
}

@keyframes study-arrive {
    from { opacity: 0; transform: translateY(5px); }
    to { opacity: 1; transform: translateY(0); }
}

@keyframes study-turn {
    0% { opacity: 0; transform: skewY(-7deg) rotateY(0deg); }
    12% { opacity: 1; }
    48% { opacity: 1; transform: rotateY(-95deg); }
    78% { opacity: 0; transform: skewY(-7deg) rotateY(-177deg); }
    100% { opacity: 0; transform: rotateY(-177deg); }
}

@keyframes study-sweep {
    from { transform: translateX(-100%); }
    to { transform: translateX(100%); }
}

@media (prefers-reduced-motion: reduce) {
    .study-wait { animation: none; }
    .study-leaf:last-child, .study-wait::after { display: none; }
}

@media (max-width: 520px) {
    .vintage-card, .insight-card { padding: 20px 17px; }
    .study-wait { gap: 0.8rem; padding: 0.85rem; }
    .study-wait .study-wait-label { font-size: 1.22rem; }
}

.stButton button {
    background: linear-gradient(135deg, #8C6239 0%, #6E4B2A 100%) !important;
    color: #FAF6F0 !important;
    border: none !important;
    border-radius: 14px !important;
    padding: 14px 24px !important;
    font-family: 'Cormorant Garamond', Georgia, serif !important;
    font-size: 1.25rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.03em !important;
    box-shadow: 0 4px 12px rgba(110, 75, 42, 0.2) !important;
}

.stButton button :is(div, p, span, strong) {
    color: inherit !important;
    font: inherit !important;
}

.st-key-open_scripture button {
    background: #633D22 !important;
    color: #FFF9EF !important;
    min-height: 48px;
}

.st-key-open_scripture button:hover {
    background: #52311C !important;
}

.st-key-open_scripture button:focus-visible {
    outline: 2px solid #795232;
    outline-offset: 3px;
}

div[data-testid="stExpander"] {
    background-color: #FFFDF9;
    border-radius: 14px;
}

[data-testid="stExpander"] > details {
    border-color: #E6D7C3 !important;
    border-radius: inherit;
}

[data-testid="stExpander"] details > summary {
    background-color: #F4E4CF !important;
    color: var(--heirloom-select-ink) !important;
}

[data-testid="stExpander"] details > summary :is(div, p, span, svg, strong) {
    color: inherit !important;
}

[data-testid="stExpander"] details > summary:hover {
    background-color: var(--heirloom-select-hover) !important;
}

[data-testid="stExpander"] details > summary:focus-visible {
    outline: 2px solid #795232;
    outline-offset: -2px;
}
</style>
""")


@contextmanager
def study_loading(label):
    slot = st.empty()
    slot.html(f"""
    <div class="study-wait" role="status" aria-atomic="true">
        <span class="study-book" aria-hidden="true">
            <span class="study-leaf"></span><span class="study-leaf"></span><span class="study-leaf"></span>
        </span>
        <p class="study-wait-label">{escape(label)}</p>
    </div>
    """)
    try:
        yield
    finally:
        slot.empty()


# --- APP HEADER ---
st.html("""
<div style="text-align: center; padding-top: 10px;">
    <div class="vintage-label" style="margin-bottom: 4px;">Heirloom Edition</div>
    <h1 style="font-size: 2.5rem; padding-top: 0;">Scripture &amp; Study</h1>
</div>
""")

# --- LOAD BIBLE STRUCTURE & NASB/ESV TEXT ENGINE ---
BIBLE_STRUCTURE_FILE = "bible_structure_kjv.json"
SECTIONS_CACHE_FILE = "sections_cache_v5.json"
LAST_STATE_FILE = "last_reading_spot.json"
TRANSLATION_OPTIONS = ["NASB", "ESV", "BSB", "KJV"]
STUDY_LENSES = {
    "Let the passage lead": "Follow what stands out in these verses, such as a main idea or a turning point.",
    "Read closely": "Look at key words, repeated phrases, and shifts in voice to see how the passage makes its point.",
    "Trace connections": "See how a related Bible passage can shed light on a specific detail in these verses.",
    "Reflect and apply": "Consider a question or a concrete practice drawn from these verses.",
}

@st.cache_data(show_spinner=False)
def load_bible_structure():
    if not os.path.exists(BIBLE_STRUCTURE_FILE):
        url = "https://raw.githubusercontent.com/thiagobodruk/bible/master/json/en_kjv.json"
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        data = json.loads(response.content.decode('utf-8-sig'))
        with open(BIBLE_STRUCTURE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    else:
        with open(BIBLE_STRUCTURE_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    return data

def load_json_cache(filepath):
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}

def save_json_cache(filepath, cache_dict):
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(cache_dict, f)
    except Exception:
        pass

def clean_verse_text(raw_text):
    text = re.sub(r'<S>\d+</S>', '', raw_text)
    text = re.sub(r'<sup\b[^>]*>.*?</sup>', '', text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r'<[^<>]*>', '', text)
    return " ".join(unescape(text).split())


try:
    bible_data = load_bible_structure()
except (OSError, ValueError, requests.RequestException):
    st.error("The Bible text is temporarily unavailable. Reload the page to try again.")
    st.stop()
book_names = [book["name"] for book in bible_data]


@st.cache_data(show_spinner=False, ttl=300, max_entries=256)
def fetch_translation(translation, book_number, chapter):
    """Use the provider's verse numbers even when the edition skips one."""
    try:
        url = f"https://bolls.life/get-text/{translation}/{book_number}/{chapter}/"
        response = requests.get(url, timeout=(3, 6), allow_redirects=False)
        if response.status_code != 200:
            return None
        data = response.json()
    except (requests.RequestException, ValueError):
        return None

    if not isinstance(data, list) or not 1 <= len(data) <= 200:
        return None
    numbered = {}
    for item in data:
        if not isinstance(item, dict):
            return None
        number, raw_text = item.get("verse"), item.get("text")
        if (type(number) is not int or not 1 <= number <= 200 or number in numbered
                or not isinstance(raw_text, str) or len(raw_text) > 4000):
            return None
        numbered[number] = clean_verse_text(raw_text)
    if any(numbered.values()):
        return tuple(numbered.get(number, "") for number in range(1, max(numbered) + 1))
    return None


def get_chapter_verses(book, chapter, translation):
    book_index = book_names.index(book)
    if translation != "KJV":
        verses = fetch_translation(translation, book_index + 1, chapter)
        if verses:
            return verses, translation
    kjv = bible_data[book_index]["chapters"][chapter - 1]
    return tuple(clean_verse_text(text) for text in kjv), "KJV"


# --- API KEY HANDLING ---
api_keys = []
try:
    for secret_name in ["shanesapi", "shanesapi2", "backup_api"]:
        val = st.secrets.get(secret_name)
        if isinstance(val, str) and val.strip():
            api_keys.append(val.strip())
except FileNotFoundError:
    pass

if not api_keys and st.session_state.get("user_api_key"):
    api_keys.append(st.session_state.get("user_api_key"))

has_api_key = len(api_keys) > 0

# --- INITIALIZE SESSION STATE & PERSISTENT MEMORY ---
if "sections_cache" not in st.session_state:
    st.session_state.sections_cache = load_json_cache(SECTIONS_CACHE_FILE)
if "best_model" not in st.session_state:
    st.session_state.best_model = None

saved_spot = load_json_cache(LAST_STATE_FILE)
query_book = st.query_params.get("book", None)
query_chapter = st.query_params.get("chapter", None)
query_trans = st.query_params.get("trans", None)

if st.session_state.get("translation") not in TRANSLATION_OPTIONS:
    saved_translation = saved_spot.get("trans", "NASB")
    st.session_state.translation = query_trans if query_trans in TRANSLATION_OPTIONS else (
        saved_translation if saved_translation in TRANSLATION_OPTIONS else "NASB"
    )

if "study_started" not in st.session_state:
    if query_book in book_names and query_chapter and re.fullmatch(r"[0-9]{1,3}", query_chapter):
        b_obj = next(b for b in bible_data if b['name'] == query_book)
        c_num = max(1, min(int(query_chapter), len(b_obj['chapters'])))
        st.session_state.selected_book_name = query_book
        st.session_state.selected_chapter_num = c_num
        st.session_state.study_started = True
    elif saved_spot.get("book") in book_names and type(saved_spot.get("chapter")) is int:
        st.session_state.selected_book_name = saved_spot["book"]
        st.session_state.selected_chapter_num = max(1, saved_spot["chapter"])
        st.session_state.study_started = False  # Pre-fills their last book/chapter on the Welcome Card
    else:
        st.session_state.selected_book_name = "Matthew"
        st.session_state.selected_chapter_num = 1
        st.session_state.study_started = False

if "current_chunk" not in st.session_state:
    st.session_state.current_chunk = 0
if "history" not in st.session_state or any("start" not in item for item in st.session_state.history):
    st.session_state.history = []
    st.session_state.current_chunk = 0
if not isinstance(st.session_state.get("chapter_summary"), dict):
    st.session_state.chapter_summary = None
if "prayer_generated" not in st.session_state:
    st.session_state.prayer_generated = False

def save_reading_progress(book, chapter, start_section_idx=0, translation="NASB", *, chapter_text=None):
    st.session_state.selected_book_name = book
    st.session_state.selected_chapter_num = chapter
    st.session_state.translation = translation
    st.session_state.current_chunk = start_section_idx
    st.session_state.history = []
    st.session_state.chapter_summary = None
    st.session_state.prayer_generated = False
    st.session_state.summary_failed = False
    if chapter_text is None:
        st.session_state.pop("active_chapter_text", None)
    else:
        st.session_state.active_chapter_text = chapter_text
    st.session_state.study_started = True
    st.query_params["book"] = book
    st.query_params["chapter"] = str(chapter)
    st.query_params["trans"] = translation
    save_json_cache(LAST_STATE_FILE, {"book": book, "chapter": chapter, "trans": translation})

# --- AUTO-SELECT & LOCK IN THE #1 FLAGSHIP MODEL ON YOUR GROQ ACCOUNT ---
def get_single_best_model(client):
    """Finds the single best flagship instruct model active on your Groq account and locks it in."""
    if st.session_state.best_model:
        return st.session_state.best_model

    try:
        live_ids = [m.id for m in client.models.list().data]
    except (APIConnectionError, APIStatusError):
        live_ids = []

    # Ranked from highest-capability non-thinking instruct models down
    flagship_ranking = [
        "meta-llama/llama-4-maverick-17b-128e-instruct",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "moonshotai/kimi-k2-instruct-0905",
        "moonshotai/kimi-k2-instruct",
        "llama-3.3-70b-versatile",
        "llama-3.1-70b-versatile",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
        "llama-3.1-8b-instant"
    ]

    for candidate in flagship_ranking:
        if candidate in live_ids:
            st.session_state.best_model = candidate
            return candidate

    # If Groq renamed models, pick the largest active Llama/Kimi/GPT instruct model
    chat_models = [
        m for m in live_ids
        if not any(x in m.lower() for x in ["whisper", "orpheus", "tts", "guard", "embed", "playai", "vision"])
    ]
    for m in chat_models:
        if any(k in m.lower() for k in ["maverick", "70b", "120b", "kimi", "scout", "llama"]):
            st.session_state.best_model = m
            return m

    if chat_models:
        st.session_state.best_model = chat_models[0]
        return chat_models[0]

    return "llama-3.3-70b-versatile"


class StudyUnavailable(Exception):
    """The study provider did not return a usable response."""


def strip_hidden_tags(text):
    clean = re.sub(r"<(think|verify)\b[^>]*>.*?(?:</\1\s*>|\Z)", "", text, flags=re.DOTALL | re.IGNORECASE)
    clean = re.sub(r"^\x60{3}(?:markdown|json)?\s*|\s*\x60{3}$", "", clean.strip(), flags=re.IGNORECASE)
    return clean.strip()


def call_groq_safely(prompt, system_prompt, temperature=0.3):
    for key in api_keys:
        with Groq(api_key=key, timeout=18, max_retries=0) as client:
            for attempt in range(2):
                model = get_single_best_model(client)
                try:
                    result = client.chat.completions.create(
                        model=model,
                        temperature=temperature,
                        max_completion_tokens=4096,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                    )
                except APIConnectionError:
                    break
                except APIStatusError as error:
                    if error.status_code == 404:
                        st.session_state.best_model = None
                        continue
                    if error.status_code in (429, 502, 503):
                        if not attempt and len(api_keys) == 1:
                            time.sleep(0.8)
                            continue
                    break

                if result.choices:
                    choice = result.choices[0]
                    body = strip_hidden_tags(choice.message.content or "")
                    if body and choice.finish_reason != "length":
                        return body
    raise StudyUnavailable


# --- THEMATIC PASSAGE BREAKS ---
def enforce_max_chunk_size(sections, max_verses=18):
    final_sections = []
    for sec in sections:
        start = sec["start"]
        end = sec["end"]
        title = sec["title"]
        length = end - start + 1
        if length <= max_verses:
            final_sections.append(sec)
        else:
            num_parts = (length + max_verses - 1) // max_verses
            part_size = (length + num_parts - 1) // num_parts
            for p in range(num_parts):
                p_start = start + p * part_size
                p_end = min(start + (p + 1) * part_size - 1, end)
                if p_start <= p_end:
                    final_sections.append({
                        "title": f"{title} ({p + 1})",
                        "start": p_start,
                        "end": p_end
                    })
    return final_sections

def validate_chapter_sections(sections, verse_count):
    if not isinstance(sections, list) or not sections:
        return False
    expected_start = 1
    for section in sections:
        if not isinstance(section, dict):
            return False
        start, end, title = section.get("start"), section.get("end"), section.get("title")
        if (type(start) is not int or type(end) is not int or not start == expected_start <= end <= verse_count
                or not isinstance(title, str) or not 1 <= len(title.strip()) <= 100
                or re.match(r"^Verses\s+\d+", title.strip(), re.IGNORECASE)):
            return False
        expected_start = end + 1
    return expected_start == verse_count + 1


def get_chapter_sections(book, chapter, verses):
    cache_key = f"{book}_{chapter}"
    verse_count = len(verses)
    cached = st.session_state.sections_cache.get(cache_key)
    if validate_chapter_sections(cached, verse_count):
        return enforce_max_chunk_size(cached)

    prompt = f"""Divide {book} {chapter} into short, natural thematic sections.
Cover verse numbers 1-{verse_count} in order. Leave no overlaps or gaps, even if
the translation omits a verse number. Prefer 4-16 verses per section, but follow
the passage's shifts in speaker, scene, or theme. Give each section a short,
specific title. Return a JSON array only, e.g. [{{"title":"A Shared Meal","start":1,"end":6}}].

{format_verses(verses)}
"""
    with study_loading(f"Finding the reading sections in {book} {chapter}"):
        for attempt in range(2):
            try:
                result = call_groq_safely(
                    prompt, "Read biblical passages and return a JSON array of thematic sections.",
                    temperature=0.15 + attempt * 0.15,
                )
            except StudyUnavailable:
                break
            try:
                sections = json.loads(result)
            except ValueError:
                continue
            if validate_chapter_sections(sections, verse_count):
                validated = enforce_max_chunk_size(sections)
                st.session_state.sections_cache[cache_key] = validated
                save_json_cache(SECTIONS_CACHE_FILE, st.session_state.sections_cache)
                return validated

    st.error("The reading sections could not be prepared. Try again in a moment.")
    st.button("Retry reading sections", key=f"retry_sections_{cache_key}")
    st.stop()


def format_dropdown_label(sec):
    return f"v. {verse_range(sec['start'], sec['end'])} \u00b7 {sec['title']}"


@st.cache_resource(show_spinner=False)
def get_reference_index():
    try:
        return load_reference_index()
    except (OSError, BadZipFile, ValueError):
        return {}


def get_study(book, chapter, verses, translation, start, end, *, lens=None, previous_approach="", overview=False):
    numbers = (number for number in range(start, end + 1) if verses[number - 1])
    references = select_references(get_reference_index(), bible_data, book_names.index(book), chapter, numbers)
    passage = f"{book} {chapter}" if overview else f"{book} {chapter}:{verse_range(start, end)}"
    context_start = max(1, start - 8)
    prompt = build_study_prompt(
        passage, translation, format_verses(verses[start - 1:end], start), references,
        context=format_verses(verses[context_start - 1:start - 1], context_start),
        previous_approach=previous_approach, overview=overview, lens=lens,
    )
    for attempt in range(2):
        result = call_groq_safely(prompt, STUDY_SYSTEM_PROMPT, temperature=0.55 if not attempt else 0.35)
        try:
            return parse_study(result, references)
        except ValueError:
            prompt += "\nReturn valid JSON with at least one plain-text paragraph in notes."
    raise StudyUnavailable


def get_prayer_and_application(book, chapter, verses, translation):
    return call_groq_safely(
        f"""Write a short devotional response to {book} {chapter} ({translation}).
        Choose one specific moment or verse. Offer one concrete practice for the coming week,
        then close with a short, first-person prayer that grows out of that moment.
        Use plain text paragraphs without headings or a preamble.

        {format_verses(verses)}""",
        STUDY_SYSTEM_PROMPT, temperature=0.5,
    )


def render_scripture(item, book, chapter, translation, verses):
    start, end = item["start"], item["end"]
    st.html(f"""
    <article class="vintage-card">
        <div class="vintage-label">Scripture \u00b7 {escape(translation)}</div>
        <h2 class="vintage-subheader">{escape(item['title'])}</h2>
        <p class="vintage-verse-text">{verse_html(enumerate(verses[start - 1:end], start))}</p>
        <div class="vintage-ref">{escape(book)} {chapter}:{verse_range(start, end)}</div>
    </article>
    """)


def verse_html(verses):
    return " ".join(
        f'<sup class="vintage-verse-num">{number}</sup> {escape(clean_verse_text(text))}'
        for number, text in verses if text
    )


def render_study(study, current_passage, label="Study notes"):
    tags = {"paragraph": "p", "heading": "h3", "reflection": "p"}
    blocks = []
    for kind, body in study["notes"]:
        tag = tags[kind]
        style = ' class="study-reflection"' if kind == "reflection" else ""
        blocks.append(f"<{tag}{style}>{escape(body)}</{tag}>")
    st.html(f'<section class="insight-card"><div class="vintage-label">{label}</div>{"".join(blocks)}</section>')

    if study["connections"]:
        st.markdown("#### Read alongside")
        for ref, explanation in study["connections"]:
            with st.expander(ref.label):
                reason = f"<p>{escape(explanation)}</p>" if explanation else ""
                st.html(f"""
                <div class="vintage-label">From {escape(current_passage)}:{ref.from_verse}</div>
                {reason}
                <blockquote class="crossref-reading"><p>{verse_html(ref.verses)}</p>
                <div class="vintage-ref">{escape(ref.label)} \u00b7 KJV</div></blockquote>
                """)


def begin_section(section, lens):
    st.session_state.history.append({**section, "lens": lens, "pending": True, "study": None})
    st.session_state.current_chunk += 1


# --- VIEW 1: WELCOME / LANDING SCREEN ---
if not st.session_state.study_started:
    st.markdown("""
    <div class="vintage-card" style="text-align: center;">
        <div class="vintage-label">WELCOME TO YOUR DEVOTIONAL</div>
        <h2 style="margin-top: 4px; margin-bottom: 10px;">Select Your Reading Place</h2>
        <p style="margin-bottom: 0;">Choose your translation, Book, and Chapter below. Your place will be automatically remembered as you read.</p>
    </div>
    """, unsafe_allow_html=True)

    if not has_api_key:
        input_key = st.text_input("Enter Groq API Key to Begin:", type="password", max_chars=300)
        if input_key.strip():
            st.session_state.user_api_key = input_key.strip()
            st.rerun()
        st.stop()

    t_idx = TRANSLATION_OPTIONS.index(st.session_state.translation)
    chosen_trans = st.selectbox("Translation", TRANSLATION_OPTIONS, index=t_idx)

    default_book_idx = book_names.index(st.session_state.selected_book_name) if st.session_state.selected_book_name in book_names else 39
    chosen_book_name = st.selectbox("Book", book_names, index=default_book_idx)
    chosen_book_obj = next(b for b in bible_data if b['name'] == chosen_book_name)
    num_chaps = len(chosen_book_obj['chapters'])
    
    default_chap_idx = min(st.session_state.selected_chapter_num - 1, num_chaps - 1)
    chosen_chap_num = st.selectbox("Chapter", range(1, num_chaps + 1), index=max(0, default_chap_idx))

    chap_verses, preview_translation = get_chapter_verses(chosen_book_name, chosen_chap_num, chosen_trans)
    if preview_translation != chosen_trans:
        st.caption(f"{chosen_trans} is temporarily unavailable for this chapter. Using KJV.")
    preview_sections = get_chapter_sections(chosen_book_name, chosen_chap_num, chap_verses)

    section_labels = [format_dropdown_label(s) for s in preview_sections]
    chosen_sec_label = st.selectbox("Starting Section", section_labels, index=0)
    chosen_sec_idx = section_labels.index(chosen_sec_label)

    if st.button("Open Scripture  →", type="primary", key="open_scripture", use_container_width=True):
        save_reading_progress(
            chosen_book_name, chosen_chap_num, chosen_sec_idx, chosen_trans,
            chapter_text=(chap_verses, preview_translation),
        )
        st.rerun()
    st.stop()

# --- VIEW 2: ACTIVE READING VIEW ---
selected_book_name = st.session_state.selected_book_name
selected_chapter_num = st.session_state.selected_chapter_num
current_trans = st.session_state.translation
selected_book = next(b for b in bible_data if b['name'] == selected_book_name)

if not has_api_key:
    with st.expander("🔑 Enter Groq API Key", expanded=True):
        input_key = st.text_input("Groq API Key:", type="password", max_chars=300)
        if input_key.strip():
            st.session_state.user_api_key = input_key.strip()
            st.rerun()
    st.stop()

if "active_chapter_text" not in st.session_state:
    st.session_state.active_chapter_text = get_chapter_verses(selected_book_name, selected_chapter_num, current_trans)
verses, actual_translation = st.session_state.active_chapter_text
sections = get_chapter_sections(selected_book_name, selected_chapter_num, verses)
total_chunks = len(sections)

# --- TOP PASSAGE & SECTION SELECTOR ---
with st.expander("📖 Select Book, Chapter & Starting Section", expanded=False):
    if st.session_state.best_model:
        st.caption(f"Active Flagship Model: `{st.session_state.best_model}`")

    t_idx = TRANSLATION_OPTIONS.index(current_trans)
    new_trans = st.selectbox("Translation", TRANSLATION_OPTIONS, index=t_idx, key="nav_trans")

    b_idx = book_names.index(selected_book_name)
    new_book_name = st.selectbox("Book", book_names, index=b_idx, key="nav_book")
    new_book_obj = next(b for b in bible_data if b['name'] == new_book_name)
    new_num_chapters = len(new_book_obj['chapters'])
    
    c_idx = selected_chapter_num - 1 if new_book_name == selected_book_name else 0
    c_idx = min(max(0, c_idx), new_num_chapters - 1)
    new_chapter_num = st.selectbox("Chapter", range(1, new_num_chapters + 1), index=c_idx, key="nav_chap")
    
    if (new_book_name, new_chapter_num, new_trans) == (selected_book_name, selected_chapter_num, current_trans):
        nav_verses, nav_translation = verses, actual_translation
    else:
        nav_verses, nav_translation = get_chapter_verses(new_book_name, new_chapter_num, new_trans)
    nav_sections = get_chapter_sections(new_book_name, new_chapter_num, nav_verses)
    nav_section_labels = [format_dropdown_label(s) for s in nav_sections]
    selected_nav_sec = st.selectbox("Start at Section", nav_section_labels, index=0, key="nav_sec")
    selected_nav_sec_idx = nav_section_labels.index(selected_nav_sec)
    
    if st.button("Begin / Jump to Section", use_container_width=True):
        save_reading_progress(
            new_book_name, new_chapter_num, selected_nav_sec_idx, new_trans,
            chapter_text=(nav_verses, nav_translation),
        )
        st.rerun()

# --- READING & STUDY ---
passage_name = f"{selected_book_name} {selected_chapter_num}"
st.html(f"""
<h2 style="text-align: center; margin-bottom: 1rem; font-style: italic;">
    {escape(passage_name)} <span class="vintage-ref">{escape(actual_translation)}</span>
</h2>
""")
if actual_translation != current_trans:
    st.caption(f"{current_trans} is temporarily unavailable for this chapter. Showing KJV.")

history = st.session_state.history
remaining = total_chunks - st.session_state.current_chunk
sections_to_read = len(history) + remaining
st.progress(
    len(history) / sections_to_read,
    text=f"{len(history)} of {sections_to_read} sections read",
)

previous_approach = ""
for index, item in enumerate(history):
    render_scripture(item, selected_book_name, selected_chapter_num, actual_translation, verses)
    if item.get("pending"):
        item["pending"] = False
        with study_loading(f"Preparing study notes for {passage_name}:{verse_range(item['start'], item['end'])}"):
            try:
                item["study"] = get_study(
                    selected_book_name, selected_chapter_num, verses, actual_translation, item["start"], item["end"],
                    lens=item["lens"], previous_approach=previous_approach,
                )
            except StudyUnavailable:
                pass

    if item["study"]:
        render_study(item["study"], passage_name)
        previous_approach = item["study"]["approach"] or previous_approach
    else:
        st.warning("Study notes are temporarily unavailable for this section.")
        st.button("Retry study notes", key=f"retry_notes_{index}", on_click=item.update, kwargs={"pending": True})

if remaining:
    section = sections[st.session_state.current_chunk]
    lens = st.selectbox(
        "Study lens", tuple(STUDY_LENSES), key="study_lens",
        help="\n".join(f"- **{name}**. {description}" for name, description in STUDY_LENSES.items()),
    )
    st.html(f'<p class="study-lens-description" role="status">{escape(STUDY_LENSES[lens])}</p>')
    st.button(
        f"Read {format_dropdown_label(section)}  \u2192",
        use_container_width=True, on_click=begin_section, args=(section, lens),
    )
else:
    st.html('<div class="chapter-complete">Chapter complete</div>')

    if not st.session_state.chapter_summary and not st.session_state.get("summary_failed"):
        with study_loading(f"Putting {passage_name} together"):
            try:
                st.session_state.chapter_summary = get_study(
                    selected_book_name, selected_chapter_num, verses, actual_translation,
                    1, len(verses), previous_approach=previous_approach, overview=True,
                )
            except StudyUnavailable:
                st.session_state.summary_failed = True

    if st.session_state.chapter_summary:
        render_study(st.session_state.chapter_summary, passage_name, "Chapter overview")
    else:
        st.warning("The chapter overview is temporarily unavailable.")
        st.button(
            "Retry chapter overview", on_click=st.session_state.update, kwargs={"summary_failed": False},
        )

    if not st.session_state.prayer_generated and st.button("Pray and apply", use_container_width=True):
        with study_loading(f"Preparing a prayer for {passage_name}"):
            try:
                st.session_state.prayer_guide = get_prayer_and_application(
                    selected_book_name, selected_chapter_num, verses, actual_translation,
                )
                st.session_state.prayer_generated = True
            except StudyUnavailable:
                st.warning("The prayer guide is temporarily unavailable. Try again in a moment.")

    if st.session_state.prayer_generated:
        paragraphs = re.split(r"\n\s*\n", st.session_state.prayer_guide)
        prayer_html = "".join(f"<p>{escape(paragraph.strip())}</p>" for paragraph in paragraphs if paragraph.strip())
        st.html(f'<section class="insight-card"><h3>Pray and apply</h3>{prayer_html}</section>')

    # --- BOTTOM CHAPTER ADVANCE & RESET CONTROLS (FOR MOBILE) ---
    st.html("<hr style='border: none; border-top: 1px solid #E6D2B5; margin: 28px 0 18px 0;'>")
    
    num_chapters_in_book = len(selected_book['chapters'])
    current_book_idx = book_names.index(selected_book_name)
    
    if selected_chapter_num < num_chapters_in_book:
        next_book_name = selected_book_name
        next_chap_num = selected_chapter_num + 1
    elif current_book_idx + 1 < len(book_names):
        next_book_name = book_names[current_book_idx + 1]
        next_chap_num = 1
    else:
        next_book_name = None
        next_chap_num = None

    if next_book_name:
        if st.button(f"Continue to {next_book_name} Chapter {next_chap_num}  →", use_container_width=True):
            save_reading_progress(next_book_name, next_chap_num, 0, current_trans)
            st.rerun()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("↺ Restart This Chapter", use_container_width=True):
            save_reading_progress(selected_book_name, selected_chapter_num, 0, current_trans)
            st.rerun()
    with col2:
        if st.button("📖 Choose Another Passage", use_container_width=True):
            st.session_state.study_started = False
            st.query_params.clear()
            st.rerun()


if any(item["study"] and item["study"]["connections"] for item in history) or (
    st.session_state.chapter_summary and st.session_state.chapter_summary["connections"]
):
    st.caption("Cross-reference data from [OpenBible.info](https://www.openbible.info/labs/cross-references/).")
