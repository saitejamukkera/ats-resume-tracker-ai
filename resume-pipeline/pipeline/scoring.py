import json
import logging
import math
import os
import re
from datetime import date
from functools import cache
from pathlib import Path
from statistics import mean

from .resume import plain
from .skills import canonical, contains, exact, implied, pattern, taxonomy_match

CONFIG = json.loads(Path(__file__).with_name("scoring.json").read_text())
SIGNALS = {k: re.compile(v, re.IGNORECASE) for k, v in CONFIG["signals"].items()}


def impact(text, skills):
    hits = {k for k, v in SIGNALS.items() if v.search(text)}
    score = 20 if "hasPercentage" in hits else 12 if "hasNumber" in hits else 0
    weights = {
        "hasCausality": 15,
        "hasComparison": 20,
        "hasResultClause": 12,
        "hasImpactVerb": 18,
        "hasScaleIndicator": 12,
        "hasTimeframe": 5,
    }
    if any(contains(text, s) for s in CONFIG["tech"] + skills):
        score += 5
    return min(100, score + sum(weights.get(k, 0) for k in hits))


def years(roles):
    months = set()
    names = [
        "jan",
        "feb",
        "mar",
        "apr",
        "may",
        "jun",
        "jul",
        "aug",
        "sep",
        "oct",
        "nov",
        "dec",
    ]

    def month(name, year):
        return int(year) * 12 + (
            names.index(name[:3].lower()) if name[:3].lower() in names else 0
        )

    for role in roles:
        m = re.search(
            r"(?:(\w+)\s+)?((?:19|20)\d\d)\s*[-–—]+\s*(?:(?:(\w+)\s+)?((?:19|20)\d\d)|present|current|now)",
            role["heading"],
            re.IGNORECASE,
        )
        if m:
            now = date.today()
            end = month(m[3] or "", m[4]) if m[4] else now.year * 12 + now.month - 1
            months.update(range(month(m[1] or "", m[2]), end))
    return len(months) / 12


def experience(roles, level):
    duration = years(roles)
    low, high = {
        "entry": (0, 2.5 if duration else 2),
        "mid": (2, 6 if duration else 5),
        "senior": (5 if duration else 4, math.inf),
    }[level]
    value = duration or len(roles)
    score = (
        1 if low <= value <= high else 0.75 if low - 1 <= value <= high + 1 else 0.45
    )
    title = roles[0]["heading"].lower() if roles else ""
    if re.search(
        r"\b(senior|sr|staff|principal|lead|architect|head|director)\b", title
    ):
        return (
            min(1, score + 0.1)
            if level == "senior"
            else score * 0.85
            if level == "entry"
            else score
        )
    if level == "senior" and re.search(
        r"\b(junior|jr|intern|entry|associate|trainee|graduate)\b", title
    ):
        return score * 0.8
    return score


def education(text, level):
    degrees = {
        "none": "",
        "high-school": "high school",
        "associate": "associate",
        "bachelors": r"bachelor|\bb\.?[sa]\b",
        "masters": r"master|\bm\.?[sa]\b|mba",
        "phd": r"ph\.?d|doctor",
    }
    rank = max(
        i for i, p in enumerate(degrees.values()) if re.search(p, text, re.IGNORECASE)
    )
    gap = list(degrees).index(level) - rank
    return 1 if gap <= 0 else 0.7 if rank and gap == 1 else 0.3


def format_issues(resume):
    issues = []

    def issue(category, msg, severity="critical"):
        issues.append({"category": category, "message": msg, "severity": severity})

    for section in ("experience", "education", "skills"):
        if section not in resume.parts:
            issue(
                "headings",
                "Missing " + section,
                "critical" if section == "experience" else "warning",
            )
    if not re.search(r"@|\d{3}[- .)]*\d{3}[- .]*\d{4}", resume.header):
        issue("contact", "Missing email or phone")
    if re.search(
        r"\d{1,2}/\d{4}", exp := resume.parts.get("experience", "")
    ) and re.search(r"[A-Za-z]{3,9}\s+\d{4}", exp):
        issue("dates", "Inconsistent date formats", "warning")
    for role in resume.roles:
        if not role["bullets"]:
            issue("bullets", "Role has no bullets")
        elif len(role["bullets"]) > 15:
            issue("bullets", "Role has over 15 bullets", "warning")
    return issues


@cache
def embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(
        "sentence-transformers/all-MiniLM-L6-v2",
        cache_dir=os.getenv("HF_HOME"),
        threads=2,
    )


def semantic(text, description, gaps, candidates):
    import numpy as np

    vectors = np.array(list(embedder().embed([text, description, *gaps, *candidates])))
    similarity = float(np.clip(vectors[0] @ vectors[1], 0, 1))
    scores = {}
    if candidates and gaps:
        split = 2 + len(gaps)
        scores = dict(
            zip(gaps, (vectors[2:split] @ vectors[split:].T).max(axis=1).tolist())
        )
    return similarity, scores


def average(values, default=1):
    values = list(values)
    return mean(values) if values else default


def score(resume, jd, description):
    bullets = resume.bullets()
    skills = plain(resume.skills)
    exp = " ".join([r["heading"] for r in resume.roles] + bullets)
    text = f"{resume.summary} {skills} {exp}"
    high = " ".join(
        [resume.summary] + [b for r in resume.roles for b in r["bullets"][:2]]
    )
    req, pref = jd.requiredSkills, jd.preferredSkills
    demonstrated = implied(text)
    taxonomy = {s: taxonomy_match(text, s) for s in req + pref}
    tiers = {
        s: "exact"
        if exact(text, s)
        else "implied"
        if canonical(s) in demonstrated or taxonomy[s]
        else "none"
        for s in req + pref
    }
    similarity = None
    cosines = {}
    if os.getenv("ENABLE_SEMANTIC_SCORING", "true").lower() != "false":
        try:
            gaps = [s for s, t in tiers.items() if t == "none"]
            candidates = [s.strip() for s in re.split("[,:;]", skills) if s.strip()] + [
                r["heading"] for r in resume.roles
            ]
            similarity, cosines = semantic(text, description, gaps, candidates)
            for s, v in cosines.items():
                if v >= 0.45:
                    tiers[s] = "semantic"
        except Exception:  # noqa: BLE001 - optional model and native runtime may fail independently
            logging.getLogger(__name__).warning(
                "Semantic scoring unavailable, using lexical weights"
            )

    def coverage(group):
        return average(
            {
                "exact": 1,
                "implied": 0.65,
                "semantic": min(0.5, cosines.get(s, 0)),
                "none": 0,
            }[tiers[s]]
            for s in group
        )

    threshold = max(3, math.ceil(len(text.split()) / 150))
    penalty = max(
        0.6,
        1 - 0.05 * sum(max(0, len(pattern(s).findall(text)) - threshold) for s in req),
    )
    sections = [
        (resume.summary, 2),
        (skills, 2),
        (" ".join(bullets), 3),
        (resume.parts.get("education", ""), 1.5),
        (resume.header, 1),
        (resume.parts.get("projects", ""), 0.5),
    ]
    issues = format_issues(resume)
    values = {
        "keywordRelevance": coverage(req) * penalty,
        "preferredRelevance": coverage(pref),
        "impactScore": average((impact(b, req + pref) / 100 for b in bullets), 0),
        "metricsRatio": average((bool(re.search(r"\d", b)) for b in bullets), 0),
        "actionVerbRatio": average(
            (bool(SIGNALS["hasImpactVerb"].search(b)) for b in bullets), 0
        ),
        "keywordPlacement": average(exact(high, s) for s in req),
        "sectionCompleteness": sum(w for t, w in sections if len(t.strip()) > 20) / 10,
        "formatScore": max(
            0, 1 - sum(0.25 if i["severity"] == "critical" else 0.1 for i in issues)
        ),
        "skillExperienceCoherence": average(
            exact(exp, s) for s in req if exact(skills, s)
        ),
        "experienceLevelMatch": experience(resume.roles, jd.experienceLevel),
        "educationLevelMatch": education(
            resume.parts.get("education", ""), jd.educationLevel
        ),
        "taxonomyCoverage": average(
            taxonomy[s] for s in req if taxonomy[s] is not None
        ),
        "bulletLengthHealth": average(
            (
                1 if 15 <= n <= 25 else 0.5 if 10 <= n <= 32 else 0
                for n in (len(b.split()) for b in bullets)
            ),
            0,
        ),
        "semanticSimilarity": similarity or 0,
    }
    enabled = similarity is not None
    weights = CONFIG["weights"][int(enabled)]
    breakdown = {
        k: {
            "raw": round(values[k], 2),
            "weighted": math.floor(values[k] * w + 0.5),
            "max": w,
            "label": CONFIG["labels"][k],
        }
        for k, w in weights.items()
    }
    total = min(100, sum(d["weighted"] for d in breakdown.values()))
    knockouts = [s for s in req if tiers[s] in ("none", "semantic")]
    hard = 1 - len(knockouts) / len(req) if req else 1
    cap = math.floor(40.5 + 50 * hard) if hard < 0.6 else 100
    percentages = {k: math.floor(v * 100 + 0.5) for k, v in values.items()}
    return dict(
        **percentages,
        version=1,
        overall=min(total, cap),
        keywordMatch=percentages["keywordRelevance"],
        preferredMatch=percentages["preferredRelevance"],
        densityPenaltyFactor=round(penalty * 100),
        semanticScoringAvailable=enabled,
        missingRequired=[s for s in req if tiers[s] == "none"],
        missingPreferred=[s for s in pref if tiers[s] == "none"],
        knockouts=knockouts,
        hardRequirementCoverage=round(hard * 100),
        knockoutGateApplied=total > cap,
        requiredMatchTiers={s: tiers[s] for s in req},
        componentBreakdown=breakdown,
        formatIssues=issues,
        features={"semanticScoring": enabled, "formatValidated": True},
    )
