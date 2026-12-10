# Release v2 and operations supplement

## Release update | 10 December 2026
This supplement supersedes earlier pending-status statements about Actuator, Micrometer and Prometheus scraping. Both backend replicas are running v2, public API returned HTTP 200, and both scrape targets are UP with no errors. The 20-panel dashboard script was supplied but successful execution is not yet confirmed. MariaDB exporter and custom alert rules remain pending. Original report retained as historical v1 deployment instructions.

## 17.1 Add application instrumentation
Back up pom.xml and application.properties. Insert the following dependencies inside the existing Maven dependencies element. Spring Boot 3.3.5 manages versions.

```
cd ~/CDEC-studentapp/backend
cp pom.xml pom.xml.backup
cp src/main/resources/application.properties src/main/resources/application.properties.backup
```

```
<dependency>
  <groupId>org.springframework.boot</groupId>
  <artifactId>spring-boot-starter-actuator</artifactId>
</dependency>
<dependency>
  <groupId>io.micrometer</groupId>
  <artifactId>micrometer-registry-prometheus</artifactId>
</dependency>
```

```
management.server.port=8081
management.endpoints.web.exposure.include=health,prometheus
management.endpoint.health.show-details=never
management.endpoint.prometheus.enabled=true
management.prometheus.metrics.export.enabled=true
management.metrics.tags.application=studentapp
management.metrics.distribution.percentiles-histogram.http.server.requests=true
```

## 17.2 Build and publish v2
The build completed in 69.5 seconds; v1 and v2 are both retained in ECR. Automated Maven tests were skipped by the Dockerfile.

```
cd ~/CDEC-studentapp/backend
cp Dockerfile Dockerfile.backup
sed -i 's/^EXPOSE 8080$/EXPOSE 8080 8081/' Dockerfile
docker build -t studentapp-backend:v2 .
export AWS_REGION=us-east-1
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export ECR_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/studentapp-backend"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "${ECR_URI%/*}"
docker tag studentapp-backend:v2 "${ECR_URI}:v2"
docker push "${ECR_URI}:v2"
aws ecr describe-images --repository-name studentapp-backend --region us-east-1 --query 'imageDetails[].imageTags' --output table
```

## 17.3 Roll out and verify
Use backend-v2.yaml from the kit as the updated manifest; replace ACCOUNT_ID first. Keep the public service on 8080 only. Both new pods were Ready, zero restarts, deployment 2/2, API HTTP 200.

```
cd ~/CDEC-studentapp/k8s
cp backend.yaml backend.yaml.v1.backup
sed -i "s/ACCOUNT_ID/$AWS_ACCOUNT_ID/g" backend-v2.yaml
kubectl apply --dry-run=server -f backend-v2.yaml
kubectl apply -f backend-v2.yaml
kubectl rollout status deployment/student-app-deploy --timeout=300s
kubectl get pods -o wide
kubectl get deployment
ELB_DNS=$(kubectl get svc student-app-svc -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
curl -i "http://${ELB_DNS}:8080/api/health"
# Rollback if necessary; restore manifest too
kubectl rollout undo deployment/student-app-deploy
```

## 17.4 Internal metrics discovery
Create a ClusterIP service and a ServiceMonitor. Prometheus selects ServiceMonitors with release=monitoring. Management port is not exposed by the public load balancer.

```
apiVersion: v1
kind: Service
metadata:
  name: student-app-metrics
  namespace: default
  labels:
    app: student-app
    component: metrics
spec:
  type: ClusterIP
  selector:
    app: student-app
  ports:
    - name: metrics
      port: 8081
      targetPort: 8081
      protocol: TCP

```

```
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: studentapp-backend-monitor
  namespace: monitoring
  labels:
    release: monitoring
spec:
  namespaceSelector:
    matchNames: [default]
  selector:
    matchLabels:
      app: student-app
      component: metrics
  endpoints:
    - port: metrics
      path: /actuator/prometheus
      interval: 30s
      scrapeTimeout: 10s
      scheme: http

```

```
kubectl apply -f k8s/metrics-svc.yaml
kubectl apply -f monitoring/studentapp-servicemonitor.yaml
kubectl get endpointslice -l kubernetes.io/service-name=student-app-metrics
kubectl get servicemonitor -n monitoring
```

## 17.5 Verify Actuator and Prometheus
Use separate terminals for each port-forward. Observed Actuator health UP, startup 27.931 seconds, Hikari pool 10 connections on sampled pod. Both targets returned up=1. The interrupted traffic test recorded 10 /api/users and one /api/health request.

```
# Terminal 1
kubectl port-forward svc/student-app-metrics 8081:8081
# Terminal 2
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
# Terminal 3
curl -i http://localhost:8081/actuator/health
curl -fsS http://localhost:8081/actuator/prometheus | head -40
curl -fsS http://localhost:9090/api/v1/targets
curl -fsSG http://localhost:9090/api/v1/query --data-urlencode 'query=up{service="student-app-metrics"}'
kubectl delete pod metrics-test --ignore-not-found
```

## 17.6 Application dashboard
The included compact Python implementation recreates the proposed 20 panels with the same dashboard UID. It is syntax checked but not executed against the live Grafana. The earlier 12-panel infrastructure dashboard remains separate. Some rate/latency panels require traffic and multiple scrapes.

```
# Separate terminal
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
# Another terminal
cd ~/CDEC-studentapp/monitoring
python3 -m py_compile create-app-dashboard.py
python3 create-app-dashboard.py
# Open http://localhost:3000/d/studentapp-application-monitoring
```

```
import json, getpass, base64, urllib.request
from pathlib import Path
A='application="studentapp",namespace="default"'
H=A+',uri=~"/api/.*"'
def metric(n, labels=A): return n+'{'+labels+'}'
def rate(n, labels=A): return 'rate('+metric(n,labels)+'[5m])'
t='sum('+rate('http_server_requests_seconds_count',H)+')'
rows=[
('Healthy targets','sum(up{service="student-app-metrics"})','short'),
('API requests/sec',t,'reqps'),
('HTTP success rate','100*(sum('+rate('http_server_requests_seconds_count',H+',status=~"2.."')+') or vector(0))/('+t+' > 0)','percent'),
('HTTP 5xx rate','100*(sum('+rate('http_server_requests_seconds_count',H+',status=~"5.."')+') or vector(0))/('+t+' > 0)','percent'),
('Average latency','sum('+rate('http_server_requests_seconds_sum',H)+')/('+t+' > 0)','s'),
('P95 latency','histogram_quantile(0.95,sum by(le)('+rate('http_server_requests_seconds_bucket',H)+'))','s'),
('Heap memory','sum by(pod)('+metric('jvm_memory_used_bytes',A+',area="heap"')+')','bytes'),
('Non-heap memory','sum by(pod)('+metric('jvm_memory_used_bytes',A+',area="nonheap"')+')','bytes'),
('Process CPU',metric('process_cpu_usage')+'*100','percent'),
('Live threads',metric('jvm_threads_live_threads'),'short'),
('GC events/sec','sum by(pod)('+rate('jvm_gc_pause_seconds_count')+')','ops'),
('GC pause duration','sum by(pod)('+rate('jvm_gc_pause_seconds_sum')+')/(sum by(pod)('+rate('jvm_gc_pause_seconds_count')+') > 0)','s'),
]
for label,suffix in [('Total',''),('Active','_active'),('Idle','_idle'),('Pending','_pending')]:
    rows.append((label+' DB connections',metric('hikaricp_connections'+suffix),'short'))
rows += [('DB acquisition time','sum by(pod)('+rate('hikaricp_connections_acquire_seconds_sum')+')/(sum by(pod)('+rate('hikaricp_connections_acquire_seconds_count')+') > 0)','s'),('Uptime',metric('process_uptime_seconds'),'s'),('Startup time',metric('application_started_time_seconds'),'s'),('HTTP status codes','sum by(status)('+rate('http_server_requests_seconds_count',H)+')','reqps')]
ds={'type':'prometheus','uid':'prometheus'}
panels=[]
for i,(title,q,unit) in enumerate(rows):
    stat=i in (0,17,18)
    panels.append({'id':i+1,'title':title,'type':'stat' if stat else 'timeseries','datasource':ds,'gridPos':{'x':i%2*12,'y':i//2*8,'w':12,'h':8},'targets':[{'refId':'A','expr':q,'datasource':ds,'instant':stat,'range':not stat,'legendFormat':'HTTP {{status}}' if i==19 else title if i<6 else '{{pod}}'}],'fieldConfig':{'defaults':{'unit':unit},'overrides':[]},'options':{}})
d={'id':None,'uid':'studentapp-application-monitoring','title':'StudentApp - Application Performance Monitoring','schemaVersion':39,'refresh':'30s','time':{'from':'now-30m','to':'now'},'panels':panels}
Path('studentapp-application-dashboard.json').write_text(json.dumps(d,indent=2))
a=base64.b64encode(('admin:'+getpass.getpass('Grafana password: ')).encode()).decode()
r=urllib.request.Request('http://localhost:3000/api/dashboards/db',data=json.dumps({'dashboard':d,'overwrite':True}).encode(),headers={'Authorization':'Basic '+a,'Content-Type':'application/json'},method='POST')
with urllib.request.urlopen(r,timeout=30) as response: print(json.load(response))
print('Panels:',len(panels))

```

## 18. Daily operations and handover
Closing WSL or shutting down the laptop does not stop AWS workloads or billing. Local port forwards stop; reconnect when needed. Prometheus and Grafana persist on EBS-backed PVCs, subject to retention and resource health. Custom-domain normal DNS resolution was not finally verified. Do not delete PVCs without backup.

```
unalias kubectl 2>/dev/null
export KUBECONFIG=/root/.kube/config
kubectl get nodes
kubectl get pods -A
kubectl get pvc -A
kubectl get hpa
helm list -n monitoring
kubectl get svc -n monitoring
```

## 19. Security and remaining work
Learning deployment only: HTTP without TLS, public unauthenticated API, permissive CORS, root database user, dependency vulnerabilities, local Docker credential warning, no metrics NetworkPolicy. Pending: confirm dashboard import, MariaDB exporter, alert routing, HTTPS/authentication, dependency fixes, final DNS validation and GitHub publication. No additional infrastructure was created by this documentation.
