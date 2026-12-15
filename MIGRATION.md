# Moving Lector to another machine

How to move your library (articles, folders, reading progress, PDFs and
cached audio) from one Mac to another, for example from a laptop to a Mac
mini that stays on.

Everything Lector stores lives in the project's `data/` folder, and nothing
in it depends on where that folder is, so it can go anywhere. The code comes
from git, so the move is: set up the new machine, copy `data/` across, and
point your devices at the new address.

## What to move

| Path (in the project folder) | What it is | Move it? |
|---|---|---|
| `data/library.db` | All articles, folders, per-folder sort, reading progress | **Yes** — this is the library |
| `data/pdfs/` | Original PDF uploads, named `<article id>.pdf` | **Yes** |
| `data/audio_cache/` | Generated speech, keyed by content hash | Optional — saves re-generating audio for articles you've already listened to |
| `data/library.db-wal`, `-shm` | SQLite's write-ahead log | Only if the server is stopped; see step 2 |
| `data/server.pid`, `data/server.log` | Runtime files for the old machine | No |
| `.sesskey` | Browser session signing key | No — a new one is created; nothing in Lector depends on it |
| `.venv/` | Python environment | No — `uv sync` builds a fresh one |
| `~/.cache/huggingface/hub/models--prince-canuma--Kokoro-82M` | Voice model (~340 MB) | Optional — downloads again on first start |
| `~/.cache/huggingface/hub/models--datalab-to--surya*` | PDF OCR/layout models (~1.5 GB) | Optional — downloads again on first PDF upload |

## 1. Set up the new machine

Follow [`SETUP.md`](SETUP.md) up to and including `uv sync`. Use the **same
or a newer** Lector version than the old machine: a newer version upgrades an
older database automatically on startup, but an older version may not
understand a newer database. (Libraries from 1.3.0 and earlier stored PDF paths
that pointed at the old machine; any newer version fixes those on startup.)

Don't add any articles on the new machine yet; the copied library will
replace its `data/library.db`.

## 2. Stop the old server and take a copy

On the **old** machine:

```bash
cd ~/Documents/01-projects/lector
./stop.sh
```

Stopping first matters: the database runs in WAL mode, so with the server
running, recent changes can still be sitting in `library.db-wal` rather than
`library.db`. Once stopped, the files are consistent.

Then make one archive of the data, leaving out the runtime files:

```bash
tar -czf ~/Desktop/lector-data.tgz \
  --exclude 'server.pid' --exclude 'server.log' \
  data
```

For a smaller archive, also add `--exclude 'audio_cache'`; the audio
regenerates as you listen.

If you can't stop the server, take a consistent snapshot of the database
instead and copy that plus `data/pdfs/`:

```bash
sqlite3 data/library.db ".backup data/library-backup.db"
```

(rename `library-backup.db` to `library.db` on the new machine).

## 3. Copy it across

Any of these work:

- **AirDrop** `lector-data.tgz` to the new Mac.
- **Over the network**, if Remote Login is on for the new Mac:
  `scp ~/Desktop/lector-data.tgz <user>@<new-mac>.local:~/Desktop/`
- **USB drive / iCloud Drive / shared folder.**

## 4. Restore on the new machine

On the **new** machine, with Lector *not* running:

```bash
cd ~/Documents/01-projects/lector
./stop.sh 2>/dev/null || true
mv data data.fresh 2>/dev/null || true     # keep whatever the first run made, just in case
tar -xzf ~/Desktop/lector-data.tgz         # recreates ./data
```

## 5. Optional: copy the model weights

To skip the model downloads, copy the Hugging Face cache folders listed in the
table above from the old machine's `~/.cache/huggingface/hub/` to the same
place on the new one (create the folder if needed). Skip this if the new
machine has a decent internet connection; they download automatically.

## 6. Start and check

```bash
./start.sh
```

Then, from a browser:

- The library shows the same articles and folders as before.
- **Continue listening** shows what you were partway through.
- An article you'd already listened to plays instantly (if you copied
  `audio_cache/`).
- A PDF article opens, and a new short article generates audio.

Once it all checks out, delete `data.fresh/` and the archive.

## 7. Point your devices at the new address

The new Mac has a different IP and Bonjour name, so anything pointing at the
old one needs updating:

- **Home screen icons** (iOS and Android): remove the old icon, open the new
  address in the browser, and add it to the home screen again. Give the new
  machine a stable address first (`SETUP.md` step 5).
- **iOS share Shortcut:** edit the **Text** action and replace the old host
  with the new one in `http://<new-address>:5001/add?url=…&autofetch=1`.
- **Bookmarks** on other devices.

Your reading progress, voice and speed are stored in the library, not in the
browser, so they carry over with the database.

## 8. Retire the old copy

Keep the old machine's `data/` folder for a while as a backup. When you're
done with it, make sure it isn't started again by accident (its library will
drift away from the new one): delete `Start Lector.command` from its Login
Items if you'd added it, and eventually remove the project folder.

## Backups

The same archive from step 2 makes a good backup. `library.db` and `pdfs/`
are the only things that can't be recreated; the audio cache regenerates.
Time Machine covers them too, as long as the project folder is not excluded.
