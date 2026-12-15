import logging
import pathlib
from urllib.error import URLError
from fastapi.responses import FileResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from functools import lru_cache
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response, BackgroundTasks
from kubernetes.client.exceptions import ApiException
from pydantic import BaseModel, Field

from app import cluster, jira, llm, report, runbooks, slack, redact, monitoring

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

@lru_cache
def get_apps_api():
    return cluster.make_apps_api()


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

@app.get("/pods")
def pods(namespace: str = Query(default="demo", max_length=63, pattern=NAME_PATTERN), api=Depends(get_api)):
    try:
        return {"pods": cluster.list_pods(api, namespace)}
    except ApiException as error:
        raise HTTPException(error.status or 502, f"Kubernetes API: {error.reason}") from error

@app.get("/deployments")
def deployments(
    namespace: str = Query(default="demo", max_length=63, pattern=NAME_PATTERN),
    apps=Depends(get_apps_api),
):
    try:
        return {"deployments": cluster.list_deployments(apps, namespace)}
    except ApiException as error:
        raise HTTPException(error.status or 502, f"Kubernetes API: {error.reason}") from error


@app.get("/alerts")
def list_alerts(namespace: str = Query(default="demo", max_length=63, pattern=NAME_PATTERN)):
    try:
        return {"alerts": monitoring.firing_alerts(namespace)}
    except (OSError, ValueError) as error:
        log.warning("Alertmanager call failed: %s", error)
        raise HTTPException(502, "Could not reach Alertmanager") from error

@app.get("/trends")
def get_trends(
    namespace: str = Query(default="demo", max_length=63, pattern=NAME_PATTERN),
    hours: int = Query(default=1, ge=1, le=24),
):
    try:
        return monitoring.trends(namespace, hours)
    except (OSError, ValueError, KeyError) as error:
        log.warning("Prometheus call failed: %s", error)
        raise HTTPException(502, "Could not reach Prometheus") from error

@app.get("/incidents/{namespace}/{pod}")
def incident(
    namespace: str = Path(max_length=63, pattern=NAME_PATTERN),
    pod: str = Path(max_length=253, pattern=NAME_PATTERN),
):
    """A link to the pod's Slack channel, if an alert has opened one."""
    if not slack.enabled():
        return {"url": None}
    try:
        channel = slack.find_channel(slack.channel_name(namespace, pod))
    except slack.SlackError as error:
        log.warning("Slack lookup failed: %s", error)
        raise HTTPException(502, "Could not ask Slack") from error
    return {"url": f"https://slack.com/app_redirect?channel={channel}" if channel else None}


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    namespace: str = Field(default="demo", max_length=63, pattern=NAME_PATTERN)
    pod: str | None = Field(default=None, max_length=253, pattern=NAME_PATTERN)


def diagnose(api, body: Question) -> dict:
    """Used by both a person asking and an automatic alert."""
    evidence_text = cluster.collect_evidence(api, body.namespace, body.pod)
    found = runbooks.search(f"{body.question}\n{evidence_text}")
    result = {"answer": None, "report": None, "runbooks": [name for name, _ in found], "evidence": evidence_text}

    outcome = "model_off"
    if llm.model_enabled():
        notes = "\n\n".join(text for _, text in found) or "No matching runbook."
        prompt = f"{report.FORMAT}\n\nQuestion: {body.question}\n\nRunbooks:\n{notes}\n\nEvidence:\n{evidence_text}"
        try:
            with MODEL_SECONDS.time():
                result["answer"] = llm.ask_model(prompt)
            result["report"] = report.parse(result["answer"])
            outcome = "answered"
        except llm.ModelError as error:
            log.warning("Model call failed: %s", error)
            result["model_error"] = str(error)[:200]
            outcome = "model_error"

    DIAGNOSES.labels(outcome=outcome).inc()
    return result


@app.post("/ask")
def ask(body: Question, api=Depends(get_api)):
    try:
        return diagnose(api, body)
    except ApiException as error:
        raise HTTPException(error.status or 502, f"Kubernetes API: {error.reason}") from error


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

@app.get("/tickets")
def list_tickets():
    if not jira.enabled():
        raise HTTPException(503, "Jira is not configured")
    try:
        return {"tickets": jira.recent_tickets()}
    except (OSError, ValueError, KeyError) as error:
        log.warning("Jira call failed: %s", error)
        raise HTTPException(502, "Could not read Jira tickets") from error


class AlertLabels(BaseModel):
    namespace: str = Field(max_length=63, pattern=NAME_PATTERN)
    pod: str = Field(max_length=253, pattern=NAME_PATTERN)


class Alert(BaseModel):
    status: str
    labels: AlertLabels


class Alerts(BaseModel):
    alerts: list[Alert] = Field(max_length=20)


def file_ticket(api, namespace: str, pod: str) -> None:
    question = Question(question=f"Why is pod {pod} failing?", namespace=namespace, pod=pod)
    try:
        result = diagnose(api, question)
        details = "\n\n".join(part for part in (result["answer"], result["evidence"]) if part)
        url = jira.create_ticket(f"[{namespace}] {pod} is failing"[:200], details[:30000])
        log.warning("Created ticket %s", url)
    except (ApiException, URLError) as error:
        log.warning("Could not file a ticket for %s/%s: %s", namespace, pod, error)
        return

    if slack.enabled():
        open_slack_incident(api, question, result, url)


def open_slack_incident(api, question: Question, result: dict, ticket_url: str) -> None:
    namespace, pod = question.namespace, question.pod
    diagnosis = result["answer"] or "No AI diagnosis. See the ticket for the evidence."
    messages = [f":rotating_light: *{namespace}/{pod} is failing*\nTicket: {ticket_url}\n\n{diagnosis}"]
    for name, text in runbooks.search(f"{question.question}\n{result['evidence']}")[:1]:
        messages.append(f":books: *Runbook: {name}*\n{text}")
    try:
        slack.open_incident(namespace, pod, cluster.pod_owner(api, namespace, pod), messages)
    except (ApiException, slack.SlackError) as error:
        log.warning("Could not open a Slack incident for %s/%s: %s", namespace, pod, error)


@app.post("/alerts", status_code=202)
def receive_alerts(body: Alerts, background: BackgroundTasks, api=Depends(get_api)):
    """Alertmanager calls this. Reply at once and do the slow work afterwards."""
    if not jira.enabled():
        raise HTTPException(503, "Jira is not configured")
    accepted = 0
    for alert in body.alerts:
        namespace, pod = alert.labels.namespace, alert.labels.pod
        if alert.status == "firing":
            background.add_task(file_ticket, api, namespace, pod)
            accepted += 1
        elif alert.status == "resolved" and slack.enabled():
            background.add_task(close_incident, namespace, pod)
            accepted += 1
    return {"accepted": accepted}

def close_incident(namespace: str, pod: str) -> None:
    try:
        incident = slack.read_incident(namespace, pod)
        if incident is None:
            return
        channel, transcript = incident
        slack.post(channel, f":white_check_mark: *{namespace}/{pod} has recovered.*")
        if llm.model_enabled():
            prompt = (
                "The incident is over. Write a short final report: what happened, root cause, "
                "how it was fixed (if the channel doesn't say, state that it isn't recorded), "
                "and how to prevent it.\n\nIncident channel:\n" + redact.mask(transcript)
            )
            slack.post(channel, ":memo: *Final report*\n" + llm.ask_model(prompt))
    except (slack.SlackError, llm.ModelError) as error:
        log.warning("Could not close the incident for %s/%s: %s", namespace, pod, error)