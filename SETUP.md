# Setting up Lector on a new Mac

A from-scratch checklist for getting Lector running on a fresh machine (e.g.
a Mac mini you want to leave on as a home server). For moving an existing
library over from another machine, do this first, then follow
[`MIGRATION.md`](MIGRATION.md).

## Requirements

- A Mac with **Apple Silicon** (M1 or later). MLX, and so the TTS, does not
  run on Intel Macs, Linux, or Windows.
- About 2 GB free disk for the Python environment and model weights, plus
  room for your library and audio cache.
- Internet access for the first run (dependencies and model downloads).
  After that, everything except adding articles by URL and the update check
  works offline.

## 1. Install the tools

```bash
xcode-select --install          # Apple's command-line tools (git, compilers)

# Homebrew, if it isn't installed yet (see https://brew.sh)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

brew install espeak-ng uv       # phonemizer backend + Python package manager
```

You don't need to install Python yourself: the project is pinned to 3.12
(`.python-version`) and `uv` downloads it.

## 2. Get the code

```bash
mkdir -p ~/Documents/01-projects
cd ~/Documents/01-projects
git clone https://github.com/parmsam/lector.git
cd lector
```

To run a specific release instead of the latest `main`:
`git checkout v1.3.0` (see `git tag` for the list).

## 3. Install dependencies

```bash
uv sync
```

This creates `.venv/` with everything in `uv.lock`, including the spaCy
English model. It takes a few minutes the first time.

Optional check that the install is healthy:

```bash
uv run pytest tests/
```

## 4. First run

```bash
./start.sh
```

Or double-click **`Start Lector.command`** in Finder. The first time, macOS
may block it as a downloaded file: right-click it and choose **Open** once.

The first start:

- creates `data/` (the library database, PDF originals and audio cache);
- downloads the Kokoro voice model (~340 MB) from Hugging Face into
  `~/.cache/huggingface/hub/`, so the first launch is slow;
- prints the **Local**, **LAN** and **mDNS** URLs to open.

The first PDF upload separately downloads marker-pdf's OCR/layout models
(~1.5 GB, also into `~/.cache/huggingface/hub/`), so expect that one to be
slow too.

macOS will ask whether Python may accept incoming network connections. Click
**Allow**, or other devices on your network can't reach the server.

Open `http://localhost:5001`, add a short article, and press play to confirm
the voice works.

## 5. Give it a stable address

Phones and tablets that add Lector to their home screen are tied to the exact
address they installed from. Before installing it on any device:

- **Reserve the Mac's IP on your router** (often called "DHCP reservation" or
  "static lease"), or
- use the **mDNS** name `start.sh` prints (`http://<LocalHostName>.local:5001`;
  `scutil --get LocalHostName` shows it). To pick a nicer name, set it in
  **System Settings → General → Sharing → Local hostname** (for example
  `lector` gives `http://lector.local:5001`).

The README's "Mobile: home screen + sharing links in" section covers the
Android install and the iOS share-sheet Shortcut.

## 6. Optional: run it as an always-on server

For a Mac mini or another machine that stays on:

- **Keep it awake:** System Settings → Energy (or Battery → Options on a
  laptop) → turn on **Prevent automatic sleeping when the display is off**.
- **Come back after a power cut:** in the same pane, turn on **Start up
  automatically after a power failure**.
- **Start Lector at login:** System Settings → General → Login Items → **+**
  under "Open at Login" → choose `Start Lector.command`. It opens a Terminal
  window running the server; leave that window open.
- **Log in automatically** (so the login item runs after a reboot with no one
  at the keyboard): System Settings → Users & Groups → Automatically log in
  as. Not available while FileVault is on.
- **Manage it remotely:** System Settings → General → Sharing → turn on
  **Remote Login** (SSH) and/or **Screen Sharing**, so you can run
  `./stop.sh`, `git pull` and `./start.sh` from another computer.

## Updating

Lector shows a notice when a newer release is on GitHub, but it never updates
itself. To update:

```bash
cd ~/Documents/01-projects/lector
git pull
uv sync
./start.sh        # stops the running server first, then starts the new code
```

Database changes are applied automatically on startup (new columns are added
to an existing `library.db`), so updating never needs a manual migration step.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `uv sync` fails building spaCy or another package | Check `uv run python --version` is 3.12.x; `uv python install 3.12` then `uv sync` again. |
| Playback fails, log mentions espeak | `brew install espeak-ng` (or `brew reinstall espeak-ng`). |
| Other devices can't connect | Allow Python in System Settings → Network → Firewall → Options; check both devices are on the same network; try the LAN IP instead of the `.local` name. |
| "Address already in use" | Another copy is running: `./stop.sh`, or start on another port with `PORT=5002 ./start.sh`. |
| PDF upload fails | See README "Known limitations": converting the PDF to markdown with another tool and pasting it in always works. |
