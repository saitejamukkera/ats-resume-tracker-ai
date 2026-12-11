"""Edit only the original summary, skill lists and item arguments."""

import base64
import io
import re

from docx import Document
from docx.shared import Inches, Pt

from .skills import CATEGORIES, canonical, exact, implied, pattern

SECTION = re.compile(r"\\section\*?\{([^{}]+)\}")
ROW = re.compile(r"\\textbf\{([^{}]+)\}\{:\s*([^{}]*)\}")
ESCAPES = {c: "\\" + c for c in "%$#&_{}"}
ESCAPES.update(
    {"\\": r"\textbackslash{}", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}
)


def escape(text):
    return "".join(ESCAPES.get(c, c) for c in text)


def plain(text):
    text = re.sub(r"(?<!\\)%[^\n]*", "", text)
    text = re.sub(
        r"\\(?:begin|end|vspace|hspace|color)\*?\{[^}]*\}(?:\[[^\]]*\])?", "", text
    )
    text = re.sub(r"\\href\{[^}]*\}", "", text)
    text = re.sub(r"\\[a-zA-Z]+\*?|\\\\", " ", text)
    text = re.sub(r"\\(?=[%$#&_])", "", text)
    return " ".join(re.sub(r"[{}]", " ", text).split())


def arguments(text, command):
    for match in re.finditer(r"\\(?:" + command + r")\s*\{", text):
        depth = 1
        for token in re.finditer(r"\\.|[{}]", text[match.end() :]):
            depth += (token[0] == "{") - (token[0] == "}")
            if not depth:
                yield match.end(), match.end() + token.start()
                break
        else:
            raise ValueError("Unbalanced resume argument")


def replace(text, edits):
    for start, end, value in sorted(edits, reverse=True):
        text = text[:start] + value + text[end:]
    return text


def highlight(text, keywords):
    terms = [
        pattern(s).pattern for s in sorted(set(keywords), key=len, reverse=True) if s
    ]
    regex = re.compile("|".join([r"\d+(?:\.\d+)?(?:%|x\b)", *terms]), re.IGNORECASE)
    pieces = []
    offset = 0
    for m in regex.finditer(text):
        pieces.extend(
            [escape(text[offset : m.start()]), r"\textbf{" + escape(m[0]) + "}"]
        )
        offset = m.end()
    return "".join(pieces) + escape(text[offset:])


def reorder(section, jd, evidence):
    rows = list(ROW.finditer(section))
    if not rows:
        return section
    demonstrated = implied(evidence)
    values = [re.split(r",\s*(?![^()]*\))", row[2]) for row in rows]
    known = plain(section)
    for skill in jd.requiredSkills + jd.preferredSkills:
        if exact(known, skill) or not (
            exact(evidence, skill) or canonical(skill) in demonstrated
        ):
            continue
        category = CATEGORIES.get(canonical(skill), "tools")
        hint = {
            "api": "backend",
            "testing": "tools",
            "messaging": "backend",
            "observability": "devops",
        }.get(category, category)
        index = next(
            (i for i, row in enumerate(rows) if hint in row[1].lower()),
            max(
                range(len(rows)),
                key=lambda i: sum(
                    exact(rows[i][2], s) for s in jd.requiredSkills + jd.preferredSkills
                ),
            ),
        )
        values[index].append(escape(skill))
        known += " " + skill

    def rank(value):
        return next(
            (
                i
                for i, skills in enumerate([jd.requiredSkills, jd.preferredSkills])
                if any(exact(plain(value), s) for s in skills)
            ),
            2,
        )

    return replace(
        section,
        [
            (m.start(2), m.end(2), ", ".join(sorted(items, key=rank)))
            for m, items in zip(rows, values)
        ],
    )


class Resume:
    def __init__(self, latex):
        # Some exported templates have a padded continuation marker on every row.
        if len(re.findall(r"(?m) {20,}\+\r?$", latex)) >= 3:
            latex = re.sub(r"(?m)(?: +|(?<=\.))\+\r?$", "", latex)
        self.start, sep, body = latex.partition(r"\begin{document}")
        self.start += sep
        body, end, tail = body.partition(r"\end{document}")
        if not sep or not end:
            raise ValueError("Missing document boundaries")
        self.end = end + tail
        matches = list(SECTION.finditer(body))
        self.header = body[: matches[0].start()] if matches else body
        self.sections = []
        self.parts = {}
        for i, m in enumerate(matches):
            key = m[1].lower().split()[-1] if m[1].strip() else ""
            self.sections.append(
                (
                    key,
                    m[0],
                    body[
                        m.end() : matches[i + 1].start()
                        if i + 1 < len(matches)
                        else None
                    ],
                )
            )
            self.parts.setdefault(key, self.sections[-1][2])
        summary = self.parts.get("summary", "")
        self.span = next(arguments(summary, "resumeItem"), None) or next(
            arguments(summary, "small"), None
        )
        if not self.span:
            lines = list(re.finditer(r"(?m)^[ \t]*(?![%\\\s]).+", summary))
            self.span = (lines[0].start(), lines[-1].end()) if lines else (0, 0)
        self.summary = self.original_summary = plain(summary[slice(*self.span)])
        self.skills = self.parts.get("skills", "")
        exp = self.parts.get("experience", "")
        self.roles = []
        for block in re.split(r"(?=\\resumeSubheading\b)", exp):
            spans = list(arguments(block, "resumeItem"))
            if spans or block.startswith(r"\resumeSubheading"):
                self.roles.append(
                    {
                        "heading": plain(block.split(r"\resumeItem")[0]),
                        "bullets": [plain(block[a:b]) for a, b in spans],
                    }
                )
        self.spans = list(arguments(exp, "resumeItem"))

    def bullets(self):
        return [b for role in self.roles for b in role["bullets"]]

    def render(self, keywords):
        parts = [self.start, self.header]
        for key, heading, body in self.sections:
            if body == self.parts[key]:
                if (
                    key == "summary"
                    and self.summary
                    and self.summary != self.original_summary
                ):
                    body = replace(
                        body, [(*self.span, highlight(self.summary, keywords))]
                    )
                elif key == "experience":
                    body = replace(
                        body,
                        [
                            (a, b, highlight(t, keywords))
                            for (a, b), t in zip(
                                self.spans, self.bullets(), strict=True
                            )
                            if plain(body[a:b]) != t
                        ],
                    )
                elif key == "skills":
                    body = self.skills
            parts.extend([heading, body])
        return "".join(parts) + self.end


def docx(latex):
    resume = Resume(latex)
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10)
    doc.styles["Normal"].paragraph_format.space_after = Pt(3)
    for side in ("top", "bottom", "left", "right"):
        setattr(doc.sections[0], side + "_margin", Inches(0.6))
    for line in resume.header.splitlines():
        if plain(line):
            doc.add_paragraph(plain(line)).alignment = 1
    for key, title, body in resume.sections:
        doc.add_heading(SECTION.match(title)[1], level=1)
        offset = 0
        for start, end in arguments(body, "resumeItem"):
            prefix = body[offset:start].rsplit(r"\resumeItem", 1)[0]
            if plain(prefix):
                doc.add_paragraph().add_run(plain(prefix)).bold = True
            doc.add_paragraph(plain(body[start:end]), style="List Bullet")
            offset = end + 1
        for line in body[offset:].splitlines():
            if plain(line):
                doc.add_paragraph(plain(line))
    out = io.BytesIO()
    doc.save(out)
    return base64.b64encode(out.getvalue()).decode()
