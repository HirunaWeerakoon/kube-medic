import logging
import pathlib
from urllib.error import URLError
from fastapi.responses import FileResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from functools import lru_cache


from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response
from kubernetes.client.exceptions import ApiException
from pydantic import BaseModel, Field

from app import cluster, jira, llm, runbooks

# Kubernetes names: lowercase letters, digits, dashes and dots.
NAME_PATTERN = r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$"

log = logging.getLogger("kube-medic")
app = FastAPI()

DIAGNOSES = Counter("kube_medic_diagnoses_total", "Diagnoses run", ["outcome"])
MODEL_SECONDS = Histogram("kube_medic_model_seconds", "Time spent waiting for the AI model")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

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

    outcome = "model_off"
    if llm.model_enabled():
        notes = "\n\n".join(text for _, text in found) or "No matching runbook."
        prompt = f"Question: {body.question}\n\nRunbooks:\n{notes}\n\nEvidence:\n{evidence_text}"
        try:
            with MODEL_SECONDS.time():
                result["answer"] = llm.ask_model(prompt)
            outcome = "answered"
        except (BotoCoreError, ClientError) as error:
            log.warning("Model call failed: %s", error)
            result["model_error"] = type(error).__name__
            outcome = "model_error"

    DIAGNOSES.labels(outcome=outcome).inc()
    return result

class Ticket(BaseModel):
    summary: str = Field(min_length=3, max_length=200)
    details: str = Field(min_length=1, max_length=30000)


@app.post("/tickets")
def create_ticket(body: Ticket):
    if not jira.enabled():
        raise HTTPException(503, "Jira is not configured")
    try:
        return {"url": jira.create_ticket(body.summary, body.details)}
    except URLError as error:
        log.warning("Jira call failed: %s", error)
        raise HTTPException(502, "Could not create the Jira ticket") from error