import pytest

pw = pytest.importorskip("playwright.sync_api")


def test_rendered_pages_use_central_time(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "UTC")  # GitHub's runners use UTC
    from nwa import render
    page = tmp_path / "t.html"
    page.write_text("<html><body><p id=t></p><script>document.getElementById('t').textContent="
                    "new Date(Date.UTC(2027,4,9,0,0)).toLocaleString('en-US',{hour:'numeric'})</script></body></html>")
    try:
        html = render.render_fetch(page.as_uri())
    finally:
        render.close()
    assert "7 PM" in html
