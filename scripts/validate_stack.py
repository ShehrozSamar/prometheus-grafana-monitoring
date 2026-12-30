"""Structural validation for the Prometheus + Grafana monitoring stack.

Checks the things that silently break a monitoring setup: unpinned
images, missing healthchecks, scrape jobs that do not match the
Compose services, alert rules without severity/summary, an
Alertmanager route pointing at a receiver that does not exist, and
Grafana provisioning that references the wrong datasource. It does
not replace `docker compose config`, `promtool check config` or
`amtool check-config` — CI runs those too.

Usage: python3 scripts/validate_stack.py [repo-root]
Exit code 0 means every check passed.
"""

import json
import sys
from pathlib import Path

import yaml

EXPECTED_SERVICES = {"prometheus", "alertmanager", "node-exporter", "grafana"}
HEALTHCHECK_SERVICES = {"prometheus", "alertmanager", "grafana"}
EXPECTED_JOBS = {"prometheus", "node-exporter", "alertmanager", "grafana"}
EXPECTED_ALERTS = {"InstanceDown", "HighCpuUsage", "HighMemoryUsage", "DiskAlmostFull"}


def load_yaml(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def check_compose(compose):
    errors = []
    services = compose.get("services") or {}
    if set(services) != EXPECTED_SERVICES:
        errors.append(f"compose services {sorted(services)} != {sorted(EXPECTED_SERVICES)}")
    for name, service in services.items():
        image = service.get("image", "")
        if ":" not in image or image.endswith(":latest"):
            errors.append(f"service {name}: image {image!r} is not pinned to a version")
        if name in HEALTHCHECK_SERVICES and "healthcheck" not in service:
            errors.append(f"service {name}: missing healthcheck")
    grafana_env = (services.get("grafana") or {}).get("environment") or {}
    password = str(grafana_env.get("GF_SECURITY_ADMIN_PASSWORD", ""))
    if "GRAFANA_ADMIN_PASSWORD" not in password:
        errors.append("grafana admin password must come from the GRAFANA_ADMIN_PASSWORD env var")
    volumes = compose.get("volumes") or {}
    for volume in ("prometheus_data", "alertmanager_data", "grafana_data"):
        if volume not in volumes:
            errors.append(f"named volume {volume} is not declared")
    return errors


def check_prometheus(config):
    errors = []
    jobs = {job.get("job_name") for job in config.get("scrape_configs") or []}
    if jobs != EXPECTED_JOBS:
        errors.append(f"scrape jobs {sorted(jobs)} != {sorted(EXPECTED_JOBS)}")
    if "alert.rules.yml" not in (config.get("rule_files") or []):
        errors.append("prometheus.yml does not load alert.rules.yml")
    targets = [
        target
        for manager in (config.get("alerting") or {}).get("alertmanagers") or []
        for static in manager.get("static_configs") or []
        for target in static.get("targets") or []
    ]
    if "alertmanager:9093" not in targets:
        errors.append("prometheus.yml does not notify alertmanager:9093")
    return errors


def check_alert_rules(rules):
    errors = []
    found = {}
    for group in rules.get("groups") or []:
        for rule in group.get("rules") or []:
            if "alert" in rule:
                found[rule["alert"]] = rule
    if set(found) != EXPECTED_ALERTS:
        errors.append(f"alerts {sorted(found)} != {sorted(EXPECTED_ALERTS)}")
    for name, rule in found.items():
        if not rule.get("expr"):
            errors.append(f"alert {name}: missing expr")
        if not rule.get("for"):
            errors.append(f"alert {name}: missing for duration")
        if not (rule.get("labels") or {}).get("severity"):
            errors.append(f"alert {name}: missing severity label")
        if not (rule.get("annotations") or {}).get("summary"):
            errors.append(f"alert {name}: missing summary annotation")
    return errors


def check_alertmanager(config):
    errors = []
    receivers = {receiver.get("name") for receiver in config.get("receivers") or []}
    route_receiver = (config.get("route") or {}).get("receiver")
    if route_receiver not in receivers:
        errors.append(f"route receiver {route_receiver!r} is not defined in receivers")
    return errors


def check_grafana(datasource, dashboard):
    errors = []
    sources = datasource.get("datasources") or []
    if len(sources) != 1:
        errors.append("expected exactly one provisioned datasource")
    else:
        source = sources[0]
        if source.get("url") != "http://prometheus:9090":
            errors.append("datasource url must be http://prometheus:9090")
        if source.get("uid") != "prometheus":
            errors.append("datasource uid must be 'prometheus'")
    if not dashboard.get("title") or not dashboard.get("uid"):
        errors.append("dashboard needs a title and uid")
    panels = dashboard.get("panels") or []
    if len(panels) < 4:
        errors.append("dashboard should have at least 4 panels")
    for panel in panels:
        uid = (panel.get("datasource") or {}).get("uid")
        if uid != "prometheus":
            errors.append(f"panel {panel.get('title')!r} does not use the prometheus datasource")
    return errors


def validate(root):
    root = Path(root)
    errors = []
    errors += check_compose(load_yaml(root / "docker-compose.yml"))
    errors += check_prometheus(load_yaml(root / "prometheus" / "prometheus.yml"))
    errors += check_alert_rules(load_yaml(root / "prometheus" / "alert.rules.yml"))
    errors += check_alertmanager(load_yaml(root / "alertmanager" / "alertmanager.yml"))
    datasource = load_yaml(root / "grafana" / "provisioning" / "datasources" / "datasource.yml")
    dashboard = json.loads(
        (root / "grafana" / "dashboards" / "node-overview.json").read_text(encoding="utf-8")
    )
    errors += check_grafana(datasource, dashboard)
    env_example = (root / ".env.example").read_text(encoding="utf-8")
    if "GRAFANA_ADMIN_PASSWORD=" not in env_example:
        errors.append(".env.example does not document GRAFANA_ADMIN_PASSWORD")
    return errors


def main(argv):
    root = argv[1] if len(argv) > 1 else Path(__file__).resolve().parent.parent
    errors = validate(root)
    if errors:
        print("Monitoring stack validation FAILED:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("Monitoring stack validation OK: compose, Prometheus, rules, "
          "Alertmanager and Grafana provisioning are consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
