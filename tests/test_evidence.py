from types import SimpleNamespace as Obj

from fastapi.testclient import TestClient

from app import cluster, main


def crashing_pod():
    state = Obj(waiting=Obj(reason="CrashLoopBackOff", message=None), terminated=None, running=None)
    status = Obj(name="app", image="busybox", restart_count=3, ready=False, state=state, last_state=None)
    return Obj(
        metadata=Obj(name="crash-on-start"),
        status=Obj(phase="Running", container_statuses=[status]),
        spec=Obj(containers=[Obj(name="app")]),
    )


class FakeApi:
    def list_namespaced_pod(self, namespace):
        return Obj(items=[crashing_pod()])

    def read_namespaced_pod(self, name, namespace):
        return crashing_pod()

    def list_namespaced_event(self, namespace, field_selector):
        return Obj(items=[])

    def read_namespaced_pod_log(self, name, namespace, **kwargs):
        return "ERROR: DATABASE_URL is not set"


def test_evidence_contains_state_and_logs():
    report = cluster.collect_evidence(FakeApi(), "demo")
    assert "CrashLoopBackOff" in report
    assert "DATABASE_URL" in report


def test_endpoint_returns_evidence():
    main.app.dependency_overrides[main.get_api] = FakeApi
    try:
        response = TestClient(main.app).get("/evidence/demo?pod=crash-on-start")
    finally:
        main.app.dependency_overrides.clear()
    assert response.status_code == 200
    assert "DATABASE_URL" in response.json()["evidence"]


def test_endpoint_rejects_bad_pod_name():
    main.app.dependency_overrides[main.get_api] = FakeApi
    try:
        response = TestClient(main.app).get("/evidence/demo?pod=x,y=z")
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 422

def test_pods_lists_status_and_restarts():
    main.app.dependency_overrides[main.get_api] = FakeApi
    try:
        response = TestClient(main.app).get("/pods?namespace=demo")
    finally:
        main.app.dependency_overrides.clear()
    assert response.json()["pods"] == [
        {"name": "crash-on-start", "status": "CrashLoopBackOff", "restarts": 3, "healthy": False}
    ]

def test_deployments_show_ready_and_desired():
    template = Obj(spec=Obj(containers=[Obj(image="shop/web:1")]))
    web = Obj(metadata=Obj(name="web"), spec=Obj(replicas=3, template=template), status=Obj(ready_replicas=None))

    class FakeApps:
        def list_namespaced_deployment(self, namespace):
            return Obj(items=[web])

    main.app.dependency_overrides[main.get_apps_api] = FakeApps
    try:
        response = TestClient(main.app).get("/deployments?namespace=demo")
    finally:
        main.app.dependency_overrides.clear()
    assert response.json()["deployments"] == [{"name": "web", "ready": 0, "desired": 3, "image": "shop/web:1"}]