<div align="center">

# ☁️ Student Registration System on AWS EKS

**A full-stack cloud deployment with Kubernetes, persistent storage, autoscaling and observability.**

![AWS](https://img.shields.io/badge/AWS-Cloud-FF9900?logo=amazonwebservices&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-1.35-326CE5?logo=kubernetes&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Containers-2496ED?logo=docker&logoColor=white)
![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=black)
![Spring Boot](https://img.shields.io/badge/Spring_Boot-3.3.5-6DB33F?logo=springboot&logoColor=white)
![MariaDB](https://img.shields.io/badge/MariaDB-10.11-003545?logo=mariadb&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-Monitoring-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-Dashboards-F46800?logo=grafana&logoColor=white)

**Cloud & DevOps portfolio project · Mukit Shaikh**

[Architecture](#architecture) · [Technology stack](#technology-stack) · [Deployment](#deployment-roadmap) · [Monitoring](#monitoring--observability) · [Live demo](#live-demonstration) · [Screenshots](#project-screenshots)

</div>

---

## Project overview

This project demonstrates how a React student registration application and a Java Spring Boot REST API can be deployed on AWS using Amazon EKS. Students can register, view and delete records, while MariaDB persists the data on Amazon EBS storage. Kubernetes manages backend replicas, and Prometheus and Grafana provide infrastructure and application visibility.

The objective is to understand the complete lifecycle of a cloud application: building container images, deploying workloads, connecting services, configuring DNS, scaling under load, monitoring performance and managing resources responsibly.

> **Project status:** Application deployment, persistence, HPA scaling and application metric scraping were demonstrated. Email alert delivery is still being configured and has not been verified. This is a learning environment, not a production-ready service.

| Deployment highlights | Configuration |
|---|---|
| AWS region | `us-east-1` |
| EKS cluster | `studentapp-cluster` · Kubernetes 1.35 |
| Worker nodes | 2 × `m7i-flex.large` across two availability zones |
| Backend scaling | 2–5 replicas · CPU target 50% of requests |
| Persistent storage | 5 GiB database + 17 GiB monitoring PVCs |
| Backend release | ECR image `v2`, with Actuator and Micrometer |
| Observability | Prometheus, Grafana, Alertmanager |

## Architecture

```mermaid
flowchart TB
    U[User browser] --> DNS[Amazon Route 53]
    DNS --> S3[S3 static website: React]
    U -->|HTTP API :8080| LB[Classic Load Balancer]
    DNS -. API DNS .-> LB
    ECR[Amazon ECR: backend v2] -. Image pull .-> B
    subgraph EKS[Amazon EKS - us-east-1]
      LB --> SVC[Backend Service]
      SVC --> B[Spring Boot Deployment: 2-5 pods]
      B --> DB[MariaDB Service :3306]
      DB --> STS[MariaDB StatefulSet: 1 pod]
      STS --> PVC[5 GiB PVC]
      MS[Metrics Server] --> HPA[HPA: CPU 50%]
      HPA -. Scales .-> B
      B -->|Actuator :8081| MET[Internal metrics Service]
      P[Prometheus] -->|ServiceMonitor scrape| MET
      P --> G[Grafana dashboards]
      P --> A[Alertmanager]
    end
    PVC --> EBS[Encrypted gp3 EBS]
    A -. Email integration pending .-> EMAIL[Gmail SMTP]
    classDef cloud fill:#fff2d6,stroke:#d97706,color:#452a00
    classDef app fill:#e0efff,stroke:#326ce5,color:#102c55
    classDef obs fill:#dcfce7,stroke:#16a34a,color:#14532d
    class DNS,S3,LB,ECR,EBS cloud
    class B,SVC,DB,STS,PVC,HPA,MS,MET app
    class P,G,A,EMAIL obs
```

<details>
<summary>View original conceptual architecture illustration</summary>

![Conceptual architecture illustration](docs/architecture-overview.png)

The illustration is conceptual; the Mermaid diagram and configuration table above reflect the actual deployment. The original illustration differs in load balancer type, instance type, VPC range and storage labels.

</details>

### How a registration request works

1. Route 53 resolves the frontend domain and the browser downloads React files from S3.
2. React sends an API request directly to the backend load balancer on port 8080.
3. The Kubernetes Service routes the request to a ready Spring Boot pod.
4. Spring Boot connects to MariaDB through its internal ClusterIP Service.
5. MariaDB stores the record on its persistent EBS-backed volume.
6. The API returns the result to the browser; Prometheus independently scrapes application metrics.

## Technology stack

| Component | Technology | Why it is used |
|---|---|---|
| Frontend | React, Vite, S3 | Build and serve static web assets |
| Backend | Java 17, Spring Boot, Maven | REST APIs and business logic |
| Containers | Docker | Package the backend consistently |
| Registry | Amazon ECR | Store versioned container images |
| Orchestration | Amazon EKS, Kubernetes | Manage workloads and replacement pods |
| Networking | VPC, Services, Classic ELB | Connect components and distribute requests |
| Database | MariaDB, StatefulSet | Persistent relational data |
| Storage | EBS CSI, gp3, PVC | Provision persistent disk storage |
| DNS | Route 53 | Map custom hostnames to AWS endpoints |
| Scaling | Metrics Server, HPA | Adjust backend replicas according to CPU |
| Monitoring | Prometheus, ServiceMonitor | Collect infrastructure and application metrics |
| Visualization | Grafana | Display operational dashboards |
| Alert routing | Alertmanager | Group and deliver configured notifications |
| Source control | Git, GitHub | Track source, manifests and documentation |

## Deployment roadmap

```mermaid
flowchart LR
    A[Clone source] --> B[Docker build]
    B --> C[Push to ECR]
    C --> D[Create EKS]
    D --> E[Storage and database]
    E --> F[Backend and HPA]
    F --> G[S3 and DNS]
    G --> H[Monitoring]
    H --> I[Test and document]
```

| Phase | Implementation | Purpose |
|---|---|---|
| 1 | AWS CLI, WSL, Docker, kubectl, eksctl | Prepare the administration environment |
| 2 | Multi-stage Docker build and ECR push | Package and publish backend |
| 3 | EKS managed node group | Run Kubernetes workloads |
| 4 | EBS CSI, StorageClass, PVC, Secret, StatefulSet | Deploy persistent MariaDB |
| 5 | Deployment, Service, HPA | Expose and scale backend |
| 6 | Vite build, S3 website, Route 53 | Publish frontend and DNS |
| 7 | Helm kube-prometheus-stack | Install observability stack |
| 8 | Actuator, Micrometer, ServiceMonitor | Collect JVM and HTTP metrics |
| 9 | Grafana dashboards and load testing | Demonstrate scaling and visibility |
| 10 | Alertmanager SMTP integration | In progress; delivery not verified |

**Detailed commands:** [Deployment guide](docs/deployment-guide.md) · [Backend v2 and operations](docs/release-v2.md) · [Architecture notes](docs/architecture.md)

The deployment guide preserves the original v1 implementation history; use the v2 supplement for instrumentation and the final backend release. Do not recreate existing AWS resources simply to demonstrate the application.

## Repository structure

```text
.
├── backend/                     # Spring Boot source and Dockerfile
├── frontend/                    # React source and Vite configuration
├── k8s/
│   ├── sc.yaml                  # EBS gp3 StorageClass
│   ├── pvc.yaml                 # Database persistent storage
│   ├── sts.yaml                 # MariaDB StatefulSet
│   ├── db-svc.yaml              # Internal database Service
│   ├── backend.yaml             # Backend Deployment, Service, HPA
│   └── metrics-svc.yaml         # Internal metrics endpoint
├── monitoring/
│   ├── monitoring-values.yaml   # Helm configuration
│   ├── studentapp-servicemonitor.yaml
│   ├── create-dashboard.py
│   └── create-app-dashboard.py
├── docs/                        # Architecture and deployment guides
├── screenshots/eks/             # Deployment evidence
└── README.md
```

Key files shown; additional historical files may exist.

## Monitoring & observability

```mermaid
flowchart LR
    K[Kubernetes and node metrics] --> P[Prometheus]
    B[Spring Boot Actuator :8081] --> P
    P --> G[Grafana]
    P --> R[Alert rule evaluation]
    R --> A[Alertmanager]
    A -. Pending verification .-> E[Email]
```

| Layer | Metrics and signals |
|---|---|
| Infrastructure | Node readiness, CPU, memory, pod restarts, PVC usage |
| Kubernetes | Deployment replicas, HPA status, database readiness |
| Application | HTTP request rate, error rate, latency, JVM heap, threads |
| Database connection pool | Hikari active, idle and pending connections |
| Alerting | Existing stack rules; custom email routing in progress |

Prometheus scrapes the backend through an internal Service on port 8081. The public load balancer exposes only the application port 8080. Both backend scrape targets were verified UP on 12 December 2026.

## Live demonstration

### 1. Connect to the existing cluster

```bash
aws eks update-kubeconfig --name studentapp-cluster --region us-east-1
export KUBECONFIG=/root/.kube/config
/snap/bin/kubectl get nodes
/snap/bin/kubectl get pods,svc,hpa,pvc -n default
/snap/bin/kubectl get pods -n monitoring
```

The explicit kubectl path avoids a conflicting WSL shell alias. Adapt it to your installation.

### 2. Open monitoring tools

Run each command in a separate terminal and keep it open.

```bash
/snap/bin/kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

```bash
/snap/bin/kubectl port-forward -n monitoring --address 127.0.0.1 pod/prometheus-monitoring-kube-prometheus-prometheus-0 9091:9090
```

```bash
/snap/bin/kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-kube-prometheus-alertmanager 9093:9093
```

| Interface | Local URL |
|---|---|
| Infrastructure dashboard | [Grafana](http://localhost:3000/d/studentapp-eks-automated) |
| Application dashboard | [Grafana](http://localhost:3000/d/studentapp-application-monitoring) |
| Prometheus | [Query](http://127.0.0.1:9091/query) · [Targets](http://127.0.0.1:9091/targets) · [Alerts](http://127.0.0.1:9091/alerts) |
| Alertmanager | [Notifications](http://127.0.0.1:9093) |

### 3. Demonstrate HPA autoscaling

```mermaid
flowchart LR
    A[Normal: 2 pods] --> B[Read-only test traffic]
    B --> C[CPU exceeds target]
    C --> D[HPA increases replicas up to 5]
    D --> E[Stop traffic]
    E --> F[Stabilization and scale down to 2]
```

Watch HPA in one terminal:

```bash
/snap/bin/kubectl get hpa student-app-hpa -w
```

Generate bounded test traffic against your own lab cluster in another terminal:

```bash
/snap/bin/kubectl run load-generator --image=busybox:1.36 --restart=Never --command -- sh -c '
for i in $(seq 1 10); do
  (end=$(($(date +%s)+180)); while [ $(date +%s) -lt "$end" ]; do
    wget -T 5 -q -O /dev/null http://student-app-svc:8080/api/users
  done) &
done
wait'
```

Stop the test early or remove the completed pod:

```bash
/snap/bin/kubectl delete pod load-generator --ignore-not-found
```

**Previously observed:** CPU reached 217% of requested CPU, and HPA scaled from 2 → 4 → 5 → 2 replicas. Actual timing and replica count vary with load; the default downscale stabilization window is five minutes. HPA scales pods, not EC2 worker nodes.

### 4. Useful PromQL queries

| What to demonstrate | Query |
|---|---|
| Available backend replicas | `kube_deployment_status_replicas_available{namespace="default",deployment="student-app-deploy"}` |
| HPA desired replicas | `kube_horizontalpodautoscaler_status_desired_replicas{namespace="default",horizontalpodautoscaler="student-app-hpa"}` |
| Backend scrape health | `up{service="student-app-metrics"}` |
| Database ready replicas | `kube_statefulset_status_replicas_ready{namespace="default",statefulset="student-db-sts"}` |
| HTTP request rate | `sum(rate(http_server_requests_seconds_count{application="studentapp"}[5m]))` |
| JVM heap MiB | `sum by(pod)(jvm_memory_used_bytes{application="studentapp",area="heap"}) / 1024 / 1024` |
| Firing alerts | `ALERTS{alertstate="firing"}` |

### 5. Explain alerting

A PromQL expression becomes an automatic alert only after it is installed as a PrometheusRule. Prometheus evaluates the rule, and Alertmanager routes firing and resolved notifications to configured receivers.

Example proposed rules (not yet deployed or verified):

```promql
# Informational: backend scaled above baseline
kube_deployment_status_replicas_available{namespace="default",deployment="student-app-deploy"} > 2
```

```promql
# Warning: fewer available replicas than desired
kube_deployment_spec_replicas{namespace="default",deployment="student-app-deploy"}
- kube_deployment_status_replicas_available{namespace="default",deployment="student-app-deploy"} > 0
```

A deleted pod may recover before an alert fires; a removed scrape target may disappear instead of reporting `up == 0`. Replica availability alerts complement scrape health checks. The SMTP Secret has been created, but custom rule deployment, email routing and test/recovery delivery remain unverified. Never commit SMTP credentials.

## Project screenshots

### 01 · Student registration application
![Student registration application](screenshots/eks/01-live-application.jpeg)

### 02 · Amazon EKS cluster
![AWS EKS cluster](screenshots/eks/02-aws-eks-cluster.jpeg)

### 03 · Kubernetes deployment and resources
![Kubernetes resources](screenshots/eks/03-kubernetes-deployment.jpeg)

### 04 · Grafana infrastructure monitoring
![Grafana infrastructure dashboard](screenshots/eks/04-grafana-infrastructure.jpeg)

### 05 · Grafana application performance
![Grafana application dashboard](screenshots/eks/05-grafana-application.jpeg)

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Basic application health |
| GET | `/api/users` | List registrations |
| POST | `/api/register` | Register a student |
| DELETE | `/api/users/{id}` | Delete a registration |
| GET | `/actuator/health` | Internal management health, port 8081 |
| GET | `/actuator/prometheus` | Internal metrics, port 8081 |

## Security, limitations & next steps

- [x] Encrypted database EBS storage and Kubernetes Secret for database credentials.
- [x] Separate internal application metrics endpoint.
- [x] Verified application deployment, HPA load test and backend metric scraping.
- [ ] Verify custom-domain browser access and configure HTTPS.
- [ ] Add API authentication, restrict CORS and use a least-privilege database account.
- [ ] Remediate frontend dependency audit findings and enable automated tests.
- [ ] Configure and verify email alerting; add database exporter if needed.
- [ ] Implement automated CI/CD, infrastructure as code and production-grade database availability.

This project uses manual deployment, a single MariaDB replica and a public unauthenticated HTTP API. Use dummy data only. Review screenshots and Git history for sensitive information before making the repository public.

## AWS cost and cleanup

Closing WSL or shutting down the laptop does not stop AWS resources. EKS, EC2, EBS, ELB and Route 53 can continue incurring charges. Back up the database and dashboards, remove project-specific load balancers and PVCs, then delete the cluster and verify remaining resources. Preserve unrelated DNS records and revoke temporary SMTP credentials. See the [cleanup section](docs/deployment-guide.md#15---cleanup-destructive-only-when-finished) before running destructive commands.

## Author & acknowledgements

**Mukit Shaikh** · Cloud & DevOps Engineer (aspiring)

[GitHub](https://github.com/mukitshaikh) · [LinkedIn](https://www.linkedin.com/in/shaikhabdulmukit/)

Application source adapted from [CDEC-studentapp](https://github.com/jambhulkarcloudblitz-alt/CDEC-studentapp). This portfolio focuses on the AWS infrastructure, Kubernetes deployment, scaling and monitoring implementation. Upstream redistribution permission has not been verified; preserve applicable attribution and licensing requirements.

---

## HPA Autoscaling & Performance Monitoring

Kubernetes automatically scales backend pods based on CPU utilization.

| Configuration | Value |
|---|---|
| Minimum replicas | 2 |
| Maximum replicas | 5 |
| CPU threshold | 50% |
| EKS worker nodes | 2 |
| Observed container restarts | 0 |

### Autoscaling Workflow

```mermaid
flowchart TD
    A[Generate Traffic] --> B[CPU Usage Increases]
    B --> C[Metrics Server]
    C --> D[Horizontal Pod Autoscaler]
    D --> E[Scale from 2 to 5 Pods]
    E --> F[Stop Load Generator]
    F --> G[CPU Usage Decreases]
    G --> H[Scale Back to 2 Pods]

    style A fill:#2563eb,color:#fff
    style E fill:#ea580c,color:#fff
    style H fill:#16a34a,color:#fff
```

### Grafana - Live Autoscaling Results

![HPA Autoscaling](screenshots/eks/06-hpa-autoscaling.png)

**Demonstration results:**

- Successfully scaled backend from 2 to 5 pods.
- Automatically returned to 2 replicas after load removal.
- Both EKS worker nodes remained ready.
- MariaDB remained available.
- Zero container restarts observed.
- CPU utilization decreased after stopping traffic.
- Historical performance metrics retained in Prometheus.

This demonstrates dynamic autoscaling, resource optimization,
application availability and real-time infrastructure monitoring.

