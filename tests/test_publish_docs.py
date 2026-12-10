"""The dbt docs site is published without dbt's per-machine tracking ID."""

from grumble import publish


def test_docs_are_copied_with_the_tracking_id_blanked(tmp_path):
    target = tmp_path / "target"
    (target / "docs").mkdir(parents=True)
    (target / "docs" / "static_index.html").write_text(
        '<script>{"metadata": {"user_id": "fd7acf4a-0000-0000-0000-0ad13aa656cb", "x": 1}}</script>'
    )
    out = publish.publish_docs(target, tmp_path / "site")
    assert out is not None
    assert out == tmp_path / "site" / "dbt" / "index.html"
    html = out.read_text()
    assert "fd7acf4a" not in html
    assert '"user_id": null' in html


def test_no_docs_means_nothing_published(tmp_path):
    assert publish.publish_docs(tmp_path, tmp_path / "site") is None
