# Prometheus + Grafana Monitoring Stack

[![CI](https://github.com/ShehrozSamar/prometheus-grafana-monitoring/actions/workflows/ci.yml/badge.svg)](https://github.com/ShehrozSamar/prometheus-grafana-monitoring/actions/workflows/ci.yml)

A small, production-shaped monitoring stack in Docker Compose:
Prometheus scrapes the host (via node-exporter) and the stack itself,
alert rules watch CPU, memory, disk and target health, Alertmanager
routes the alerts, and Grafana comes up with the datasource and a
Node Overview dashboard already provisioned — no click-through setup.

## Architecture

```mermaid
flowchart LR
    NE[node-exporter<br/>host metrics :9100] --> P[Prometheus<br/>scrape + rules :9090]
    G[Grafana :3000] --> P
    AM[Alertmanager :9093] --> P
    P -->|firing alerts| AM
    AM -->|notifications| N[Email / Slack / webhook<br/>your receiver]
    U[You] --> G
```

## Quick start

Requirements: Docker with the Compose plugin, on a Linux host or VM
for real host metrics (on Docker Desktop, node-exporter sees the
Linux VM, not your laptop).

```bash
git clone https://github.com/ShehrozSamar/prometheus-grafana-monitoring.git
cd prometheus-grafana-monitoring
cp .env.example .env
# edit .env and set a strong GRAFANA_ADMIN_PASSWORD
docker compose up -d
docker compose ps   # wait until services report (healthy)
```

| Service      | URL                     | Notes                                  |
|--------------|-------------------------|----------------------------------------|
| Grafana      | http://localhost:3000   | Login from `.env`; Node Overview dashboard is pre-loaded |
| Prometheus   | http://localhost:9090   | Status → Targets shows all 4 jobs up   |
| Alertmanager | http://localhost:9093   | Firing alerts appear here              |
| node-exporter| http://localhost:9100/metrics | Raw host metrics                 |

## What is monitored

Prometheus scrapes four jobs every 15 seconds: `prometheus`,
`node-exporter`, `alertmanager` and `grafana`. Alert rules in
`prometheus/alert.rules.yml`:

| Alert            | Condition                              | Severity |
|------------------|----------------------------------------|----------|
| InstanceDown     | Any target unscrapeable for 1 minute   | critical |
| HighCpuUsage     | Host CPU above 85% for 5 minutes       | warning  |
| HighMemoryUsage  | Host memory above 90% for 5 minutes    | warning  |
| DiskAlmostFull   | Root filesystem above 85% for 5 minutes| warning  |

Tune the thresholds to your server's normal behaviour — an alert that
fires every day gets ignored, which is worse than no alert.

## Alert notifications

The default Alertmanager receiver deliberately sends nowhere. Add a
real integration (email, Slack, Telegram, webhook) in
`alertmanager/alertmanager.yml` — an example shape is commented in
that file. Keep webhook URLs and passwords out of git; inject them
from your deployment environment or a secrets manager.

## Configuration layout

```
docker-compose.yml                  Services, healthchecks, volumes
.env.example                        Grafana credentials + port overrides
prometheus/prometheus.yml           Scrape jobs, rule + Alertmanager wiring
prometheus/alert.rules.yml          Host alert rules
alertmanager/alertmanager.yml       Routing + receivers
grafana/provisioning/               Datasource + dashboard provisioning
grafana/dashboards/node-overview.json
scripts/validate_stack.py           Structural consistency checks
tests/test_validate_stack.py        Validator unit tests
.github/workflows/ci.yml            CI: validator, tests, compose/promtool/amtool
```

All images are pinned to exact versions, data lives in named volumes
(`prometheus_data`, `grafana_data`, `alertmanager_data`), Prometheus
retains 15 days, and Grafana sign-up is disabled.

## Validation

CI runs three layers on every push and pull request:

1. `scripts/validate_stack.py` + unit tests — cross-file consistency
   (pinned images, healthchecks, scrape jobs matching services,
   alert severity/summary, receiver existence, Grafana datasource).
2. `docker compose config` — the Compose file itself is valid.
3. `promtool check config` / `check rules` and
   `amtool check-config` — the real Prometheus and Alertmanager
   config checkers, using the same pinned images as the stack.

Run the first layer locally with:

```bash
pip install pyyaml
python3 scripts/validate_stack.py
python3 -m unittest discover -s tests -v
```

## Production notes

- Put Grafana, Prometheus and Alertmanager behind a reverse proxy
  with TLS and authentication before exposing them beyond localhost;
  Prometheus and Alertmanager have no built-in login.
- Change the Grafana admin password from `.env` before first boot,
  and keep `.env` out of version control (it is git-ignored).
- For longer retention or many hosts, look at remote storage
  (Thanos, Mimir, Cortex) instead of growing a single Prometheus.
- Add exporters for your own services (for example a blackbox
  exporter for HTTP uptime checks) as extra scrape jobs.
