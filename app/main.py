import logging
import pathlib

from fastapi.responses import FileResponse
from functools import lru_cache

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Path, Query
from kubernetes.client.exceptions import ApiException
from pydantic import BaseModel, Field

from app import cluster, llm, runbooks

# Kubernetes names: lowercase letters, digits, dashes and dots.
NAME_PATTERN = r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$"

log = logging.getLogger("kube-medic")
app = FastAPI()

INDEX = pathlib.Path(__file__).parent / "static" / "index.html"


@app.get("/")
def home():
    return FileResponse(INDEX)


@lru_cache
def get_api():
    return cluster.make_api()


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/evidence/{namespace}")
def evidence(
    namespace: str = Path(max_length=63, pattern=NAME_PATTERN),
    pod: str | None = Query(default=None, max_length=253, pattern=NAME_PATTERN),
    api=Depends(get_api),
):
    try:
        return {"evidence": cluster.collect_evidence(api, namespace, pod)}
    except ApiException as error:
        raise HTTPException(error.status or 502, f"Kubernetes API: {error.reason}") from error


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    namespace: str = Field(default="demo", max_length=63, pattern=NAME_PATTERN)
    pod: str | None = Field(default=None, max_length=253, pattern=NAME_PATTERN)


@app.post("/ask")
def ask(body: Question, api=Depends(get_api)):
    try:
        evidence_text = cluster.collect_evidence(api, body.namespace, body.pod)
    except ApiException as error:
        raise HTTPException(error.status or 502, f"Kubernetes API: {error.reason}") from error

    found = runbooks.search(f"{body.question}\n{evidence_text}")
    result = {"answer": None, "runbooks": [name for name, _ in found], "evidence": evidence_text}

    if llm.model_enabled():
        notes = "\n\n".join(text for _, text in found) or "No matching runbook."
        prompt = f"Question: {body.question}\n\nRunbooks:\n{notes}\n\nEvidence:\n{evidence_text}"
        try:
            result["answer"] = llm.ask_model(prompt)
        except (BotoCoreError, ClientError) as error:
            log.warning("Model call failed: %s", error)
            result["model_error"] = type(error).__name__

    return result