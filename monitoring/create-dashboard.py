import json
import urllib.request
import base64
import getpass

URL = "http://localhost:3000"
USERNAME = "admin"
PASSWORD = getpass.getpass("Grafana password: ")

token = base64.b64encode(
    f"{USERNAME}:{PASSWORD}".encode()
).decode()

headers = {
    "Authorization": f"Basic {token}",
    "Content-Type": "application/json"
}

def api(path, payload=None):
    request = urllib.request.Request(
        URL + path,
        data=json.dumps(payload).encode() if payload else None,
        headers=headers
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)

sources = api("/api/datasources")
prometheus = next(
    s for s in sources if s["type"] == "prometheus"
)

datasource = {
    "type": "prometheus",
    "uid": prometheus["uid"]
}

panels = []

def add_panel(title, query, kind, x, y, w, h,
              unit="none", thresholds=None, legend=""):
    panel = {
        "id": len(panels) + 1,
        "title": title,
        "type": kind,
        "datasource": datasource,
        "gridPos": {
            "x": x, "y": y, "w": w, "h": h
        },
        "targets": [{
            "refId": "A",
            "datasource": datasource,
            "expr": query,
            "instant": kind in ["stat", "gauge"],
            "range": kind == "timeseries",
            "legendFormat": legend
        }],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "thresholds": {
                    "mode": "absolute",
                    "steps": thresholds or [
                        {"color": "green", "value": None}
                    ]
                }
            },
            "overrides": []
        },
        "options": {}
    }

    if kind == "stat":
        panel["fieldConfig"]["defaults"]["decimals"] = 0
        panel["options"] = {
            "colorMode": "value",
            "graphMode": "none",
            "textMode": "auto",
            "reduceOptions": {
                "calcs": ["lastNotNull"],
                "values": False
            }
        }

    if kind == "timeseries":
        panel["options"] = {
            "legend": {
                "displayMode": "list",
                "placement": "bottom",
                "showLegend": True
            },
            "tooltip": {"mode": "multi"}
        }

    if kind == "gauge":
        panel["fieldConfig"]["defaults"]["min"] = 0
        panel["fieldConfig"]["defaults"]["max"] = 100
        panel["options"] = {
            "showThresholdLabels": True,
            "showThresholdMarkers": True,
            "reduceOptions": {
                "calcs": ["lastNotNull"],
                "values": False
            }
        }

    panels.append(panel)

# Row 1: Infrastructure health

add_panel(
    "EKS - Ready Nodes",
    'sum(kube_node_status_condition{condition="Ready",status="true"})',
    "stat", 0, 0, 8, 4,
    thresholds=[
        {"color": "red", "value": None},
        {"color": "orange", "value": 1},
        {"color": "green", "value": 2}
    ]
)

add_panel(
    "Spring Boot - Available Replicas",
    'kube_deployment_status_replicas_available{namespace="default",deployment="student-app-deploy"}',
    "stat", 8, 0, 8, 4,
    thresholds=[
        {"color": "red", "value": None},
        {"color": "orange", "value": 1},
        {"color": "green", "value": 2}
    ]
)

add_panel(
    "MariaDB - Ready Replicas",
    'kube_statefulset_status_replicas_ready{namespace="default",statefulset="student-db-sts"}',
    "stat", 16, 0, 8, 4,
    thresholds=[
        {"color": "red", "value": None},
        {"color": "green", "value": 1}
    ]
)

# Row 2: Restarts and autoscaling

add_panel(
    "Application - Container Restarts",
    'sum(kube_pod_container_status_restarts_total{namespace="default",pod=~"student-app-deploy-.*|student-db-sts-.*"})',
    "stat", 0, 4, 8, 4,
    thresholds=[
        {"color": "green", "value": None},
        {"color": "orange", "value": 1},
        {"color": "red", "value": 5}
    ]
)

add_panel(
    "HPA - Current Replicas",
    'kube_horizontalpodautoscaler_status_current_replicas{namespace="default",horizontalpodautoscaler="student-app-hpa"}',
    "stat", 8, 4, 8, 4
)

add_panel(
    "HPA - Maximum Replicas",
    'kube_horizontalpodautoscaler_spec_max_replicas{namespace="default",horizontalpodautoscaler="student-app-hpa"}',
    "stat", 16, 4, 8, 4
)

# Row 3: Spring Boot resources

add_panel(
    "Spring Boot - CPU Usage",
    'sum by(pod)(rate(container_cpu_usage_seconds_total{namespace="default",pod=~"student-app-deploy-.*",container!="",container!="POD"}[5m]))',
    "timeseries", 0, 8, 12, 8,
    "cores", legend="{{pod}}"
)

add_panel(
    "Spring Boot - Memory Usage",
    'sum by(pod)(container_memory_working_set_bytes{namespace="default",pod=~"student-app-deploy-.*",container!="",container!="POD"})',
    "timeseries", 12, 8, 12, 8,
    "bytes", legend="{{pod}}"
)

# Row 4: MariaDB resources

add_panel(
    "MariaDB - CPU Usage",
    'sum by(pod)(rate(container_cpu_usage_seconds_total{namespace="default",pod=~"student-db-sts-.*",container!="",container!="POD"}[5m]))',
    "timeseries", 0, 16, 12, 8,
    "cores", legend="{{pod}}"
)

add_panel(
    "MariaDB - Memory Usage",
    'sum by(pod)(container_memory_working_set_bytes{namespace="default",pod=~"student-db-sts-.*",container!="",container!="POD"})',
    "timeseries", 12, 16, 12, 8,
    "bytes", legend="{{pod}}"
)

# Row 5: Storage and networking

add_panel(
    "MariaDB - EBS Storage Utilization",
    '100 * kubelet_volume_stats_used_bytes{namespace="default",persistentvolumeclaim="student-db-pvc"} / kubelet_volume_stats_capacity_bytes{namespace="default",persistentvolumeclaim="student-db-pvc"}',
    "gauge", 0, 24, 8, 8,
    "percent",
    thresholds=[
        {"color": "green", "value": None},
        {"color": "orange", "value": 70},
        {"color": "red", "value": 90}
    ]
)

add_panel(
    "Application - Incoming Network Traffic",
    'sum by(pod)(rate(container_network_receive_bytes_total{namespace="default",pod=~"student-app-deploy-.*|student-db-sts-.*"}[5m]))',
    "timeseries", 8, 24, 16, 8,
    "Bps", legend="{{pod}}"
)

dashboard = {
    "id": None,
    "uid": "studentapp-eks-automated",
    "title": "Student Registration - AWS EKS Complete Monitoring",
    "tags": ["AWS", "EKS", "Kubernetes", "StudentApp", "DevOps"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 0,
    "refresh": "30s",
    "time": {
        "from": "now-15m",
        "to": "now"
    },
    "panels": panels
}

with open("studentapp-dashboard.json", "w") as file:
    json.dump(dashboard, file, indent=2)

result = api("/api/dashboards/db", {
    "dashboard": dashboard,
    "overwrite": True,
    "message": "Automated StudentApp EKS dashboard"
})

print(json.dumps(result, indent=2))
print("\nDashboard created successfully!")
print("Panels created:", len(panels))
print("Dashboard URL:", URL + result["url"])
