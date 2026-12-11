"""Per-request model routing. Provider bodies and credentials stay out of traces."""

import json
import math
import os
import re
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from .skills import canonical, pattern

MODELS = {
    "google": ("GOOGLE_GENERATIVE_AI_API_KEY", "gemini-2.5-flash", "gemini-2.5-flash"),
    "openai": ("OPENAI_API_KEY", "gpt-5.4-nano", "gpt-5.4-mini"),
    "anthropic": ("ANTHROPIC_API_KEY", "claude-haiku-4-5", "claude-sonnet-4-6"),
}
PATTERNS = {
    "google": r"AIza[\w-]{30,}",
    "openai": r"sk-(?:proj-)?[\w-]{20,}",
    "anthropic": r"sk-ant-[\w-]{20,}",
}
JD_PROMPT = Path(__file__).with_name("jd.txt").read_text()


class Job(BaseModel):
    position: str = Field(min_length=1)
    company: str = Field(min_length=1)
    jobId: str
    location: str
    requiredSkills: list[str]
    preferredSkills: list[str]
    keyResponsibilities: list[str]
    experienceLevel: Literal["entry", "mid", "senior"]
    educationLevel: Literal[
        "none", "high-school", "associate", "bachelors", "masters", "phd"
    ]
    domainFocus: str
    keyPhrases: list[str]


class ProviderError(Exception):
    pass


class RateLimited(ProviderError):
    def __init__(self, seconds):
        self.seconds = seconds
        super().__init__(
            f"API rate limit exceeded. Please try again in {seconds} seconds."
        )


class Client:
    def __init__(self, http, body):
        keys = body.get("apiKeys") or {}
        server = os.getenv("LLM_PROVIDER") or "google"
        provider = (body.get("llmProvider") if any(keys.values()) else None) or server
        self.provider = provider if provider in MODELS else "google"
        env, self.fast, self.quality = MODELS[self.provider]
        self.key = (keys.get(self.provider) or "").strip() or os.getenv(env)
        self.http = http
        self.cost = {
            "provider": self.provider,
            "modelsUsed": [],
            "llmCalls": 0,
            "inputTokens": 0,
            "outputTokens": 0,
            "totalTokens": 0,
        }

    async def ask(self, prompt, schema=None, quality=False):
        if not self.key:
            raise ProviderError(
                f"No API key available for provider: {self.provider}. Please add your key in Settings."
            )
        model = self.quality if quality else self.fast
        if schema:
            prompt += (
                "\nReturn only a JSON object matching this schema:\n"
                + json.dumps(schema.model_json_schema())
            )
        messages = [{"role": "user", "content": prompt}]
        if self.provider == "google":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            headers = {"x-goog-api-key": self.key}
            data = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.5 if quality else 0,
                    "responseMimeType": "application/json" if schema else "text/plain",
                },
            }
        elif self.provider == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {self.key}"}
            data = {"model": model, "messages": messages}
            if schema:
                data["response_format"] = {"type": "json_object"}
        else:
            url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            data = {
                "model": model,
                "messages": messages,
                "max_tokens": 8192 if schema else 16,
                "temperature": 0.5 if quality else 0,
            }
        self.cost["llmCalls"] += 1
        if model not in self.cost["modelsUsed"]:
            self.cost["modelsUsed"].append(model)
        try:
            response = await self.http.post(url, headers=headers, json=data)
            if response.status_code in (429, 503):
                delay = response.headers.get("retry-after", "")
                match = re.search(
                    r'(?:retryDelay":\s*"|retry in )(\d+(?:\.\d+)?)s',
                    response.text,
                    re.IGNORECASE,
                )
                seconds = math.ceil(float(match[1])) if match else 30
                raise RateLimited(int(delay) if delay.isdigit() else seconds)
            if response.status_code in (401, 403):
                raise ProviderError("Invalid API key provided. Authentication failed.")
            if not response.is_success:
                raise ProviderError(
                    f"{self.provider} returned HTTP {response.status_code}"
                )
            obj = response.json()
            usage = obj.get("usageMetadata") or obj.get("usage", {})
            for field, names in (
                ("inputTokens", ("promptTokenCount", "prompt_tokens", "input_tokens")),
                (
                    "outputTokens",
                    ("candidatesTokenCount", "completion_tokens", "output_tokens"),
                ),
            ):
                self.cost[field] += sum(usage.get(name, 0) for name in names)
            self.cost["totalTokens"] = (
                self.cost["inputTokens"] + self.cost["outputTokens"]
            )
            if self.provider == "google":
                content = obj["candidates"][0]["content"]["parts"][-1]["text"]
            elif self.provider == "openai":
                content = obj["choices"][0]["message"]["content"]
            else:
                content = obj["content"][0]["text"]
            if schema:
                return schema.model_validate_json(
                    re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
                )
            return content
        except httpx.HTTPError:
            raise ProviderError("Could not reach model provider.") from None
        except (
            ValidationError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
        ):
            raise ProviderError("Invalid model response.") from None

    async def parse(self, description):
        job = await self.ask(JD_PROMPT + description + '\n"""', Job)
        seen = set()
        for skills in (job.requiredSkills, job.preferredSkills):
            unique = []
            for skill in skills:
                skill = skill.strip()
                if skill and canonical(skill) not in seen:
                    unique.append(skill)
                    seen.add(canonical(skill))
            skills[:] = unique
        # Activity-only mentions belong in key phrases, never in the knockout gate.
        prerequisite = re.compile(
            r"\d+\+?\s*years?|proficiency|experience|knowledge|expertise|understanding|must have|qualifications|requirements?|required|familiarity|demonstrated",
            re.IGNORECASE,
        )
        for skill in job.requiredSkills.copy():
            mentions = list(pattern(skill).finditer(description))
            if mentions and not any(
                prerequisite.search(
                    re.split(
                        r"[.!?]\s+", description[max(0, m.start() - 150) : m.start()]
                    )[-1]
                )
                or re.match(
                    r"\s+(?:(?:is|are)\s+)?required\b",
                    description[m.end() :],
                    re.IGNORECASE,
                )
                for m in mentions
            ):
                job.requiredSkills.remove(skill)
                if skill not in job.keyPhrases:
                    job.keyPhrases.append(skill)
        return job
