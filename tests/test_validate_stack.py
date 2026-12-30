"""Tests for scripts/validate_stack.py.

Run with: python3 -m unittest discover -s tests -v
"""

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_stack  # noqa: E402


def load(relative):
    return validate_stack.load_yaml(ROOT / relative)


class TestValidateStack(unittest.TestCase):
    def test_repository_stack_is_valid(self):
        self.assertEqual(validate_stack.validate(ROOT), [])

    def test_latest_image_is_rejected(self):
        compose = copy.deepcopy(load("docker-compose.yml"))
        compose["services"]["grafana"]["image"] = "grafana/grafana:latest"
        errors = validate_stack.check_compose(compose)
        self.assertTrue(any("not pinned" in error for error in errors))

    def test_hardcoded_grafana_password_is_rejected(self):
        compose = copy.deepcopy(load("docker-compose.yml"))
        compose["services"]["grafana"]["environment"]["GF_SECURITY_ADMIN_PASSWORD"] = "admin123"
        errors = validate_stack.check_compose(compose)
        self.assertTrue(any("GRAFANA_ADMIN_PASSWORD" in error for error in errors))

    def test_missing_scrape_job_is_rejected(self):
        config = copy.deepcopy(load("prometheus/prometheus.yml"))
        config["scrape_configs"] = [
            job for job in config["scrape_configs"] if job["job_name"] != "node-exporter"
        ]
        errors = validate_stack.check_prometheus(config)
        self.assertTrue(any("scrape jobs" in error for error in errors))

    def test_alert_without_severity_is_rejected(self):
        rules = copy.deepcopy(load("prometheus/alert.rules.yml"))
        del rules["groups"][0]["rules"][0]["labels"]["severity"]
        errors = validate_stack.check_alert_rules(rules)
        self.assertTrue(any("severity" in error for error in errors))

    def test_unknown_alertmanager_receiver_is_rejected(self):
        config = copy.deepcopy(load("alertmanager/alertmanager.yml"))
        config["route"]["receiver"] = "does-not-exist"
        errors = validate_stack.check_alertmanager(config)
        self.assertTrue(any("not defined" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
