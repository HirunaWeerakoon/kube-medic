# kube-medic

![CI](https://github.com/HirunaWeerakoon/kube-medic/actions/workflows/ci.yml/badge.svg)

![Python](https://img.shields.io/badge/Python_3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?logo=kubernetes&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-7B42BC?logo=terraform&logoColor=white)
![AWS EKS](https://img.shields.io/badge/AWS_EKS-FF9900?logo=amazoneks&logoColor=white)
![AWS ECR](https://img.shields.io/badge/AWS_ECR-FF9900?logo=amazonwebservices&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white)
![Helm](https://img.shields.io/badge/Helm-0F1689?logo=helm&logoColor=white)
![Trivy](https://img.shields.io/badge/Trivy-1904DA?logo=aquasecurity&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Jira](https://img.shields.io/badge/Jira-0052CC?logo=jira&logoColor=white)
![Slack](https://img.shields.io/badge/Slack-4A154B?logo=slack&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)

**An AI SRE agent for Kubernetes.** When a pod starts failing, kube-medic reads the cluster (read-only), asks an AI model for the root cause and a fix, opens a Jira ticket and a Slack incident channel, and writes a final report when the pod recovers. A web dashboard shows the health of the cluster and lets you ask the agent questions yourself.

It runs on AWS EKS, is built with Terraform, and is deployed by a GitHub Actions pipeline that never stores an AWS key.

[![Watch the demo](https://img.youtube.com/vi/1r7ZKQKkQ8Y/maxresdefault.jpg)](https://youtu.be/1r7ZKQKkQ8Y)

*Click the picture to watch the demo on YouTube.*

| Dashboard overview | Diagnosis with evidence |
|---|---|
| ![Overview](docs/images/overview.jpg) | ![Diagnosis](docs/images/diagnose.jpg) |

![Slack incident channel with the recovery message and final report](docs/images/slack.png)

## Contents

- [What it does](#what-it-does)
- [How an incident flows](#how-an-incident-flows)
- [Architecture](#architecture)
- [The dashboard](#the-dashboard)
- [Security decisions](#security-decisions)
- [Tech stack](#tech-stack)
- [Run it locally](#run-it-locally)
- [Deploy it to AWS](#deploy-it-to-aws)
- [API](#api)
- [Cost and cleanup](#cost-and-cleanup)
- [Limitations and next steps](#limitations-and-next-steps)

## What it does

- **Detects** failing pods (`CrashLoopBackOff`, `ImagePullBackOff`, `ErrImagePull`) with a Prometheus alert.
- **Collects evidence**: pod status, restart counts, events and the last log lines, with secrets masked before anything is sent to the AI.
- **Diagnoses** with an AI model (Google Gemini, with Amazon Bedrock as a fallback). The answer is split into *root cause*, *fix* and *prevention*, and the evidence is always shown next to it.
- **Matches runbooks**: short Markdown guides in [runbooks/](runbooks) for crash loops, image pull errors and out-of-memory kills are added to the AI prompt and to Slack.
- **Opens a Jira ticket** with the diagnosis and the evidence.
- **Opens a Slack incident channel** (`#inc-<namespace>-<pod>`), invites the person responsible (set with the pod annotation `kube-medic/owner`), and posts the diagnosis and runbook.
- **Closes the loop**: when the alert resolves it posts "recovered" and an AI-written final report built from what the team said in the channel.
- **Never changes the cluster.** The agent only has read access.

## How an incident flows

1. A pod in the `demo` namespace fails. Prometheus (through kube-state-metrics) sees it waiting in `CrashLoopBackOff`, `ImagePullBackOff` or `ErrImagePull`.
2. The alert rule [`KubeMedicPodFailing`](k8s/alerts.yaml) fires after one minute.
3. Alertmanager groups it by namespace and pod and calls the agent's webhook, `POST /alerts`. The agent answers at once (`202`) and does the slow work in the background.
4. The agent reads the pod's status, events and logs, masks secrets, finds a matching runbook and asks the AI.
5. It creates the Jira ticket, then the Slack channel with the diagnosis and the runbook, and invites the pod's owner.
6. When the pod recovers, Alertmanager sends a *resolved* notification. The agent posts "recovered" and a final report.

## Architecture

```mermaid
flowchart LR
    Dev["Developer"] -->|git push| GH["GitHub Actions"]
    GH -->|"OIDC login, push image"| ECR[("Amazon ECR")]
    GH -->|"kubectl apply"| EKS

    subgraph EKS["AWS EKS cluster"]
        direction LR
        Apps["Monitored apps<br/>(namespace demo)"] -->|metrics| Prom["Prometheus"]
        Prom -->|"rule fires"| AM["Alertmanager"]
        AM -->|"webhook /alerts"| Agent["kube-medic agent"]
        Agent -->|"read-only: status, events, logs"| Apps
        UI["Web dashboard"] --> Agent
    end

    Agent -->|"root cause and fix"| AI["Gemini"]
    Agent -->|"ticket"| Jira["Jira"]
    Agent -->|"incident channel"| Slack["Slack"]
    User["Operator"] -->|"HTTP, allowed IP only"| UI
```

**Infrastructure** is created by Terraform in [infra/](infra): a VPC with public and private subnets and a NAT gateway, an EKS cluster (Kubernetes 1.37), one managed node group, the IAM roles, the EKS Pod Identity add-on, and the access entry that lets the GitHub pipeline deploy.

**Inside the cluster**: the agent runs in the `kube-medic` namespace. The kube-prometheus-stack Helm chart provides Prometheus, Alertmanager and kube-state-metrics, configured by [k8s/monitoring-values.yaml](k8s/monitoring-values.yaml).

## The dashboard

A single page served by the agent itself ([app/static/index.html](app/static/index.html)). It has no framework and no build step. It refreshes every 5 seconds, can be paused, and has a dark mode.

| Section | What it shows |
|---|---|
| **Overview** | Pod counts with change pills, a failing-pods chart from Prometheus, an insight card, a pod map, restarts per pod, a health gauge, and the agent's own activity read from `/metrics` |
| **Trends** | Failing pods and total restarts over 1, 6 or 24 hours |
| **Alerts** | What Alertmanager is firing right now |
| **Pods** | Every pod with a status chip and a one-click diagnosis |
| **Deployments** | Ready versus desired replicas and the running image |
| **Diagnose** | Ask a question: root cause, fix, prevention, a terminal-style evidence view, **Create Jira ticket** and **Open Slack incident channel** |
| **Tickets** | The newest tickets in the Jira project |
| **History** | Your recent questions, stored in the browser only |

Text from the cluster (logs, ticket titles) is always inserted with `textContent`, never as HTML, so a malicious log line cannot run script in the page.

## Security decisions

| Decision | Why |
|---|---|
| **Read-only access.** A namespace-scoped `Role` allows only `get` and `list` on pods, logs, events and deployments. It cannot read Secrets. | The agent can look but never touch, even if it is tricked. |
| **Secrets are masked before the AI sees them.** [app/redact.py](app/redact.py) hides bearer tokens, URL logins, `password=` style values and key formats for AWS, Google, Slack, Jira and GitHub. | Logs often contain secrets, and the AI is an outside service. |
| **Logs are treated as data, not instructions.** The system prompt says so, and the agent cannot change anything even if a log line tries to give orders. | Defence against prompt injection. |
| **No AWS keys anywhere.** GitHub logs in to AWS with short-lived OIDC tokens, and the app uses EKS Pod Identity. | There is nothing to leak or rotate. |
| **Supply chain.** Every GitHub Action is pinned to a commit SHA, the image is scanned with Trivy (critical and high findings fail the build), and ECR tags are immutable. | A moved tag or a vulnerable image cannot slip into production. |
| **Hardened container.** Non-root user, read-only root filesystem, all Linux capabilities dropped, no privilege escalation, default seccomp profile. | Limits what a compromised process can do. |
| **Tokens live in Kubernetes Secrets** created by hand. They are never in Git, and `.env`, `*.tfstate` and `*.tfvars` are ignored. | Keeps credentials out of the repository and its history. |
| **The public load balancer only accepts one IP** (`loadBalancerSourceRanges`). | The dashboard has no login, so the network is the protection. |
| **Errors from the AI are hidden from the browser** and logged on the server. | Raw errors can reveal internal names and account details. Found by CodeQL code scanning. |
| **CodeQL scanning and tests on every change.** | Problems are found before they are deployed. |

## Tech stack

| Area | Tools |
|---|---|
| App | Python 3.13, FastAPI, Uvicorn, the Kubernetes Python client, prometheus-client |
| AI | Google Gemini (default), Amazon Bedrock Nova Lite (fallback) |
| Containers | Docker, Amazon ECR |
| Orchestration | Kubernetes on Amazon EKS |
| Infrastructure as code | Terraform |
| CI/CD | GitHub Actions, Trivy, OIDC to AWS |
| Observability | kube-prometheus-stack (Prometheus, Alertmanager, kube-state-metrics) |
| Integrations | Jira Cloud REST API, Slack Web API |
| Tests | pytest, with fakes for Kubernetes, Jira, Slack and the AI |

## Run it locally

You need Python 3.13 and a working `kubectl` context. The app uses your kubeconfig when it is not inside a cluster.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m uvicorn app.main:app --port 8080
```

Open `http://localhost:8080`. Everything is optional. The page and pod views work with just a cluster, and each integration turns on when its settings exist:

| Setting | Turns on |
|---|---|
| `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`) | AI diagnoses. Without it the app falls back to Bedrock. Set `MODEL_ID=none` to switch the AI off. |
| `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT` | Creating and listing Jira tickets |
| `SLACK_BOT_TOKEN` | Incident channels and reports |
| `PROMETHEUS_URL`, `ALERTMANAGER_URL` | Trends and Alerts. These default to the in-cluster addresses, so port-forward them when running locally. |

Enter tokens with `Read-Host` so they never land in your shell history or in a file.

## Deploy it to AWS

**Once, by hand:** an ECR repository named `kube-medic` (immutable tags), a GitHub OIDC identity provider, and an IAM role `kube-medic-github` that GitHub can assume to push images and describe the cluster. Set that role's ARN as the repository variable `AWS_ROLE_ARN`.

```powershell
# 1. Infrastructure (about 15 minutes)
terraform -chdir=infra init
terraform -chdir=infra apply
aws eks update-kubeconfig --name kube-medic --region us-east-1

# 2. Monitoring stack
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install monitoring prometheus-community/kube-prometheus-stack `
  --namespace monitoring --create-namespace -f k8s/monitoring-values.yaml

# 3. The agent, its permissions, its metrics and its alert rule
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/rbac.yaml
kubectl apply -f k8s/servicemonitor.yaml
kubectl apply -f k8s/alerts.yaml
kubectl apply -f k8s/deployer-rbac.yaml

# 4. Secrets (values come from environment variables you set with Read-Host)
kubectl create secret generic jira   -n kube-medic --from-literal=JIRA_URL=$env:JIRA_URL --from-literal=JIRA_EMAIL=$env:JIRA_EMAIL --from-literal=JIRA_API_TOKEN=$env:JIRA_API_TOKEN --from-literal=JIRA_PROJECT=$env:JIRA_PROJECT
kubectl create secret generic gemini -n kube-medic --from-literal=GEMINI_API_KEY=$env:GEMINI_API_KEY
kubectl create secret generic slack  -n kube-medic --from-literal=SLACK_BOT_TOKEN=$env:SLACK_BOT_TOKEN
```

After that, every push to `main` is deployed by the pipeline:

```
test (pytest) -> build image + Trivy scan -> push to ECR (tag = commit SHA) -> kubectl apply + rollout check
```

The deploy job skips itself when no cluster exists, so the pipeline stays green while the infrastructure is switched off. [deploy.ps1](deploy.ps1) does the same deploy by hand.

**Try it.** Create a broken pod and watch the whole flow:

```powershell
kubectl run payments-api -n demo --image=busybox:1.36 -- sh -c "echo 'ERROR: PAYMENT_API_URL is not set'; exit 1"
kubectl annotate pod payments-api -n demo kube-medic/owner=<SLACK_MEMBER_ID>
```

Within about three minutes there is a Jira ticket and a Slack channel. Delete the pod to see the recovery message and the final report. [k8s/broken-pods.yaml](k8s/broken-pods.yaml) has three more ready-made failures.

**To reach the dashboard**, either use `kubectl port-forward svc/kube-medic -n kube-medic 8080:80`, or apply [k8s/public-service.yaml](k8s/public-service.yaml) after replacing `YOUR_IP` with your own address. Never commit your real IP.

## API

| Method and path | Purpose |
|---|---|
| `GET /healthz` | Liveness and readiness |
| `GET /metrics` | Prometheus metrics: `kube_medic_diagnoses_total{outcome}` and `kube_medic_model_seconds` |
| `GET /pods?namespace=` | Pod name, status, restarts, health |
| `GET /deployments?namespace=` | Ready and desired replicas and image |
| `GET /evidence/{namespace}?pod=` | The masked evidence the AI would see |
| `POST /ask` | Question in, `{answer, report, runbooks, evidence}` out |
| `GET /alerts?namespace=` | Firing alerts from Alertmanager |
| `POST /alerts` | Webhook Alertmanager calls to start an incident |
| `GET /trends?namespace=&hours=` | History from Prometheus |
| `GET /tickets`, `POST /tickets` | List and create Jira tickets |
| `GET /incidents/{namespace}/{pod}` | Link to the pod's Slack channel, if one exists |

All names are validated against the Kubernetes naming pattern before use, which also stops query injection into Prometheus.

## Cost and cleanup

Running everything costs roughly **$6.50 a day** on AWS: the EKS control plane, one `m7i-flex.large` node, a NAT gateway and a load balancer. This project is meant to be switched on while it is needed and destroyed afterwards.

Order matters when cleaning up:

```powershell
# 1. The load balancer was created by Kubernetes, not Terraform. Remove it first,
#    or it blocks the network from being deleted.
kubectl delete svc kube-medic-public -n kube-medic
# 2. Everything Terraform built
terraform -chdir=infra destroy
```

Then delete the ECR repository and the OIDC role created by hand, revoke the Jira, Gemini and Slack tokens, and check AWS Billing the next day.

## Limitations and next steps

- **No login on the dashboard.** The IP allow-list protects it, and traffic is plain HTTP. For production: a domain, HTTPS (ACM), the AWS Load Balancer Controller and a login such as Cognito.
- **One replica and one watched namespace.** Monitoring more namespaces needs a `Role` in each one, or a `ClusterRole`.
- **Terraform state is local.** A team would use an S3 backend with locking.
- **Repeated alerts can create repeated tickets** when Alertmanager regroups. The next step is to look for an open ticket for the pod first.
- **The AI can be wrong.** That is why the evidence is always shown beside the answer, and why the agent can only read.
- **The page polls every 5 seconds.** Kubernetes watches would be more efficient.
