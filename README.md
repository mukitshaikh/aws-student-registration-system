# Student Registration | AWS EKS DevOps project

Implementation record: 10 December 2026. Overlay kit for the upstream application, not a complete source-code clone. Commands are reconstructed from the session; inspect before running. Do not rerun creation commands against the existing live deployment.

## Architecture overview

![Illustrative AWS EKS architecture](docs/architecture-overview.png)

> **Diagram accuracy note:** This generated illustration is conceptual. The actual deployment uses `studentapp-cluster` in `us-east-1`, two `m7i-flex.large` workers, VPC `192.168.0.0/16`, a Classic Load Balancer (not ALB), CPU-based HPA (50%, 2–5 replicas), a 5 GiB database PVC and 17 GiB monitoring PVCs (22 GiB total). The browser calls the API directly. ECR supplies backend images to the worker nodes. Deployment is manual, not an automated CI/CD pipeline. MariaDB is single-replica; HTTPS, authentication and production hardening remain pending. The 20-panel application dashboard is scripted but not yet verified as created. See [architecture details](docs/architecture.md).

## 01 - Local tools and source
Ubuntu 24.04 WSL2; observed AWS CLI 2.37.11, kubectl 1.35.11, eksctl 0.234.0, Docker 29.10.1, Node 22.24.0, npm 10.9.9, Helm 3.22.2. Install AWS CLI, Docker Engine, Node 22, kubectl and eksctl using their official installation instructions. Exact original installer history is not fully available. Use AWS credentials configured locally; never commit them.
```bash
sudo -i
apt update
apt install -y git curl unzip python3 openssl
aws configure
aws sts get-caller-identity
aws configure set cli_pager ""
unalias kubectl 2>/dev/null
hash -r
export KUBECONFIG=/root/.kube/config
which kubectl
kubectl version --client
aws --version
eksctl version
docker version
node -v
npm -v
git clone https://github.com/jambhulkarcloudblitz-alt/CDEC-studentapp.git
cd CDEC-studentapp
```
Copy the overlay files into this clone, preserving upstream source and package lock. Set variables in each new shell as required.
```bash
export AWS_REGION=us-east-1
export CLUSTER_NAME=studentapp-cluster
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export ECR_URI=$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/studentapp-backend
```
## 02 - Backend build and ECR
Spring Boot 3.3.5, Java 17, Maven, MariaDB driver, JPA. Existing application.properties uses environment variables. No Actuator in deployed v1.
```properties
spring.application.name=studentapp
spring.datasource.url=${DB_URL:jdbc:mariadb://localhost:3306/student_db}
spring.datasource.username=${DB_USERNAME:root}
spring.datasource.password=${DB_PASSWORD:}
spring.jpa.hibernate.ddl-auto=update
spring.jpa.show-sql=true
```
```bash
cd ~/CDEC-studentapp/backend
cat pom.xml
cat src/main/resources/application.properties
docker build -t studentapp-backend:v1 .
aws ecr create-repository --repository-name studentapp-backend \
  --image-scanning-configuration scanOnPush=true --region "$AWS_REGION"
aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
docker tag studentapp-backend:v1 "$ECR_URI:v1"
docker push "$ECR_URI:v1"
aws ecr describe-images --repository-name studentapp-backend --region "$AWS_REGION"
```
## 03 - EKS cluster
Actual region us-east-1, version 1.35, two public worker nodes in two AZs, no NAT gateway. Managed node group min 2 max 4; no node autoscaler installed. HPA scales pods only.
```bash
eksctl create cluster \
  --name studentapp-cluster --region us-east-1 --version 1.35 \
  --zones us-east-1a,us-east-1b --nodegroup-name studentapp-nodes \
  --node-type m7i-flex.large --nodes 2 --nodes-min 2 --nodes-max 4 \
  --node-volume-size 20 --node-ami-family AmazonLinux2023 \
  --managed --with-oidc --vpc-nat-mode Disable
aws eks update-kubeconfig --name "$CLUSTER_NAME" --region "$AWS_REGION"
kubectl config current-context
kubectl get nodes -o wide
kubectl get pods -n kube-system
eksctl get addons --cluster "$CLUSTER_NAME" --region "$AWS_REGION"
```
## 04 - EBS CSI and metrics server
```bash
eksctl create iamserviceaccount --name ebs-csi-controller-sa \
  --namespace kube-system --cluster "$CLUSTER_NAME" --region "$AWS_REGION" \
  --role-name StudentAppEBSCSIRole --role-only \
  --attach-policy-arn arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy --approve
aws eks create-addon --cluster-name "$CLUSTER_NAME" --region "$AWS_REGION" \
  --addon-name aws-ebs-csi-driver \
  --service-account-role-arn "arn:aws:iam::${AWS_ACCOUNT_ID}:role/StudentAppEBSCSIRole"
aws eks wait addon-active --cluster-name "$CLUSTER_NAME" --addon-name aws-ebs-csi-driver --region "$AWS_REGION"
kubectl get csidrivers
kubectl get storageclass
kubectl top nodes
```
Metrics Server was already installed and active in the observed cluster. If absent, install the compatible EKS metrics-server add-on after checking availability. CoreDNS initially degraded then recovered; both replicas healthy.
## 05 - MariaDB persistent database
Use the supplied sc.yaml, pvc.yaml, db-svc.yaml and sts.yaml. Secret is generated, not stored in Git. Do not recreate the secret against an initialized database without coordinating password rotation.
```bash
cd ~/CDEC-studentapp/k8s
kubectl apply -f sc.yaml
kubectl apply -f pvc.yaml
DB_PASSWORD=$(openssl rand -hex 16)
kubectl create secret generic my-secret --from-literal=PASSWORD="$DB_PASSWORD" --from-literal=DB_NAME=student_db
unset DB_PASSWORD
kubectl apply -f db-svc.yaml
kubectl apply -f sts.yaml
kubectl rollout status statefulset/student-db-sts
kubectl get pvc,pv
kubectl get pods,svc
kubectl logs student-db-sts-0
kubectl exec student-db-sts-0 -- sh -c 'mariadb -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SHOW DATABASES;"'
aws ec2 describe-volumes --region "$AWS_REGION" --query 'Volumes[].{ID:VolumeId,Type:VolumeType,Size:Size,Encrypted:Encrypted,State:State}'
```
Observed: MariaDB 10.11.20, student_db, 5 GiB encrypted gp3 PVC Bound. WaitForFirstConsumer means PVC can remain Pending until pod scheduled. Delete reclaim policy destroys data when PVC is deleted. Root database user is lab-only.
## 06 - Backend and public load balancer
The supplied backend.yaml is the final combined Deployment, Service and HPA. Initially the service was ClusterIP, then changed to LoadBalancer. For reproduction, deploy final state directly. Classic ELB was created by the legacy cloud provider; production should prefer AWS Load Balancer Controller.
```bash
cd ~/CDEC-studentapp/k8s
sed "s/ACCOUNT_ID/$AWS_ACCOUNT_ID/g" backend.yaml | kubectl apply -f -
kubectl rollout status deployment/student-app-deploy
kubectl get pods -o wide
kubectl get svc student-app-svc -w
```
Stop watch with Ctrl+C once hostname appears.
```bash
export ELB_DNS=$(kubectl get svc student-app-svc -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
curl -i "http://$ELB_DNS:8080/api/health"
curl -i "http://$ELB_DNS:8080/api/users"
kubectl exec student-db-sts-0 -- sh -c 'mariadb -uroot -p"$MYSQL_ROOT_PASSWORD" student_db -e "SHOW TABLES;"'
kubectl get hpa
kubectl top pods
```
API endpoints: GET /api/health, GET /api/users, POST /api/register, DELETE /api/users/{id}. Root path returns 404 by design. Health returned 200 OK; users initially []. Hibernate created user table. Two replicas were available. Public API has no authentication; CORS allows all origin patterns and credentials. Use dummy data only.
## 07 - React frontend and S3
Vite 5.4.11, React 18.3.1, Axios, React Router. VITE_API_URL is baked into the bundle. Initial bucket used account suffix; custom domain bucket added later.
```bash
cd ~/CDEC-studentapp/frontend
cp .env .env.backup
printf 'VITE_API_URL=http://%s:8080\n' "$ELB_DNS" > .env
npm ci
npm run build
npm audit --omit=dev
npm audit fix --dry-run
grep -Rl "$ELB_DNS" dist/
export BUCKET_NAME=studentapp-frontend-$AWS_ACCOUNT_ID
aws s3api create-bucket --bucket "$BUCKET_NAME" --region us-east-1
aws s3 website "s3://$BUCKET_NAME/" --index-document index.html --error-document index.html
aws s3api put-public-access-block --bucket "$BUCKET_NAME" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=false,RestrictPublicBuckets=false
printf '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":"*","Action":"s3:GetObject","Resource":"arn:aws:s3:::%s/*"}]}\n' "$BUCKET_NAME" > bucket-policy.json
aws s3api put-bucket-policy --bucket "$BUCKET_NAME" --policy file://bucket-policy.json
aws s3 sync dist/ "s3://$BUCKET_NAME/" --region "$AWS_REGION"
aws s3 ls "s3://$BUCKET_NAME/" --recursive
export WEBSITE_URL=http://$BUCKET_NAME.s3-website-us-east-1.amazonaws.com
curl -I "$WEBSITE_URL"
curl -i -X OPTIONS "http://$ELB_DNS:8080/api/register" -H "Origin: $WEBSITE_URL" -H 'Access-Control-Request-Method: POST' -H 'Access-Control-Request-Headers: content-type'
```
Original site registration, listing, refresh persistence and deletion tested successfully. Production dependency audit reported 7 vulnerabilities (1 critical, 4 high, 2 moderate); remediation not confirmed. Do not use npm audit fix --force blindly.
## 08 - HPA load testing
```bash
kubectl get hpa
kubectl run load-generator --image=busybox:1.36 --restart=Never --command -- sh -c '
  for i in $(seq 1 10); do
    while true; do wget -q -O /dev/null http://student-app-svc:8080/api/users; done &
  done
  wait'
kubectl get hpa -w
```
Stop watch with Ctrl+C. Remove load promptly.
```bash
kubectl describe hpa student-app-hpa
kubectl delete pod load-generator
kubectl get hpa -w
```
Observed CPU 217% of request versus target 50%; replicas 2 -> 4 -> 5 -> 2 after load removed and stabilization. No node scaling demonstrated.
## 09 - Route 53 custom domain (console)
1. Create S3 bucket studentapp.amzon.cyou in us-east-1. Disable ACLs; keep public ACL blocks on, allow public bucket policy. Enable website hosting with index.html for index/error. Apply public GetObject policy restricted to this bucket. Do not store private data.
2. Create public hosted zone amzon.cyou. Record assigned NS values; do not reuse them for a new zone. Actual NS: ns-435.awsdns-54.com, ns-957.awsdns-55.net, ns-1418.awsdns-49.org, ns-1747.awsdns-26.co.uk.
3. Create A Alias studentapp to S3 website endpoint, us-east-1, simple routing, evaluate target health No. Create A Alias api to Application and Classic Load Balancer, us-east-1, select actual ELB, simple routing, evaluate target health No.
4. At NicNames registrar, preserve existing DNS records and inspect DNSSEC before switching to assigned Route 53 nameservers. Existing record preservation was not independently verified in the session.
5. Rebuild and upload to new bucket.
```bash
cd ~/CDEC-studentapp/frontend
cp .env .env.before-custom-domain
printf 'VITE_API_URL=http://api.amzon.cyou:8080\n' > .env
npm run build
grep -Rl 'api.amzon.cyou' dist/
aws s3 sync dist/ s3://studentapp.amzon.cyou/ --region us-east-1
aws s3 ls s3://studentapp.amzon.cyou/ --recursive
```
Five files verified uploaded. Both DNS records resolved via Google DoH. Backend custom hostname returned 200 using curl --resolve. Traditional local DNS still failed. Final custom-domain browser workflow not independently verified.
## 10 - DNS and local troubleshooting
Windows PowerShell 5.1 uses curl alias; use curl.exe. Run flush as Administrator. Google DoH returned Status 0 for both names; DS query returned no DS answer. No confirmed DNSSEC conflict. Do not recreate AWS resources.
```powershell
ipconfig /flushdns
nslookup api.amzon.cyou 8.8.8.8
nslookup -type=SOA amzon.cyou ns-435.awsdns-54.com
curl.exe -s "https://dns.google/resolve?name=api.amzon.cyou&type=A"
curl.exe -s "https://dns.google/resolve?name=api.amzon.cyou&type=A&cd=1"
curl.exe -s "https://dns.google/resolve?name=amzon.cyou&type=DS"
curl.exe -s "https://dns.google/resolve?name=studentapp.amzon.cyou&type=A"
```
Use curl.exe --resolve with a freshly verified IP for diagnosis only. Chrome Secure DNS (Google) is a browser workaround, not a WSL fix. WSL explorer.exe failed; CLI S3 sync succeeded. Root zshrc had invalid first lines and kubectl alias to sudo k8s kubectl. Back up and inspect before editing; remove incorrect alias and invalid lines, retain actual kubectl executable.
```bash
cp /root/.zshrc /root/.zshrc.backup
head -n 15 /root/.zshrc
grep -n kubectl /root/.zshrc
unalias kubectl 2>/dev/null
hash -r
export KUBECONFIG=/root/.kube/config
```
## 11 - Prometheus and Grafana installation
```bash
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 -o get_helm.sh
chmod 700 get_helm.sh
./get_helm.sh
helm version
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm search repo prometheus-community/kube-prometheus-stack
kubectl top nodes
kubectl top pods -A
kubectl get storageclass
helm list -A
kubectl create namespace monitoring
cd ~/CDEC-studentapp/monitoring
helm template monitoring prometheus-community/kube-prometheus-stack --version 94.7.1 --namespace monitoring -f monitoring-values.yaml > rendered-monitoring.yaml
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --version 94.7.1 --namespace monitoring -f monitoring-values.yaml --wait --timeout 15m
helm list -n monitoring
kubectl get pods,svc,pvc -n monitoring
kubectl get prometheus,alertmanager -n monitoring
kubectl top nodes
```
Observed seven monitoring pods Running, zero restarts; Prometheus 3.16.0, Grafana 13.4.0, Alertmanager 0.35.1. Three PVCs Bound: 10 GiB Prometheus, 5 GiB Grafana, 2 GiB Alertmanager. CPU before 2% each, after 3% each; RAM before 12%/16%, after 20% each. Retention 7 days or 8GB. EKS control-plane scheduler/controller/etcd scrapes disabled. Metrics Server remains independent of Prometheus.
## 12 - Grafana access and dashboard automation
```bash
kubectl get secret monitoring-grafana -n monitoring -o jsonpath='{.data.admin-user}' | base64 -d; echo
kubectl get secret monitoring-grafana -n monitoring -o jsonpath='{.data.admin-password}' | base64 -d; echo
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```
Keep forwarding open; visit http://localhost:3000. Login admin. Password omitted; use strong password. Password reset was discussed using grafana cli admin reset-admin-password and secret patch; Helm upgrades may overwrite secret. Do not commit credentials. In second terminal:
```bash
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```
Visit http://localhost:9090/targets; verify targets and run up. Grafana Connections > Data sources: Prometheus UID prometheus and Alertmanager provisioned. Built-in Kubernetes dashboards imported. Manual panels created for nodes, backend replicas, MariaDB and restarts; automation created separate dashboard with 12 panels.
```bash
curl -s http://localhost:3000/api/health
curl -s -u admin http://localhost:3000/api/datasources | python3 -m json.tool
cd ~/CDEC-studentapp/monitoring
python3 -m py_compile create-dashboard.py
python3 create-dashboard.py
```
Enter password interactively. Open http://localhost:3000/d/studentapp-eks-automated. Observed API success, version 1, 12 panels. Script in kit is a compact reconstruction of successful script, not byte-identical. Verify live metrics individually; not all panels independently verified. Grafana remains ClusterIP; no public dashboard endpoint.
## 13 - Pending advanced monitoring
Not deployed: Spring Boot Actuator/Micrometer, HTTP latency and error rates, JVM metrics, MariaDB exporter, custom alert delivery. Proposed: add spring-boot-starter-actuator and micrometer-registry-prometheus dependencies, expose health/prometheus on separate management port 9091, build ECR v2, create internal metrics Service with named port and ServiceMonitor matching release=monitoring, check Prometheus selectors and targets. Use network policies as appropriate; do not expose management port via public ELB. Add least-privilege MariaDB exporter user and secret; configure ServiceMonitor. Verify before claiming completion. Rollback v2 via kubectl rollout undo deployment/student-app-deploy. No advanced monitoring manifests supplied as deployed because these steps were not executed.
## 14 - GitHub publishing
Keep original upstream license and attribution. Copy overlay into clone, review diff, remove secrets and generated Helm manifests (can contain credentials). Use a new repository you own, not upstream push. Example commands:
```bash
git status --short
git diff
git add .gitignore README.md backend/Dockerfile backend/.dockerignore frontend/.env.example k8s monitoring/monitoring-values.yaml monitoring/create-dashboard.py docs
git diff --cached
git commit -m "Deploy student registration on AWS EKS with monitoring"
git remote -v
# Replace with your own repository URL:
git remote add portfolio https://github.com/YOUR_USER/YOUR_REPO.git
git push -u portfolio HEAD:main
```
## 15 - Cleanup (destructive; only when finished)
Back up DB and dashboards first. Remove custom Route 53 aliases before deleting matching buckets; preserve unrelated domain records and migrate delegation before deleting hosted zone. Do not execute against a shared cluster. Review PVCs and EBS volumes before deletion; Delete reclaim policy destroys data.
```bash
helm uninstall monitoring -n monitoring
kubectl get pvc -n monitoring
# Only after confirming monitoring data can be lost:
kubectl delete pvc --all -n monitoring
kubectl delete namespace monitoring
kubectl delete svc student-app-svc
# Wait for Classic ELB deletion before deleting cluster.
aws elb describe-load-balancers --region us-east-1
kubectl delete hpa student-app-hpa
kubectl delete deployment student-app-deploy
kubectl delete statefulset student-db-sts
kubectl delete svc student-db-svc
# Only after database backup and explicit approval:
kubectl delete pvc student-db-pvc
kubectl delete secret my-secret
eksctl delete cluster --name studentapp-cluster --region us-east-1 --wait
# After confirming image no longer needed:
aws ecr delete-repository --repository-name studentapp-backend --region us-east-1 --force
# After removing matching DNS aliases and confirming bucket contents:
aws s3 rb s3://studentapp.amzon.cyou --force
aws s3 rb "s3://studentapp-frontend-$AWS_ACCOUNT_ID" --force
aws ec2 describe-volumes --region us-east-1
aws elb describe-load-balancers --region us-east-1
aws route53 list-hosted-zones
```
Check remaining IAM role/CloudFormation stacks, EBS volumes, snapshots, public IPv4, load balancers, S3 and Route 53. EKS control plane, EC2, EBS, ELB and hosted zone continue billing even if laptop off. No cleanup performed in observed session.

## Release v2
See [release v2 and operations](docs/release-v2.md). The original steps deploy v1 first; use the supplement to upgrade.

---

## AWS EKS Deployment Screenshots

### 1. Live Student Registration Application

![Live Application](screenshots/eks/01-live-application.jpeg)

### 2. AWS EKS Cluster

![AWS EKS Cluster](screenshots/eks/02-aws-eks-cluster.jpeg)

### 3. Kubernetes Deployment and Resources

![Kubernetes Resources](screenshots/eks/03-kubernetes-deployment.jpeg)

### 4. Grafana Infrastructure Monitoring

![Infrastructure Monitoring](screenshots/eks/04-grafana-infrastructure.jpeg)

### 5. Grafana Application Performance Monitoring

![Application Monitoring](screenshots/eks/05-grafana-application.jpeg)


---

## Previous Deployment Architecture

This project was previously deployed using AWS EC2, RDS,
Application Load Balancer and Auto Scaling Groups.

[View Previous EC2 Deployment Documentation](docs/README-EC2.md)

