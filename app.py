"""Locally-hosted markdown/PDF read-aloud article library.

Entry point: wires together db.py (library persistence), segmentation.py +
render.py (markdown -> segments/TOC/display HTML), tts.py (Kokoro generation +
disk cache), and pdf_ingest.py (PDF -> markdown), behind a FastHTML app served
on the local network (see LEARNINGS.md / CLAUDE.md for the design rationale).
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from fasthtml.common import (
    FastHTML, FileResponse, JSONResponse, RedirectResponse, Request, Response, serve,
)

import cache
import components as comp
import db
import pdf_ingest
import qmd_ingest
import tts
import update_check
import url_ingest
from render import render_document
from segmentation import segment_document

DB = db.get_db()
STATIC_DIR = Path(__file__).resolve().parent / "static"
PORT = int(os.getenv("PORT", 5001))


def _startup():
    tts.load_model()
    threading.Thread(target=cache.gc_orphaned_audio_cache, args=(DB,), daemon=True).start()
    # Kicks off the first background version check so the cache is warm by
    # the time anyone loads the library page, rather than every process's
    # first page load doing a synchronous-feeling wait for nothing.
    update_check.get_available_update(comp.APP_VERSION)


def _get_lan_ip() -> str | None:
    """Best-effort LAN-facing IP via the "UDP connect" trick -- no packets are
    actually sent (UDP connect() just picks a route/local address), this
    just asks the OS which local interface/address it would use to reach an
    external host, which is exactly the address other devices on the LAN
    need to reach this server at."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def _get_mdns_host() -> str | None:
    """This Mac's Bonjour name (e.g. "Sams-MacBook-Pro.local"). Unlike the
    DHCP-assigned IP it survives IP changes, so it's the address to use for
    a home screen install. Read live (not cached) since macOS can rename the
    host on a name conflict."""
    try:
        out = subprocess.run(
            ["scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    name = out.stdout.strip()
    return f"{name}.local" if out.returncode == 0 and name else None


app = FastHTML(pico=False, on_startup=_startup)


def _derive_title(markdown: str, fallback: str) -> str:
    m = re.search(r"^#{1,6}\s+(.+)", markdown, re.MULTILINE)
    if m:
        return m.group(1).strip()[:200]
    return fallback


# ---------------------------------------------------------------- static files

@app.get("/static/{fname:path}")
def get_static(fname: str):
    path = STATIC_DIR / fname
    if not path.resolve().is_relative_to(STATIC_DIR.resolve()) or not path.exists():
        return Response(status_code=404)
    # Safe to cache forever: components.py's `?v={_STATIC_VERSION}` query
    # param (fixed per-process) changes on every restart, which is the only
    # time these files change (see LEARNINGS.md's iOS Safari stale-cache entry).
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/favicon.ico")
def get_favicon_ico():
    # Browsers/tools probe this fixed path directly regardless of the
    # <link rel="icon"> tag in _head() -- serve the same SVG mark there too
    # so it doesn't 404 (browsers go by content-type/sniffing for favicons,
    # not the ".ico" extension in the URL).
    return get_static("favicon.svg")


# ---------------------------------------------------------------- library

# Narration pace at 1.0x -- matches player.js's DEFAULT_WORDS_PER_SECOND (2.5).
_WORDS_PER_MINUTE = 150
# content_hash -> spoken word count per segment (code segments count 0, since
# the player skips them). Keyed by hash so an edit naturally misses; pruned to
# the current library's hashes on every library render.
_segment_words_cache: dict[str, list[int]] = {}


def _segment_word_counts(article) -> list[int]:
    counts = _segment_words_cache.get(article.content_hash)
    if counts is None:
        doc = segment_document(article.markdown)
        counts = [0 if seg.type == "code" else len(seg.text.split()) for seg in doc.segments]
        _segment_words_cache[article.content_hash] = counts
    return counts


def _library_stats(articles: list) -> dict[int, comp.ArticleStats]:
    """Listening time and progress for each article's library row.

    Progress is measured in words (not segments), so a long paragraph counts
    for more than a one-word heading. Time left uses the speed the article
    was last played at."""
    stats = {}
    for a in articles:
        counts = _segment_word_counts(a)
        total = sum(counts)
        progress = None
        minutes_left = None
        finished = False
        idx = a.last_segment_index
        if idx is not None and idx >= 0 and total:
            done = sum(counts[:idx])
            progress = done / total
            minutes_left = (total - done) / (_WORDS_PER_MINUTE * (a.last_speed or 1.0))
            finished = idx >= len(counts) - 1
        stats[a.id] = comp.ArticleStats(
            minutes=total / _WORDS_PER_MINUTE, progress=progress,
            minutes_left=minutes_left, finished=finished,
        )
    live = {a.content_hash for a in articles}
    for h in list(_segment_words_cache):
        if h not in live:
            del _segment_words_cache[h]
    return stats


@app.get("/")
def get_library(request: Request, notice: str = "", sort: str = db.DEFAULT_SORT):
    # Only worth showing when browsing from the same machine -- if you're
    # already on another device's browser you're already using the LAN URL.
    lan_url = mdns_url = None
    if request.client and request.client.host in ("127.0.0.1", "::1"):
        lan_ip = _get_lan_ip()
        if lan_ip:
            lan_url = f"http://{lan_ip}:{PORT}"
        mdns_host = _get_mdns_host()
        if mdns_host:
            mdns_url = f"http://{mdns_host}:{PORT}"
    articles = db.list_articles(DB, sort=sort)
    return comp.library_page(
        articles, lan_url=lan_url, mdns_url=mdns_url, notice=notice, sort=sort,
        stats=_library_stats(articles),
        folder_sort_overrides=db.get_folder_sort_overrides(DB),
        update_available=update_check.get_available_update(comp.APP_VERSION),
    )


@app.get("/api/check-update")
def get_check_update():
    # Manual "check for updates" click -- bypasses the passive cache TTL, so
    # it's the one place a synchronous (up to a few seconds) GitHub API call
    # is acceptable.
    update = update_check.force_check(comp.APP_VERSION)
    return JSONResponse({
        "update": update,
        "url": update_check.release_url(update) if update else None,
    })


@app.get("/add")
def get_add(url: str = "", text: str = "", error: str = "", autofetch: bool = False):
    # `url` (and optionally `autofetch=1`) let a share action hand off a
    # shared link by opening this page directly -- an iOS Shortcut in the
    # Share Sheet (see README's "Mobile: home screen + sharing links in"), or
    # Android's native
    # Share Target (static/manifest.json's share_target, once this app is
    # added to the home screen). Android apps commonly put the shared link in
    # `text` rather than the dedicated `url` field, so fall back to pulling a
    # URL out of that. `error` round-trips a failed /articles/url attempt so
    # the user sees why, with the URL still filled in instead of retyping it.
    if not url and text:
        m = re.search(r"https?://\S+", text)
        if m:
            url = m.group(0)
    return comp.add_article_page(url=url, error=error, autofetch=autofetch, folders=db.list_folders(DB))


@app.post("/articles")
def post_article(title: str = "", markdown: str = "", folder: str = ""):
    markdown = markdown.strip()
    if not markdown:
        return RedirectResponse("/add", status_code=303)
    final_title = title.strip() or _derive_title(markdown, "Untitled")
    article = db.create_article(DB, title=final_title, markdown=markdown, source_type="paste", folder=folder)
    return RedirectResponse(f"/article/{article.id}", status_code=303)


@app.post("/articles/url")
def post_article_url(url: str = "", use_page_title: bool = False, folder: str = ""):
    url = url.strip()
    if not url:
        return RedirectResponse("/add", status_code=303)
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = f"https://{url}"

    def _fail(message: str):
        return RedirectResponse(f"/add?url={quote(url)}&error={quote(message)}", status_code=303)

    try:
        page_title, markdown = url_ingest.fetch_article(url)
    except Exception:
        return _fail("Couldn't fetch that page -- it may be down, or blocking automated readers. "
                      "Try again, or paste the content directly instead.")

    markdown = markdown.strip()
    if not markdown:
        return _fail("Fetched that page, but it had no readable content.")

    final_title = (page_title.strip() if use_page_title else "") or _derive_title(markdown, page_title.strip() or "Untitled")
    article = db.create_article(
        DB, title=final_title, markdown=markdown, source_type="url", original_filename=url, folder=folder,
    )
    return RedirectResponse(f"/article/{article.id}", status_code=303)


def _create_article_from_upload(filename: str, raw: bytes, *, folder: str | None, use_filename_as_title: bool):
    """Shared by the single-file and folder-upload routes below: turns one
    uploaded file's bytes into a library article, or returns None if its
    extension isn't one of the supported types (caller decides what that
    means -- redirect back for a single file, just skip it for a folder)."""
    suffix = Path(filename).suffix.lower()
    stem = Path(filename).stem

    def _title_for(markdown: str) -> str:
        return stem if use_filename_as_title else _derive_title(markdown, stem)

    if suffix in (".md", ".markdown", ".txt"):
        markdown = raw.decode("utf-8", errors="replace")
        return db.create_article(
            DB, title=_title_for(markdown),
            markdown=markdown, source_type="markdown_file", original_filename=filename, folder=folder,
        )

    if suffix == ".qmd":
        markdown = qmd_ingest.qmd_to_markdown(raw.decode("utf-8", errors="replace"))
        return db.create_article(
            DB, title=_title_for(markdown),
            markdown=markdown, source_type="qmd", original_filename=filename, folder=folder,
        )

    if suffix == ".pdf":
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            markdown = pdf_ingest.convert_pdf_to_markdown(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

        article = db.create_article(
            DB, title=_title_for(markdown),
            markdown=markdown, source_type="pdf", original_filename=filename, folder=folder,
        )
        if pdf_ingest.KEEP_ORIGINAL_PDFS:
            db.pdf_file(article.id).write_bytes(raw)
            db.mark_pdf_kept(DB, article.id)
        return article

    return None


@app.post("/articles/upload")
async def post_article_upload(request: Request):
    form = await request.form()
    upload = form.get("file")
    if upload is None or not getattr(upload, "filename", None):
        return RedirectResponse("/add", status_code=303)

    filename = upload.filename
    raw = await upload.read()
    # Unchecked checkboxes submit no field at all, so absence means "off".
    use_filename_as_title = "use_filename_as_title" in form
    folder = form.get("folder") or ""

    article = _create_article_from_upload(filename, raw, folder=folder, use_filename_as_title=use_filename_as_title)
    if article is None:
        return RedirectResponse("/add", status_code=303)
    return RedirectResponse(f"/article/{article.id}", status_code=303)


@app.post("/articles/upload-folder")
async def post_articles_upload_folder(request: Request):
    # Files come from a <input type=file webkitdirectory multiple>, but a
    # plain native form submission of that input does NOT expose each file's
    # webkitRelativePath (a JS-only File property) to the server -- only its
    # bare basename ends up in the multipart filename. So static/upload.js
    # submits this one via fetch()+FormData instead, explicitly setting each
    # part's filename to file.webkitRelativePath (FormData.append's filename
    # argument), which *is* preserved through to Starlette's UploadFile.filename
    # here -- e.g. "MyNotes/sub/note.md" -- letting us rebuild the folder
    # structure the user actually picked rather than dumping everything flat.
    form = await request.form()
    uploads = form.getlist("file")
    # Optional: replaces the picked folder's own top-level name in every
    # resulting path (e.g. importing "MyNotes" *into* an existing "Reference"
    # folder) while preserving whatever nesting was under it. Left blank, the
    # picked folder's own name is kept as-is.
    folder_prefix = db.normalize_folder(form.get("folder_prefix") or "")

    created = 0
    skipped = []
    for upload in uploads:
        filename = getattr(upload, "filename", None)
        if not filename:
            continue
        parts = Path(filename).parts
        dir_parts, basename = parts[:-1], parts[-1]
        if folder_prefix is not None and dir_parts:
            dir_parts = tuple(folder_prefix.split("/")) + dir_parts[1:]
        folder = "/".join(dir_parts) if dir_parts else folder_prefix

        raw = await upload.read()
        article = _create_article_from_upload(basename, raw, folder=folder, use_filename_as_title=True)
        if article is None:
            skipped.append(basename)
        else:
            created += 1

    if created == 0:
        return RedirectResponse(
            f"/add?error={quote('No supported files (.md/.markdown/.qmd/.txt/.pdf) found in that folder.')}",
            status_code=303,
        )
    notice = f"Imported {created} article{'s' if created != 1 else ''}"
    if skipped:
        notice += f" ({len(skipped)} file{'s' if len(skipped) != 1 else ''} skipped, unsupported type)"
    notice += "."
    return RedirectResponse(f"/?notice={quote(notice)}", status_code=303)


def _delete_article_and_files(article_id: int) -> bool:
    """Delete an article plus everything stored for it outside the row (its
    cached audio and kept original PDF). False if it was already gone."""
    article = db.delete_article(DB, article_id)
    if article is None:
        return False
    cache.delete_article_cache(article.content_hash, DB)
    # Derived from the id, not the stored pdf_path, so a library copied from
    # another machine (or an older version's absolute path) still cleans up.
    db.pdf_file(article.id).unlink(missing_ok=True)
    return True


def _within(folder: str | None, path: str) -> bool:
    return bool(folder) and (folder == path or folder.startswith(path + "/"))


@app.post("/article/{article_id}/move")
def post_article_move(article_id: int, folder: str = ""):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response("Not found", status_code=404)
    db.set_article_folder(DB, article_id, folder)
    return RedirectResponse("/", status_code=303)


@app.post("/folders/rename")
def post_folder_rename(old_path: str = "", new_path: str = ""):
    db.rename_folder(DB, old_path, new_path)
    return RedirectResponse("/", status_code=303)


@app.post("/folders/delete")
def post_folder_delete(path: str = ""):
    # Finder-style: deleting a folder deletes everything inside it (and any
    # sub-folders), not just the grouping. Reuses the same per-article
    # cleanup as the single-article DELETE route below (cache + pdf file),
    # since a folder is just a path string on N articles, not a real
    # container with its own storage to clean up.
    articles = db.get_articles_in_folder(DB, path)
    for article in articles:
        _delete_article_and_files(article.id)
    db.clear_folder_sort_overrides(DB, path)
    count = len(articles)
    notice = f"Deleted folder \"{path}\" and {count} article{'s' if count != 1 else ''}."
    return RedirectResponse(f"/?notice={quote(notice)}", status_code=303)


@app.post("/library/bulk")
async def post_library_bulk(request: Request):
    # The library page's multi-select bar (static/library.js): one action
    # applied to any mix of articles and folders. A selected folder covers
    # everything inside it, so a selected article that's already inside a
    # selected folder is left to the folder rather than handled twice --
    # moving it on its own would pull it out of the folder's subtree.
    form = await request.form()
    action = form.get("action") or ""
    folders = sorted({p for p in (db.normalize_folder(f) for f in form.getlist("folder")) if p})
    # Drop folders nested inside another selected folder (same reasoning).
    folders = [p for p in folders if not any(p != q and _within(p, q) for q in folders)]
    ids = {int(i) for i in form.getlist("article_id") if str(i).isdigit()}
    articles = [a for a in (db.get_article(DB, i) for i in ids) if a is not None]
    articles = [a for a in articles if not any(_within(a.folder, p) for p in folders)]

    if action == "delete":
        count = sum(_delete_article_and_files(a.id) for a in articles)
        for path in folders:
            for article in db.get_articles_in_folder(DB, path):
                count += _delete_article_and_files(article.id)
            db.clear_folder_sort_overrides(DB, path)
        notice = f"Deleted {count} article{'s' if count != 1 else ''}."
    elif action == "move":
        target = db.normalize_folder(form.get("target") or "")
        for a in articles:
            db.set_article_folder(DB, a.id, target)
        skipped = 0
        for path in folders:
            name = path.rsplit("/", 1)[-1]
            new_path = f"{target}/{name}" if target else name
            if target and _within(target, path):
                skipped += 1  # can't move a folder into itself
                continue
            db.rename_folder(DB, path, new_path)
        moved = len(articles) + len(folders) - skipped
        notice = f"Moved {moved} item{'s' if moved != 1 else ''} to {target or 'no folder'}."
        if skipped:
            notice += f" ({skipped} folder{'s' if skipped != 1 else ''} skipped: can't move a folder into itself.)"
    else:
        return Response("Unknown action", status_code=400)
    return RedirectResponse(f"/?notice={quote(notice)}", status_code=303)


@app.post("/folders/sort")
def post_folder_sort(folder: str = "", sort: str = ""):
    # Empty/"inherit" clears the override -- back to inheriting from the
    # nearest ancestor's own sort, or ultimately the global "Sort by".
    if not sort or sort == "inherit":
        db.clear_folder_sort(DB, folder)
    else:
        db.set_folder_sort(DB, folder, sort)
    return RedirectResponse("/", status_code=303)


@app.get("/article/{article_id}")
def get_article(article_id: int):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response("Not found", status_code=404)
    body_html, doc = render_document(article.markdown)
    return comp.article_page(article, body_html, doc.toc)


@app.get("/article/{article_id}/edit")
def get_article_edit(article_id: int):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response("Not found", status_code=404)
    return comp.edit_article_page(article)


@app.post("/article/{article_id}/edit")
def post_article_edit(article_id: int, title: str = "", markdown: str = ""):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response("Not found", status_code=404)
    markdown = markdown.strip()
    if not markdown:
        return RedirectResponse(f"/article/{article_id}/edit", status_code=303)
    db.update_article_markdown(DB, article_id, markdown)
    if title.strip():
        db.get_articles_table(DB).update({"title": title.strip()}, article_id)
    return RedirectResponse(f"/article/{article_id}", status_code=303)


@app.delete("/article/{article_id}")
def delete_article(article_id: int):
    _delete_article_and_files(article_id)
    return Response(status_code=200)


# ---------------------------------------------------------------- TTS API

@app.get("/api/voices")
def get_voices():
    return JSONResponse(tts.VOICES)


def _segment_text_for(article, segment_index: int) -> str | None:
    from segmentation import segment_document
    doc = segment_document(article.markdown)
    if 0 <= segment_index < len(doc.segments):
        return doc.segments[segment_index].text
    return None


@app.get("/api/tts/{article_id}/{segment_index}")
def get_tts_audio(article_id: int, segment_index: int, voice: str = tts.DEFAULT_VOICE, speed: float = tts.DEFAULT_SPEED):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response(status_code=404)
    text = _segment_text_for(article, segment_index)
    if text is None:
        return Response(status_code=404)
    result = tts.get_or_generate(article.content_hash, segment_index, text, voice, speed)
    if result is None:
        return Response(status_code=422)
    return Response(content=result.wav_bytes, media_type="audio/wav")


@app.get("/api/tts/{article_id}/{segment_index}/timings")
def get_tts_timings(article_id: int, segment_index: int, voice: str = tts.DEFAULT_VOICE, speed: float = tts.DEFAULT_SPEED):
    article = db.get_article(DB, article_id)
    if article is None:
        return Response(status_code=404)
    text = _segment_text_for(article, segment_index)
    if text is None:
        return Response(status_code=404)
    result = tts.get_or_generate(article.content_hash, segment_index, text, voice, speed)
    if result is None:
        return JSONResponse({"duration": 0, "word_timings": []}, status_code=422)
    return JSONResponse({"duration": result.duration, "word_timings": result.word_timings})


@app.post("/api/articles/{article_id}/progress")
async def post_progress(article_id: int, request: Request):
    body = await request.json()
    db.update_progress(
        DB, article_id,
        segment_index=int(body.get("segment_index", -1)),
        voice=body.get("voice", tts.DEFAULT_VOICE),
        speed=float(body.get("speed", tts.DEFAULT_SPEED)),
    )
    return JSONResponse({"ok": True})


@app.post("/api/cache/gc")
def post_cache_gc():
    removed = cache.gc_orphaned_audio_cache(DB)
    return JSONResponse({"removed": removed})


if __name__ == "__main__":
    # Explicit port (rather than letting serve() re-read $PORT itself) so it
    # can never diverge from the PORT the LAN-URL banner above was built with.
    serve(reload=False, port=PORT)
