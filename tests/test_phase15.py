"""Phase 15A tests: website builder and auto-start."""
import pytest

from tools import startup
from tools.site_builder import MAX_FILE_BYTES, SiteBuilder, SiteError, slugify


def test_landing_page_is_built_and_escaped(tmp_path):
    builder = SiteBuilder(tmp_path)
    folder = builder.build_landing(
        "My Cafe", "<script>alert(1)</script>", "Fresh chai",
        [{"heading": "Menu", "text": "Chai & more"}],
    )
    for name in ("index.html", "style.css", "script.js"):
        assert (folder / name).is_file()
    page = (folder / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;" in page
    assert "Chai &amp; more" in page
    assert builder.list_sites() == ["my-cafe"]


def test_unknown_theme_and_empty_name_refused(tmp_path):
    builder = SiteBuilder(tmp_path)
    with pytest.raises(SiteError):
        builder.build_landing("x", "t", "s", [], theme="neon")
    with pytest.raises(SiteError):
        slugify("!!!")


@pytest.mark.parametrize("bad", ["../evil.html", "sub/../../x.html", "run.exe", "/abs.html", ""])
def test_bad_file_names_write_nothing(tmp_path, bad):
    builder = SiteBuilder(tmp_path)
    with pytest.raises(SiteError):
        builder.write_files("demo", {"index.html": "ok", bad: "x"})
    assert not (tmp_path / "demo").exists()
    assert not (tmp_path.parent / "evil.html").exists()


def test_site_needs_index_and_size_limit(tmp_path):
    builder = SiteBuilder(tmp_path)
    with pytest.raises(SiteError):
        builder.write_files("demo", {"a.html": "x"})
    with pytest.raises(SiteError):
        builder.write_files("demo", {"index.html": "x" * (MAX_FILE_BYTES + 1)})
    folder = builder.write_files("demo", {"index.html": "<h1>hi</h1>", "css/app.css": "body{}"})
    assert (folder / "css" / "app.css").is_file()


def test_preview_opens_browser(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    builder = SiteBuilder(tmp_path)
    builder.write_files("demo", {"index.html": "<h1>hi</h1>"})
    builder.preview("demo")
    assert opened and opened[0].startswith("file:///")
    with pytest.raises(SiteError):
        builder.preview("missing")


def test_startup_install_status_uninstall(tmp_path):
    fake_python = tmp_path / "pythonw.exe"
    folder = tmp_path / "Startup"
    path = startup.install(project_root=tmp_path, folder=folder, python_exe=fake_python)
    assert startup.is_installed(folder)
    text = path.read_text(encoding="utf-16")
    assert "main.py" in text and "--hud" in text and "pythonw.exe" in text
    assert startup.uninstall(folder) is True
    assert not startup.is_installed(folder)
    assert startup.uninstall(folder) is False


def test_startup_rejects_unknown_options(tmp_path):
    with pytest.raises(startup.StartupError):
        startup.build_script(tmp_path, tmp_path / "pythonw.exe", "--delete-everything")