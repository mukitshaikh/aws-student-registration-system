import json
import base64
import getpass
import urllib.request
import urllib.error
from pathlib import Path

URL = "http://localhost:3000"
DS = {"type": "prometheus", "uid": "prometheus"}

APP = 'application="studentapp",namespace="default"'
HTTP = APP + ',uri=~"/api/.*"'

total = f'sum(rate(http_server_requests_seconds_count{{{HTTP}}}[5m]))'

metrics = [
    (
        "Healthy Backend Targets",
        'sum(up{service="student-app-metrics"})',
        "short", "stat"
    ),
    (
        "API Requests Per Second",
        total,
        "reqps", "timeseries"
    ),
    (
        "HTTP Success Rate",
        f'100 * (sum(rate(http_server_requests_seconds_count{{{HTTP},status=~"2.."}}[5m])) or vector(0)) / ({total} > 0)',
        "percent", "timeseries"
    ),
    (
        "HTTP 5xx Error Rate",
        f'100 * (sum(rate(http_server_requests_seconds_count{{{HTTP},status=~"5.."}}[5m])) or vector(0)) / ({total} > 0)',
        "percent", "timeseries"
    ),
    (
        "Average API Response Time",
        f'sum(rate(http_server_requests_seconds_sum{{{HTTP}}}[5m])) / ({total} > 0)',
        "s", "timeseries"
    ),
    (
        "P95 API Response Time",
        f'histogram_quantile(0.95,sum by(le)(rate(http_server_requests_seconds_bucket{{{HTTP}}}[5m])))',
        "s", "timeseries"
    ),
    (
        "JVM Heap Memory",
        f'sum by(pod)(jvm_memory_used_bytes{{{APP},area="heap"}})',
        "bytes", "timeseries"
    ),
    (
        "JVM Non-Heap Memory",
        f'sum by(pod)(jvm_memory_used_bytes{{{APP},area="nonheap"}})',
        "bytes", "timeseries"
    ),
    (
        "JVM CPU Usage",
        f'process_cpu_usage{{{APP}}} * 100',
        "percent", "timeseries"
    ),
    (
        "JVM Live Threads",
        f'jvm_threads_live_threads{{{APP}}}',
        "short", "timeseries"
    ),
    (
        "Garbage Collection Rate",
        f'sum by(pod)(rate(jvm_gc_pause_seconds_count{{{APP}}}[5m]))',
        "ops", "timeseries"
    ),
    (
        "Average GC Pause Duration",
        f'sum by(pod)(rate(jvm_gc_pause_seconds_sum{{{APP}}}[5m])) / (sum by(pod)(rate(jvm_gc_pause_seconds_count{{{APP}}}[5m])) > 0)',
        "s", "timeseries"
    ),
    (
        "Total Database Connections",
        f'sum by(pod)(hikaricp_connections{{{APP}}})',
        "short", "timeseries"
    ),
    (
        "Active Database Connections",
        f'sum by(pod)(hikaricp_connections_active{{{APP}}})',
        "short", "timeseries"
    ),
    (
        "Idle Database Connections",
        f'sum by(pod)(hikaricp_connections_idle{{{APP}}})',
        "short", "timeseries"
    ),
    (
        "Pending Database Connections",
        f'sum by(pod)(hikaricp_connections_pending{{{APP}}})',
        "short", "timeseries"
    ),
    (
        "Database Connection Acquisition Time",
        f'sum by(pod)(rate(hikaricp_connections_acquire_seconds_sum{{{APP}}}[5m])) / (sum by(pod)(rate(hikaricp_connections_acquire_seconds_count{{{APP}}}[5m])) > 0)',
        "s", "timeseries"
    ),
    (
        "Application Uptime",
        f'process_uptime_seconds{{{APP}}}',
        "s", "stat"
    ),
    (
        "Application Startup Time",
        f'application_started_time_seconds{{{APP}}}',
        "s", "stat"
    ),
    (
        "HTTP Requests by Status Code",
        f'sum by(status)(rate(http_server_requests_seconds_count{{{HTTP}}}[5m]))',
        "reqps", "timeseries"
    )
]

panels = []

for i, (title, query, unit, kind) in enumerate(metrics):

    legend = "{{pod}}"

    if i in range(6):
        legend = title

    if i == 19:
        legend = "HTTP {{status}}"

    panel = {
        "id": i + 1,
        "title": title,
        "type": kind,
        "datasource": DS,
        "gridPos": {
            "x": (i % 2) * 12,
            "y": (i // 2) * 8,
            "w": 12,
            "h": 8
        },
        "targets": [{
            "refId": "A",
            "expr": query,
            "legendFormat": legend,
            "datasource": DS,
            "instant": kind == "stat",
            "range": kind != "stat"
        }],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "decimals": 2
            },
            "overrides": []
        },
        "options": {}
    }

    if kind == "stat":
        panel["options"] = {
            "reduceOptions": {
                "calcs": ["lastNotNull"],
                "values": False
            },
            "colorMode": "value",
            "graphMode": "none"
        }

    panels.append(panel)

dashboard = {
    "id": None,
    "uid": "studentapp-application-monitoring",
    "title": "StudentApp - Application Performance Monitoring",
    "tags": [
        "AWS", "EKS", "Spring Boot",
        "Prometheus", "Micrometer", "MariaDB"
    ],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 0,
    "refresh": "30s",
    "editable": True,
    "time": {
        "from": "now-30m",
        "to": "now"
    },
    "panels": panels
}

Path("studentapp-application-dashboard.json").write_text(
    json.dumps(dashboard, indent=2)
)

password = getpass.getpass("Enter Grafana admin password: ")

credentials = base64.b64encode(
    f"admin:{password}".encode()
).decode()

payload = {
    "dashboard": dashboard,
    "overwrite": True,
    "message": "Automated application monitoring dashboard"
}

request = urllib.request.Request(
    URL + "/api/dashboards/db",
    data=json.dumps(payload).encode(),
    headers={
        "Content-Type": "application/json",
        "Authorization": "Basic " + credentials
    },
    method="POST"
)

try:
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)

    print(json.dumps(result, indent=2))
    print("\nDashboard created successfully!")
    print("Total panels:", len(panels))
    print("Dashboard URL:", URL + result["url"])

except urllib.error.HTTPError as error:
    print("Grafana API error:", error.code)
    print(error.read().decode())
    raise SystemExit(1)

except urllib.error.URLError as error:
    print("Connection error:", error.reason)
    print("Check Grafana port forwarding.")
    raise SystemExit(1)
