from kubernetes import client, config
from app import redact

LOG_LINES = 50


def make_api() -> client.CoreV1Api:
    """Use the pod's ServiceAccount inside a cluster, or kubeconfig on your PC."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.CoreV1Api()


def is_unhealthy(pod) -> bool:
    if pod.status.phase == "Succeeded":
        return False
    statuses = pod.status.container_statuses or []
    return pod.status.phase != "Running" or not statuses or not all(s.ready for s in statuses)


def describe_state(state) -> str:
    if state is None:
        return "unknown"
    if state.waiting:
        return f"waiting: {state.waiting.reason} {state.waiting.message or ''}".strip()
    if state.terminated:
        return f"terminated: {state.terminated.reason} (exit code {state.terminated.exit_code})"
    return "running" if state.running else "unknown"


def pod_report(api, namespace: str, pod) -> str:
    name = pod.metadata.name
    lines = [f"Pod {namespace}/{name}", f"Phase: {pod.status.phase}"]

    for status in pod.status.container_statuses or []:
        lines.append(f"Container {status.name}: image={status.image} restarts={status.restart_count}")
        lines.append(f"  now: {describe_state(status.state)}")
        if status.last_state and status.last_state.terminated:
            lines.append(f"  before: {describe_state(status.last_state)}")

    events = api.list_namespaced_event(namespace, field_selector=f"involvedObject.name={name}")
    for event in events.items[-10:]:
        lines.append(f"Event {event.type} {event.reason}: {event.message}")

    for container in pod.spec.containers:
        # A crashed container's useful output is in its previous run; a container that
        # is running but not ready has only current logs.
        for previous in (True, False):
            try:
                log = api.read_namespaced_pod_log(
                    name, namespace, container=container.name, tail_lines=LOG_LINES, previous=previous
                )
            except client.ApiException:
                continue
            if log and not log.startswith("unable to retrieve container logs"):
                label = "previous run" if previous else "current run"
                lines.append(f"Logs from {container.name} ({label}):\n{log.strip()}")
                break

    return redact.mask("\n".join(lines))


def collect_evidence(api, namespace: str, pod_name: str | None = None) -> str:
    if pod_name:
        return pod_report(api, namespace, api.read_namespaced_pod(pod_name, namespace))

    unhealthy = [p for p in api.list_namespaced_pod(namespace).items if is_unhealthy(p)]
    if not unhealthy:
        return f"No unhealthy pods in namespace {namespace}."
    return "\n\n".join(pod_report(api, namespace, p) for p in unhealthy[:5])

def pod_owner(api, namespace: str, pod_name: str) -> str | None:
    """The Slack member ID of whoever is responsible for this pod."""
    pod = api.read_namespaced_pod(pod_name, namespace)
    return (pod.metadata.annotations or {}).get("kube-medic/owner")

def pod_summary(pod) -> dict:
    """The few facts a pod card needs."""
    statuses = pod.status.container_statuses or []
    status = pod.status.phase
    # "Running" can hide a crashing container, so prefer the container's reason
    for s in statuses:
        problem = s.state.waiting or s.state.terminated
        if problem and problem.reason:
            status = problem.reason
    return {
        "name": pod.metadata.name,
        "status": status,
        "restarts": sum(s.restart_count for s in statuses),
        "healthy": not is_unhealthy(pod),
    }


def list_pods(api, namespace: str) -> list[dict]:
    return [pod_summary(pod) for pod in api.list_namespaced_pod(namespace).items]


def make_apps_api() -> client.AppsV1Api:
    """Deployments live in the 'apps' API, but use the same login as make_api()."""
    make_api()
    return client.AppsV1Api()


def deployment_summary(deployment) -> dict:
    return {
        "name": deployment.metadata.name,
        "ready": deployment.status.ready_replicas or 0,
        "desired": deployment.spec.replicas or 0,
        "image": deployment.spec.template.spec.containers[0].image,
    }


def list_deployments(apps, namespace: str) -> list[dict]:
    return [deployment_summary(d) for d in apps.list_namespaced_deployment(namespace).items]