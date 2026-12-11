import json
from base64 import b64decode
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient

from pipeline.api import app
from pipeline.provider import Job
from pipeline.resume import Resume, reorder
from pipeline.scoring import score, years
from pipeline.skills import contains, implied
from pipeline.telemetry import Store

LATEX = r"""\begin{document}
Jane Smith | jane@example.com
\section{Summary}
\small{Backend engineer building web apps.}
\section{Education}
Master of Science in Computer Science
\section{Work Experience}
\resumeSubheading{Engineer}{Jan 2020 -- Dec 2024}{Example}{Remote}
\resumeItem{Optimized production services using \textbf{Spring Boot} by 25\%.}
\resumeItem{Managed clusters using Kubernetes.}
\section{Projects}
\resumeItem{Built \textbf{nested {content}}.}
\section{Technical Skills}
\textbf{Backend}{: Django, Spring Boot}
\end{document}"""
JOB = {
    "company": "Example",
    "position": "Developer",
    "location": "Remote",
    "jobId": "1",
    "requiredSkills": ["Java", "Kubernetes"],
    "preferredSkills": ["Rust"],
    "keyResponsibilities": [],
    "experienceLevel": "mid",
    "educationLevel": "bachelors",
    "domainFocus": "backend",
    "keyPhrases": [],
}
BODY = {
    "baseResumeLatex": LATEX,
    "jobDescription": "Must have Java and Kubernetes. Prefer Rust.",
    "llmProvider": "openai",
    "apiKeys": {"openai": "request-secret"},
}


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_SEMANTIC_SCORING", "false")
    monkeypatch.setenv("TRACE_STORE_FILE", str(tmp_path / "trace.jsonl"))
    monkeypatch.setenv("ADMIN_API_KEY", "admin")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "server-secret")


@pytest.fixture
def api(monkeypatch):
    with TestClient(app) as client:

        async def mock(url, headers, json):
            assert headers["Authorization"] == "Bearer request-secret"
            prompt = json["messages"][0]["content"]
            assert "request-secret" not in prompt
            if prompt.startswith("You are"):
                result = JOB
            elif "Rewrite the summary" in prompt:
                result = {"summary": "Java engineer working in R&D."}
            elif "Rewrite each" in prompt:
                result = {
                    "roles": [
                        {
                            "bullets": [
                                "Reduced production latency by 25% using Spring Boot."
                            ]
                        }
                    ]
                }
            elif "cover letter" in prompt:
                result = {
                    "coverLetter": "Dear Example,\n"
                    + "I build backend applications. " * 9
                }
            else:
                result = {
                    "fixes": [
                        {
                            "roleIndex": 0,
                            "bulletIndex": 1,
                            "text": "Reduced production load by 80% using Rust and Kubernetes.",
                        }
                    ]
                }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": encode(result)}}],
                    "usage": {"prompt_tokens": 4, "completion_tokens": 7},
                },
            )

        monkeypatch.setattr(app.state.http, "post", mock)
        yield client


encode = json.dumps


def test_generate(api):
    response = api.post("/generate", json=BODY)
    assert response.status_code == 200, response.text[:150]
    result = response.json()
    assert "request-secret" not in response.text
    assert r"R\&D" in result["latex"]
    assert r"\textbf{25\%}" in result["latex"]
    assert r"\resumeItem{Built \textbf{nested {content}}.}" in result["latex"]
    assert "Rust" not in result["latex"]
    assert len(Resume(result["latex"]).bullets()) == 2
    assert result["coverLetter"].startswith("Dear")
    assert result["atsScore"] == result["atsScoreDetails"]["overall"]
    cost = result["trace"]["cost"]
    assert cost["totalTokens"] == 11 * cost["llmCalls"]
    doc = Document(BytesIO(b64decode(result["docxBase64"])))
    assert any("Managed clusters" in p.text for p in doc.paragraphs)
    assert api.get("/admin/traces").status_code == 401
    headers = {"Authorization": "Bearer admin"}
    assert api.get("/admin/traces", headers=headers).json() == [result["trace"]]
    assert Store().items[0] == result["trace"]
    assert api.get("/admin/analytics", headers=headers).json()["totalGenerations"] == 1


def test_stream(api):
    response = api.post("/generate-stream", json=BODY)
    events = [
        (event.split(": ")[1], json.loads(data[6:]))
        for event, data in (s.splitlines() for s in response.text.strip().split("\n\n"))
    ]
    assert [name for name, _ in events if name != "stage-start"] == [
        "jd-parsed",
        "resume-ready",
        "complete",
    ]
    assert "latex" in events[-2][1]
    assert events[-1][1]["docxBase64"]
    assert events[-1][1]["atsScore"] == events[-2][1]["atsScore"]


def test_errors(api, monkeypatch):
    assert api.get("/health").json()["status"] == "ok"
    assert api.post("/generate-stream", json={}).status_code == 400
    assert api.post("/parse-jd", json=BODY).json() == {
        k: v for k, v in JOB.items() if k != "educationLevel"
    }
    assert not api.post(
        "/validate-key", json={"provider": "google", "apiKey": "bad"}
    ).json()["valid"]

    async def limited(*args, **kwargs):
        return httpx.Response(429, headers={"Retry-After": "13"})

    monkeypatch.setattr(app.state.http, "post", limited)
    result = api.post("/generate", json=BODY)
    assert result.status_code == 429 and result.json()["retryAfterSeconds"] == 13
    assert '"rateLimited": true' in api.post("/generate-stream", json=BODY).text


def test_partial(api, monkeypatch):
    original = app.state.http.post

    async def fail(url, **kwargs):
        if "cover letter" in kwargs["json"]["messages"][0]["content"]:
            return httpx.Response(401, text="request-secret")
        return await original(url, **kwargs)

    monkeypatch.setattr(app.state.http, "post", fail)
    result = api.post("/generate", json=BODY).json()
    assert result["latex"] and result["coverLetter"] == ""
    assert result["trace"]["status"] == "partial"
    assert "request-secret" not in json.dumps(result)


@pytest.mark.parametrize("provider", ["openai", "google", "anthropic"])
def test_providers(api, monkeypatch, provider):
    async def mock(url, headers, json):
        if provider == "google":
            assert headers["x-goog-api-key"] == "user"
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": encode(JOB)}]}}]},
            )
        if provider == "anthropic":
            assert headers["x-api-key"] == "user"
            return httpx.Response(200, json={"content": [{"text": encode(JOB)}]})
        assert headers["Authorization"] == "Bearer server-secret"
        return httpx.Response(
            200, json={"choices": [{"message": {"content": encode(JOB)}}]}
        )

    monkeypatch.setattr(app.state.http, "post", mock)
    keys = {} if provider == "openai" else {provider: "user"}
    assert (
        api.post(
            "/parse-jd", json={**BODY, "apiKeys": keys, "llmProvider": provider}
        ).json()["position"]
        == "Developer"
    )


def test_skills():
    assert contains("C++ and C#", "C++") and not contains("JavaScript", "Java")
    assert {"react", "javascript", "frontend"} <= implied("Next.js")
    assert "react" not in implied("JavaScript")
    resume = Resume(LATEX)
    job = Job(**JOB)
    added = reorder(resume.skills, job, "Spring Boot and Kubernetes")
    assert "Kubernetes" in added and "Rust" not in added
    details = score(resume, job, "")
    assert details["requiredMatchTiers"] == {"Java": "implied", "Kubernetes": "exact"}
    assert details["hardRequirementCoverage"] == 100
    assert years([{"heading": "2017 -- 2022"}, {"heading": "2020 -- 2024"}]) == 7


def test_knockouts(monkeypatch):
    monkeypatch.setenv("ENABLE_SEMANTIC_SCORING", "true")
    monkeypatch.setattr("pipeline.scoring.semantic", lambda *args: (0.9, {"Rust": 0.8}))
    job = Job(**{**JOB, "requiredSkills": ["Rust"], "preferredSkills": []})
    details = score(Resume(LATEX), job, "")
    assert details["overall"] <= 40
    assert details["knockouts"] == ["Rust"]
    assert details["requiredMatchTiers"]["Rust"] == "semantic"


def test_repository_template():
    resume = Resume(
        (Path(__file__).resolve().parents[2] / "base_resume.tex").read_text()
    )
    assert [len(r["bullets"]) for r in resume.roles] == [6, 3]
    assert resume.summary.startswith("Software Engineer")


def test_model_failure_falls_back_to_lexical(monkeypatch):
    def unavailable(*args):
        raise RuntimeError("offline")

    monkeypatch.setenv("ENABLE_SEMANTIC_SCORING", "true")
    monkeypatch.setattr("pipeline.scoring.semantic", unavailable)
    details = score(Resume(LATEX), Job(**JOB), "Java")
    assert not details["semanticScoringAvailable"]
    assert details["componentBreakdown"]["keywordRelevance"]["max"] == 27


def test_validate_ping(api, monkeypatch):
    key = "AIza" + "A" * 32

    async def ping(url, headers, json):
        assert headers["x-goog-api-key"] == key
        assert key not in url
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
        )

    monkeypatch.setattr(app.state.http, "post", ping)
    assert api.post(
        "/validate-key", json={"apiKey": key, "provider": "google"}
    ).json() == {"valid": True}


def test_generation_rejects_invented_metrics(api, monkeypatch):
    original = app.state.http.post

    async def generate(url, **kwargs):
        if "Rewrite each" in kwargs["json"]["messages"][0]["content"]:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": encode(
                                    {
                                        "roles": [
                                            {
                                                "bullets": [
                                                    "Increased performance by 90% using Java."
                                                ]
                                            }
                                        ]
                                    }
                                )
                            }
                        }
                    ]
                },
            )
        return await original(url, **kwargs)

    monkeypatch.setattr(app.state.http, "post", generate)
    latex = api.post("/generate", json=BODY).json()["latex"]
    assert r"25\%" in latex and r"90\%" not in latex


def test_repair_improves_impact(api, monkeypatch):
    original = app.state.http.post

    async def fix(url, **kwargs):
        if "Improve weak bullets" in kwargs["json"]["messages"][0]["content"]:
            result = {
                "fixes": [
                    {
                        "roleIndex": 0,
                        "bulletIndex": 1,
                        "text": "Automated production deployments using Kubernetes, reducing manual intervention.",
                    }
                ]
            }
            return httpx.Response(
                200, json={"choices": [{"message": {"content": encode(result)}}]}
            )
        return await original(url, **kwargs)

    monkeypatch.setattr(app.state.http, "post", fix)
    result = api.post("/generate", json=BODY).json()
    assert "Automated production deployments" in result["latex"]
    assert result["trace"]["validation"]["repairAttempts"] >= 1


def test_template_markers():
    padding = " " * 25 + "+\n"
    latex = LATEX.replace(
        "Backend engineer building web apps.", "Engineer with 2+ years using C++"
    ).replace("Jane Smith", padding * 3 + "Jane Smith")
    assert Resume(latex).summary == "Engineer with 2+ years using C++"


def test_long_bullets():
    from pipeline.runner import trim

    text = "Built services " + "with other engineers " * 12
    assert "40%" in trim(text + "to reduce latency by 40%")
    assert len(trim("Reduced latency 40% " + text).split()) <= 32


def test_parse_activity(api):
    result = api.post(
        "/parse-jd",
        json={**BODY, "jobDescription": "You will use Kubernetes. Must have Java."},
    ).json()
    assert result["requiredSkills"] == ["Java"]
    assert "Kubernetes" in result["keyPhrases"]
