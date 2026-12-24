"""Tests for the page route: dashboard_server.py serves dashboard.html at GET /."""

import os
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer
from dashboard_server_process import dashboard_server
from playwright.sync_api import expect, sync_playwright

from dashboard_server import DashboardServer
from metrics_store import MetricsStore

PAGE = Path(__file__).resolve().parent.parent / 'dashboard.html'
TOKEN = 'test-token-value'
CHART_CDN = 'https://cdn.jsdelivr.net/**'


def _client(tmp_path: Path, auth_token: str = '') -> TestClient:
    server = DashboardServer(metrics_dir=tmp_path, auth_token=auth_token)
    return TestClient(TestServer(server.app))


async def test_page_is_served_as_uncached_html(tmp_path, monkeypatch):
    # The page comes from the module's folder, not the working or metrics folder.
    (tmp_path / 'dashboard.html').write_text('not the dashboard')
    monkeypatch.chdir(tmp_path)

    async with _client(tmp_path) as client:
        resp = await client.get('/')

        assert resp.status == 200
        assert resp.content_type == 'text/html'
        assert resp.headers['Cache-Control'] == 'no-cache'
        assert await resp.read() == PAGE.read_bytes()


async def test_no_other_file_is_served(tmp_path):
    async with _client(tmp_path) as client:
        for path in ('/dashboard.html', '/dashboard_server.py', '/.env', '/README.MD'):
            assert (await client.get(path)).status == 404, path


async def test_page_needs_no_token_but_metrics_and_ws_do(tmp_path):
    async with _client(tmp_path, auth_token=TOKEN) as client:
        assert (await client.get('/')).status == 200
        assert (await client.get('/api/metrics')).status == 401
        assert (await client.get('/ws')).status == 401


async def test_foreign_origin_on_ws_is_still_rejected(tmp_path):
    async with _client(tmp_path) as client:
        resp = await client.get(
            '/ws',
            headers={
                'Origin': 'https://evil.example.com',
                'Connection': 'Upgrade',
                'Upgrade': 'websocket',
                'Sec-WebSocket-Version': '13',
                'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==',
            },
        )

        assert resp.status == 403


def _save_one_agent(metrics_dir: Path) -> None:
    store = MetricsStore(project_name='agent-status-dashboard', metrics_dir=metrics_dir)
    state = store.load()
    state['total_sessions'] = 7
    state['agents']['page_test_agent'] = {
        'agent_name': 'page_test_agent',
        'success_rate': 1.0,
        'successful_invocations': 1,
        'total_invocations': 1,
        'total_cost_usd': 0.0,
    }
    store.save(state)


def test_browser_opens_page_and_gets_data_and_live_updates(tmp_path):
    """The real server on a free port, with no origin configuration and no network."""
    _save_one_agent(tmp_path)

    with dashboard_server(tmp_path) as port, sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.route(CHART_CDN, lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{port}/')

            expect(page.locator('#agent-cards .card-title')).to_contain_text('page_test_agent')
            expect(page.locator('#connection-status')).to_have_class(
                'connection-status connected'
            )
        finally:
            browser.close()


def test_browser_says_a_token_is_required_on_401(tmp_path):
    def server_env(port: int) -> dict[str, str]:
        return {**os.environ, 'DASHBOARD_API_TOKEN': TOKEN}

    with (
        dashboard_server(tmp_path, env_for_port=server_env) as port,
        sync_playwright() as playwright,
    ):
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.route(CHART_CDN, lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{port}/')

            expect(page.locator('#stats-grid .error-message')).to_contain_text(
                'requires a token and this page cannot supply one'
            )
        finally:
            browser.close()
