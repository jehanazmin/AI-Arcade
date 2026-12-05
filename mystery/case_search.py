import re
from pathlib import Path

FILES = Path(__file__).parent / "data" / "case_files"
TOP_K = 2
MIN_SCORE = 1
HEADING_BONUS = 2
STEM_LENGTH = 6
STOP_WORDS = {
    "the", "and", "was", "were", "what", "who", "whom", "when", "where", "which", "why", "how", "did", "does",
    "for", "from", "with", "that", "this", "there", "their", "they", "them", "his", "her", "him", "she",
    "you", "your", "are", "has", "have", "had", "about", "into", "any", "all", "say", "says", "said", "tell",
    "files", "file", "case", "please", "would", "could", "can", "lord", "edmund", "ravenhollow",
}


SYNONYMS = {
    "die": "death", "died": "death", "dead": "death", "dying": "death", "killed": "death",
    "poisoned": "poison", "drug": "poison", "gun": "pistol", "shot": "pistol", "knife": "opener",
    "testament": "will", "money": "bank", "debt": "bank", "doctor": "physician",
}


def stems(text):
    words = [SYNONYMS.get(word, word) for word in re.findall(r"[a-z0-9]+", text.lower())]
    return {word[:STEM_LENGTH] for word in words if len(word) > 2 and word not in STOP_WORDS}


def load_sections():
    sections = []
    for path in sorted(FILES.glob("*.md")):
        heading, lines = None, []
        for line in path.read_text(encoding="utf-8").splitlines() + ["## "]:
            if line.startswith("## "):
                if heading and lines:
                    sections.append({"source": path.stem, "heading": heading, "text": " ".join(lines).strip()})
                heading, lines = line[3:].strip(), []
            elif heading and line.strip() and not line.startswith("# "):
                lines.append(line.strip())
    return sections


SECTIONS = load_sections()


def search(question, top_k=TOP_K):
    wanted = stems(question)
    if not wanted:
        return []
    scored = []
    for section in SECTIONS:
        score = len(wanted & stems(section["text"])) + HEADING_BONUS * len(wanted & stems(section["heading"]))
        if score >= MIN_SCORE:
            scored.append((score, section))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [dict(section, score=score) for score, section in scored[:top_k]]
