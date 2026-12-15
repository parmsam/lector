import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as lector
import db


def _fresh_db(path):
    database = db.get_db(path)
    database.t.articles.dataclass()
    return database


def test_old_absolute_pdf_paths_are_rewritten_on_open(tmp_path):
    path = tmp_path / "test.db"
    database = _fresh_db(path)
    pdf = db.create_article(database, title="P", markdown="# P", source_type="pdf",
                            pdf_path="/old/machine/markdown-reader2/data/pdfs/1.pdf")
    md = db.create_article(database, title="M", markdown="# M", source_type="paste")

    reopened = db.get_db(path)
    rows = {r["id"]: r["pdf_path"] for r in reopened.q("SELECT id, pdf_path FROM articles")}
    assert rows[pdf.id] == f"pdfs/{pdf.id}.pdf"
    assert rows[md.id] is None


def test_delete_removes_pdf_even_with_stale_stored_path(tmp_path, monkeypatch):
    database = _fresh_db(tmp_path / "test.db")
    monkeypatch.setattr(lector, "DB", database)
    monkeypatch.setattr(db, "PDF_DIR", tmp_path)
    article = db.create_article(database, title="P", markdown="# P", source_type="pdf",
                                pdf_path="/somewhere/that/no/longer/exists.pdf")
    kept = db.pdf_file(article.id)
    kept.write_bytes(b"%PDF-1.4")

    assert lector._delete_article_and_files(article.id)
    assert not kept.exists()


def test_mark_pdf_kept_stores_relative_path(tmp_path):
    database = _fresh_db(tmp_path / "test.db")
    article = db.create_article(database, title="P", markdown="# P", source_type="pdf")
    db.mark_pdf_kept(database, article.id)
    assert db.get_article(database, article.id).pdf_path == f"pdfs/{article.id}.pdf"
