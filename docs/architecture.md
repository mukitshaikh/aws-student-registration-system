# Architecture
```mermaid
flowchart TD
  U[Browser] --> DNS[Route 53 DNS]
  DNS -. resolves frontend .-> S3[S3 React website]
  DNS -. resolves API .-> ELB[Classic ELB :8080]
  U --> S3
  U --> ELB
  ELB --> SVC[Kubernetes backend service]
  subgraph EKS[Amazon EKS - us-east-1]
    SVC --> B[Spring Boot pods x2-5]
    HPA[HPA CPU 50%] -. scales .-> B
    B --> DBService[MariaDB ClusterIP :3306]
    DBService --> DB[MariaDB StatefulSet x1]
    DB --> EBS[Encrypted gp3 PVC 5GiB]
    N[Node exporter and kubelet] --> P[Prometheus]
    K[Kube State Metrics] --> P
    P --> G[Grafana]
    P --> A[Alertmanager]
  end
  ECR[ECR backend v1] -. image pull .-> B
  Admin[Admin WSL] -->|port forward| G
```
