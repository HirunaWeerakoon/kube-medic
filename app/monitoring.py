import json
import os
import urllib.parse
import urllib.request
import time

PROMETHEUS = os.getenv("PROMETHEUS_URL", "http://monitoring-kube-prometheus-prometheus.monitoring.svc:9090")

# Inside the cluster this is a Service name. On your PC, set ALERTMANAGER_URL to a port-forward.
ALERTMANAGER = os.getenv("ALERTMANAGER_URL", "http://monitoring-kube-prometheus-alertmanager.monitoring.svc:9093")


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)


def firing_alerts(namespace: str) -> list[dict]:
    """Alerts that are firing right now, as Alertmanager reports them."""
    query = urllib.parse.urlencode({"active": "true", "silenced": "false", "inhibited": "false"})
    alerts = get_json(f"{ALERTMANAGER}/api/v2/alerts?{query}")
    return [
        {
            "name": alert["labels"].get("alertname"),
            "namespace": namespace,
            "pod": alert["labels"].get("pod"),
            "severity": alert["labels"].get("severity"),
            "since": alert["startsAt"],
        }
        for alert in alerts
        if alert["labels"].get("namespace") == namespace
    ]

def query_range(query: str, hours: int) -> list[list[float]]:
    """Run a PromQL query over the last N hours. Returns [[unix seconds, value], ...]."""
    end = time.time()
    params = urllib.parse.urlencode(
        {"query": query, "start": end - hours * 3600, "end": end, "step": hours * 60}  # about 60 points
    )
    result = get_json(f"{PROMETHEUS}/api/v1/query_range?{params}")["data"]["result"]
    # Prometheus sends every number as text, such as "3"
    return [[float(when), float(value)] for when, value in result[0]["values"]] if result else []


def trends(namespace: str, hours: int) -> dict:
    # "or vector(0)" gives a flat line at zero instead of no data when nothing is failing
    failing = (
        f'sum(kube_pod_container_status_waiting_reason{{namespace="{namespace}",'
        f'reason=~"CrashLoopBackOff|ImagePullBackOff|ErrImagePull"}}) or vector(0)'
    )
    restarts = f'sum(kube_pod_container_status_restarts_total{{namespace="{namespace}"}}) or vector(0)'
    return {"failing": query_range(failing, hours), "restarts": query_range(restarts, hours)}