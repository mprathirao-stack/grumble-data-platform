"""The dbt docs site is published with nothing about the machine it was built on."""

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


def test_local_folders_in_the_docs_are_replaced_by_their_names_in_the_repo(tmp_path):
    """dbt writes absolute paths when given them (the scheduled run's data folder is absolute)."""
    project, data = tmp_path / "checkout", tmp_path / "shared" / "data"
    target = tmp_path / "target"
    (target / "docs").mkdir(parents=True)
    (target / "docs" / "static_index.html").write_text(
        f'{{"root_path": "{project}/transform", '
        f'"compiled_path": "{project}/transform/target/compiled/x.sql", '
        f'"sql": "select * from iceberg_scan(\'{data}/bronze/complaints\')"}}'
    )
    html = publish.publish_docs(target, tmp_path / "site", {data: "data", project: "."})
    assert html is not None
    text = html.read_text()
    assert str(tmp_path) not in text
    assert '"root_path": "./transform"' in text
    assert "iceberg_scan('data/bronze/complaints')" in text


def test_by_default_the_project_and_data_folders_are_replaced(tmp_path, monkeypatch):
    from grumble import paths

    monkeypatch.setattr(paths, "PROJECT_ROOT", tmp_path / "repo")
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "repo" / "data")
    target = tmp_path / "target"
    (target / "docs").mkdir(parents=True)
    (target / "docs" / "static_index.html").write_text(
        f'"{tmp_path}/repo/data/x" "{tmp_path}/repo/y"'
    )
    html = publish.publish_docs(target, tmp_path / "site")
    assert html is not None
    assert html.read_text() == '"data/x" "./y"'
