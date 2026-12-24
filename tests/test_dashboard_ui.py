"""控制台页面结构回归：改版后所有交互节点与视图仍完整。"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from st_rotator.dashboard import DASHBOARD_HTML


class DashboardStructureTests(unittest.TestCase):
    def test_required_controls_are_present(self):
        ids = (
            "btn-pause", "btn-refresh", "authbar", "token-input", "btn-token", "kpis",
            "gateway", "btn-copy-base", "snippet-tabs", "snippet",
            "model-select", "model-meta", "model-count", "btn-apply-model", "btn-models",
            "avail-pick", "avail-trigger", "avail-trigger-label", "avail-drop",
            "avail-search", "avail-list", "avail-count", "btn-avail-all", "btn-avail-none",
            "btn-apply-available",
            "pool", "pool-note", "new-key", "new-account", "new-concurrency", "btn-add",
            "sk-note", "sk-state", "sk-create", "sk-name", "sk-note-input", "btn-sk-create",
            "sk-table-sec", "sk-history", "sk-hist-bar",
            "opt-strategy", "opt-rate-mode", "opt-qps", "opt-wait", "opt-attempts",
            "opt-backoff-mode", "opt-fixed-backoff", "btn-apply-options",
            "logbox", "btn-autoscroll", "btn-clearlog", "logfile", "toast",
            "page-title", "page-desc", "nav-pool-count", "side-dot", "side-status-text",
        )
        for identifier in ids:
            with self.subTest(id=identifier):
                self.assertIn(f'id="{identifier}"', DASHBOARD_HTML)

    def test_five_views_and_navigation(self):
        for view in ("overview", "access", "keys", "users", "runtime"):
            with self.subTest(view=view):
                self.assertIn(f'data-view="{view}"', DASHBOARD_HTML)
                self.assertIn(f'id="view-{view}"', DASHBOARD_HTML)
        self.assertIn('data-goto="access"', DASHBOARD_HTML)
        self.assertIn('data-goto="runtime"', DASHBOARD_HTML)
        self.assertIn("function switchView(name)", DASHBOARD_HTML)

    def test_removed_promotion_ui_does_not_return(self):
        for stale in ("智能一换一", "flash_lite", "opt-fx-enabled", "opt-fx-concurrency"):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, DASHBOARD_HTML)

    def test_render_helpers_target_new_layout(self):
        self.assertIn('data-metric="rate"', DASHBOARD_HTML)
        self.assertIn("KPI_ICONS", DASHBOARD_HTML)
        self.assertIn("模型冷却：", DASHBOARD_HTML)


if __name__ == "__main__":
    unittest.main()
