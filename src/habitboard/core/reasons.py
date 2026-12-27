"""Finds a study that shows why a habit is worth keeping.

What each study found, and how strong it is, is in docs/motivation.md. The wording belongs to the
screens. Topics can be added, but not removed or renamed, because habits and exports use them.
"""

import re
from dataclasses import dataclass
from enum import StrEnum


class Topic(StrEnum):
    NONE = "none"
    """Chosen when no study fits."""
    EXERCISE = "exercise"
    WALKING = "walking"
    STRENGTH = "strength"
    STRETCHING = "stretching"
    SLEEP = "sleep"
    WATER = "water"
    PRODUCE = "produce"
    SOFT_DRINKS = "soft_drinks"
    VITAMINS = "vitamins"
    TEETH = "teeth"
    FLOSSING = "flossing"
    SUNSCREEN = "sunscreen"
    SMOKING = "smoking"
    READING = "reading"
    LEARNING = "learning"
    MEDITATION = "meditation"
    GRATITUDE = "gratitude"
    PHONE = "phone"
    NATURE = "nature"
    FRIENDS = "friends"
    HOBBY = "hobby"
    MUSIC = "music"


@dataclass(frozen=True)
class Study:
    source: str
    url: str


_PUBMED = "https://pubmed.ncbi.nlm.nih.gov/"

STUDIES = {
    Topic.EXERCISE: Study("Br J Sports Med, 2023", f"{_PUBMED}36854652/"),
    Topic.WALKING: Study("Lancet Public Health, 2025", f"{_PUBMED}40713949/"),
    Topic.STRENGTH: Study("Br J Sports Med, 2022", f"{_PUBMED}35228201/"),
    Topic.STRETCHING: Study("Sports Medicine, 2025", f"{_PUBMED}39614059/"),
    Topic.SLEEP: Study("Sleep, 2024", f"{_PUBMED}37738616/"),
    Topic.WATER: Study("JAMA Network Open, 2024", f"{_PUBMED}39585691/"),
    Topic.PRODUCE: Study("Circulation, 2021", f"{_PUBMED}33641343/"),
    Topic.SOFT_DRINKS: Study("BMJ, 2015", f"{_PUBMED}26199070/"),
    Topic.VITAMINS: Study("Am J Clin Nutr, 2024", f"{_PUBMED}38244989/"),
    Topic.TEETH: Study("J Dental Research, 2016", f"{_PUBMED}27334438/"),
    Topic.FLOSSING: Study("Cochrane Review, 2019", f"{_PUBMED}30968949/"),
    Topic.SUNSCREEN: Study("Annals of Internal Medicine, 2013", f"{_PUBMED}23732711/"),
    Topic.SMOKING: Study("Cochrane Review, 2021", f"{_PUBMED}33687070/"),
    Topic.READING: Study("Social Science & Medicine, 2016", f"{_PUBMED}27471129/"),
    Topic.LEARNING: Study("Behavioral Sciences, 2025", f"{_PUBMED}40564553/"),
    Topic.MEDITATION: Study("JAMA Internal Medicine, 2014", f"{_PUBMED}24395196/"),
    Topic.GRATITUDE: Study("Einstein, 2023", f"{_PUBMED}37585888/"),
    Topic.PHONE: Study("PNAS Nexus, 2025", f"{_PUBMED}39967678/"),
    Topic.NATURE: Study("Scientific Reports, 2019", f"{_PUBMED}31197192/"),
    Topic.FRIENDS: Study(
        "PLoS Medicine, 2010",
        "https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.1000316",
    ),
    Topic.HOBBY: Study("Nature Medicine, 2023", f"{_PUBMED}37696932/"),
    Topic.MUSIC: Study("JAMA Network Open, 2022", f"{_PUBMED}35315920/"),
}

# The first match wins. A missing reason is better than a wrong one, so these are narrow.
_WORDS = [
    (Topic.SMOKING, r"\b(no|not|quit|stop|don.t|without)\b.*\bsmok|\bsmoke.free"),
    (
        Topic.PHONE,
        r"\b(no|less|without)\b.*\b(phones?|screens?|scrolling|social media)\b"
        r"|\b(phones?|screens?) (off|away|down)\b|\bscreen.free",
    ),
    (Topic.SOFT_DRINKS, r"\b(no|less|fewer|skip|without)\b.*\b(sodas?|(soft|sweet) drinks?)\b"),
    (Topic.FLOSSING, r"\bfloss|\bbetween (my |your )?teeth\b"),
    (Topic.TEETH, r"\bteeth\b|\btoothbrush"),
    (Topic.SUNSCREEN, r"\bsunscreen\b|\bsun ?cream\b"),
    (Topic.VITAMINS, r"\bmulti-?vitamins?\b|\bvitamins\b"),
    (Topic.WATER, r"^water$|\bdrink.*\bwater\b|\b(glass(es)?|cups?|bottles?) of water\b|\bhydrat"),
    (Topic.PRODUCE, r"\beat.*\bgreens\b|\bvegetables\b|\bveggies\b|\bfruits?\b|\bsalad\b"),
    (Topic.MEDITATION, r"\bmeditat|\bmindful"),
    (Topic.GRATITUDE, r"\bgratitude\b|\bgrateful\b|\bthankful\b"),
    (Topic.WALKING, r"\bwalk(s|ing)?\b|\b\d[\d,. ]*k? steps\b|\bhik(e|ing)\b"),
    (Topic.STRENGTH, r"\bstrength\b|\bweights\b|\b(push|pull|sit).?ups?\b|\bsquats?\b"),
    (Topic.STRETCHING, r"\bstretch"),
    (
        Topic.EXERCISE,
        r"(?<!breathing )(?<!eye )\bexercis|\bwork ?out\b|\bgym\b|^run$|\b(a|morning|evening) run\b"
        r"|\brun \d|\brunning\b|\bjog|\bswim|\bcycling\b|\bbike ride\b|\bcardio\b",
    ),
    (Topic.SLEEP, r"\bsleep\b|\bbedtime\b|\b(to|in) bed\b|\blights out\b"),
    (Topic.READING, r"\bread(ing)?\b(?!.*\b(to|e-?mails?|news(paper)?|meter)\b)"),
    (
        Topic.LEARNING,
        r"\blearn|\bstudy(ing)?\b|\bhomework\b|\bflash ?cards\b|\bvocabulary\b|\blanguage\b"
        r"|\bpracti[cs]e (english|spanish|french|german|italian|chinese|japanese|korean|math)",
    ),
    (Topic.MUSIC, r"\bsing(ing)?\b|\bchoir\b|\blisten to music\b"),
    (
        Topic.FRIENDS,
        r"\b(call|text|visit|see|meet|talk to)\b.*\b(friends?|mom|mum|dad|parents|family|sister"
        r"|brother|grandma|grandpa|grandparents)\b",
    ),
    (Topic.NATURE, r"\boutside\b|\boutdoors\b|\bin nature\b|\bfresh air\b|\bin the park\b"),
    (
        Topic.HOBBY,
        r"\bhobby\b|\bdraw(ing)?\b|\bpaint(ing)?\b|\bknit|\bcrochet|\bsewing\b|\bcrafts?\b"
        r"|\bgardening\b|\bguitar\b|\bpiano\b|\bviolin\b|\binstrument\b",
    ),
]


def find_topic(name: str) -> Topic:
    """Return the topic that the habit's name is about, or `NONE`."""
    text = name.strip().lower()
    return next((topic for topic, words in _WORDS if re.search(words, text)), Topic.NONE)
