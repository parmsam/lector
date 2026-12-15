# Changelog

All notable changes to Lector are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

Add each change under **Unreleased** as it lands. When cutting a release,
rename that section to the new version and date, bump `pyproject.toml`, and
use the section as the GitHub release notes.

## [Unreleased]

### Added
- Tap the article's total time in the player to show the time remaining
  instead (`-12:34`, at your current speed); tap again to switch back.
  Each browser remembers your choice.
- `SETUP.md` (setting up a new Mac, including as an always-on server) and
  `MIGRATION.md` (moving your library to another machine).

### Fixed
- Deleting a PDF article now removes its original PDF even if the project
  folder has been renamed or moved since it was uploaded. Lector used to
  store each PDF's full path, which went stale after a move; it now finds
  the file from the article id, and updates old entries on startup.

## [1.3.0] - 2026-10-30

### Added
- Select several articles and folders on the library page at once: tap
  **Select**, check rows (or tap them), then move everything to a folder
  or delete it from the bar at the bottom. Checking a folder includes
  everything inside it, and a moved folder keeps its subfolders.
  **Select all** picks every top-level item, or every match while
  searching.
- Quarto `.qmd` files can be uploaded (single file, folder import or
  drag-and-drop). They're read like the rendered page, not the source:
  the YAML front matter is dropped and its `title:` becomes the heading,
  `#|` chunk options and hidden (`echo: false`) or raw chunks are removed,
  `::: {.callout-*}` blocks become callouts, other `:::` divs just show
  their contents, and `{#id}`/`{.class}` attributes and `{{< shortcodes >}}`
  are removed. `@fig-…`/`@sec-…` cross-references are read as "Figure",
  "Section" and so on, without numbers.
- `Start Lector.command` and `Stop Lector.command`: double-click in
  Finder to start or stop the server without opening a terminal yourself.
- Lector is now MIT licensed (see `LICENSE`).
- Obsidian markdown: `~~strikethrough~~` now displays as struck-through
  text; `[[wikilinks]]` show and are read as their label (the alias after
  `|`, or `Note > Heading` for a heading link) and `![[embeds]]` are
  dropped; `> [!note] Title` callouts render as colored callout boxes with
  their title read first; and `%%comments%%` are hidden and not read aloud
  (code blocks keep their `%%`).
- The library page's "open on your phone" line and ⋯ menu, and `start.sh`'s
  output, now also show the Mac's Bonjour URL (`http://<name>.local:5001`),
  which keeps working when the LAN IP changes. The README now explains that
  home screen installs are tied to the address they were installed from, and
  how to keep that address stable.
- Background playback: reading keeps going when you switch tabs or apps or
  lock the phone, and the lock screen, Control Center and headphone buttons
  can play/pause, skip sentences and scrub the current sentence.

### Changed
- Pausing and then playing again resumes mid-sentence instead of restarting
  the sentence.
- The project is renamed from `markdown-reader2` to `lector` to match the
  app's name: the GitHub repo is now
  [parmsam/lector](https://github.com/parmsam/lector) (old links redirect),
  and the Python package name matches.

### Fixed
- Images (`![alt](src)`) are no longer read aloud as "!alt".
- Italic text spanning several sentences (`*One. Two.*`) now shows as
  italic instead of plain text with stray asterisks, including web-clipped
  articles whose closing `*` sits on its own line after a line break.

## [1.2.2] - 2026-10-12

### Changed
- PDF import no longer runs OCR. marker-pdf 2.0's OCR needs a separate
  `llama-server` (llama.cpp) install plus a ~1.5GB model download, so
  imports now use each PDF's built-in text instead. Normal digital PDFs
  convert as before; scanned/image-only PDFs come out empty (install
  llama.cpp and re-enable OCR if you need them).

## [1.2.1] - 2026-10-12

### Fixed
- Page-number markers from PDF conversion (`<span id="page-182-0"></span>`)
  no longer show up as literal text in headings, the table of contents or
  the spoken text. A heading or paragraph that started with one was being
  skipped entirely during playback; it's now read aloud.
- The table of contents sidebar now stops above the player bar, so its last
  entries are no longer hidden behind it.

Some PDF-imported articles are split into sentences slightly differently
now, so their cached audio regenerates on first play and a saved reading
position may shift a little.

## [1.2.0] - 2026-10-12

### Changed
- Library redesigned to be calmer and more compact: one line per article
  (title plus a short detail line) instead of a bordered card, and folders
  as a simple collapsible list instead of boxes inside boxes.
- Each article shows its listening time, its source site for web articles,
  and a short date. The full URL moved to the article's ⋯ menu as
  "Open original".
- Folders start collapsed, and the library remembers which ones you opened.
  A folder that only holds one subfolder is shown as a single combined row.
- The version is a pill next to the Lector name (linking to that release's
  notes), with a GitHub button beside it; "Check for updates", the changelog
  and the repo link are in a ⋯ menu in the top bar.
  On the server machine itself, the network address for opening Lector on
  your phone is now one slim line under the search box (and in that menu).

### Added
- **Continue listening** section at the top of the library with the
  articles you're partway through, most recently played first.
- Progress bar and "% · time left" on every article you've started.
- Search box that filters the whole library, including inside folders, as
  you type. Press `/` to jump to it and `Esc` to clear it.
- Drag and drop files onto the library to add them, or drop them onto a
  folder to add them there.
- The table of contents follows playback: the section being read is
  highlighted (and kept in view in a long list). On phones, where the
  contents start collapsed, the current section is named next to
  "Contents".
- Sentences get a light tint on hover to show you can click them to start
  reading there, and first-time readers see a one-line tip saying so.
- A sentence pulses while its audio is still being generated, so the wait
  doesn't look like a hang.

### Fixed
- "Recently added" sorting showed the oldest articles first.

## [1.1.0] - 2026-10-12

### Added
- Markdown tables render as real tables, and each row is read aloud.
- Headings get word-by-word highlighting, like paragraphs.
- Check-for-updates banner on the library page, plus a manual
  "Check for updates" link in the top bar.
- Expand all / Collapse all buttons for folders.

### Changed
- App version shown in the top bar instead of the library footer.

### Fixed
- Bold text and headings are read sentence by sentence. A heading with its
  body directly underneath used to be read as one long chunk.
- Bold or highlighted text that spans several sentences keeps its
  formatting on each sentence.
- Stray `**` no longer shows around bold punctuation from some ebook
  conversions.
- Cached audio is checked against its sentence text, so a change in how
  articles are split can't play the wrong sentence's audio.

## [1.0.0] - 2026-07-30

First tagged release of the rewrite as a network-accessible web app.

### Added
- Personal article library (paste markdown, upload .md/.txt/PDF, or add by
  URL) backed by SQLite, with nested folders and per-folder sorting.
- Kokoro TTS playback with real-time sentence and word highlighting, a
  seekable whole-article playhead, and speeds from 0.5x to 2.5x.
- Table of contents with click-to-jump, and click any sentence to jump there.
- Reading progress (position, voice, speed) saved per article and shared
  across every device on your network.
- Mobile support: Add to Home Screen, Android/iOS share target for adding
  links, light/dark theme.

[Unreleased]: https://github.com/parmsam/lector/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/parmsam/lector/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/parmsam/lector/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/parmsam/lector/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/parmsam/lector/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/parmsam/lector/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/parmsam/lector/releases/tag/v1.0.0
