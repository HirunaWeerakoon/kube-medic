from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from kubernetes.client.exceptions import ApiException

from app import cluster

# Kubernetes names: lowercase letters, digits, dashes and dots.
NAME_PATTERN = r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$"

app = FastAPI()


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