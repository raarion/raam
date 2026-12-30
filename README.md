<p align="center">
  <img src="assets/logo-raam.svg" width="96" height="96" alt="RAAM logo">
</p>

<h1 align="center">RAAM</h1>
<p align="center"><b>One room. Every storage.</b><br>
A Linux file manager for your computer, GitHub and Google Drive.</p>

<p align="center">
  <a href="https://github.com/raarion/raam/actions/workflows/ci.yml"><img src="https://github.com/raarion/raam/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/raarion/raam/releases/latest"><img src="https://img.shields.io/github/v/release/raarion/raam?color=a90f32" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-a90f32" alt="GPL-3.0"></a>
</p>

<p align="center"><a href="https://raarion.github.io/raam/">Website</a> · <a href="README.id.md">Bahasa Indonesia</a> · <a href="CHANGELOG.md">Changelog</a></p>

![RAAM dashboard](assets/screens/dashboard-dark.webp)

## Why RAAM

Your files live in three places. RAAM puts them in one window and lets you work on them the same way. Online changes wait as **drafts** until you review and send them.

| Storage | What you can do |
|---|---|
| **This computer** | Browse, preview, edit text, Trash, archives, bookmarks, drag and drop |
| **GitHub** | Browse without cloning, edit, rename, upload, send as one commit, optional offline copy with git |
| **Google Drive** | Browse through rclone, edit, rename, upload, move between folders, delete to Bin |

Also:

- **Copy and move across storages.** A move deletes the source only after the destination is verified.
- **Large files.** Up to 5 GB per file to Drive, with progress and cancel.
- **Disk-friendly.** Size-limited preview cache and a storage manager for offline copies.
- **Plugins.** Turn features off or add your own from one Python file.
- **No RAAM account, no server of ours, no analytics.**

> The interface is available in **English** and **Indonesian**. It follows your system language; change it under **View**.

| GitHub online | File manager |
|---|---|
| ![GitHub online](assets/screens/github-dark.webp) | ![File manager](assets/screens/files-light.webp) |

## Install

Linux with Python 3.10+ and GTK 3 (developed on Linux Mint).

```bash
curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh -o install-raam.sh
bash install-raam.sh
raam
```

The installer asks before adding system packages. Run `bash install-raam.sh --help` for options. `--uninstall` keeps unsent drafts. To update, download the installer again and rerun it.

Optional: [add a terminal panel with a plugin](docs/PLUGIN-TERMINAL.md).

Useful packages: `git` (offline copies), `gir1.2-secret-1` (remember your GitHub token), `librsvg2-common` (icons), `rclone` (Google Drive).

## Connect your storage

**GitHub.** Create a fine-grained personal access token with access to the repositories you need and **Contents: write**. Creating repositories needs an additional repository creation or administration permission. In RAAM: Dashboard, GitHub, Hubungkan.

**Google Drive.** Create your own OAuth client ID ([rclone guide](https://rclone.org/drive/#making-your-own-client-id)), then run `rclone config` and add a remote of type `drive` named `gdrive`.

## Good to know

- Drafts live in `~/.local/share/raam-data/` and stay until you send or discard them.
- GitHub rejects repository files over 100 MiB. Very large repositories need an offline copy.
- Google Docs, Sheets and Slides can be downloaded but not edited.
- Git stores no empty folders, so new folders online contain `.gitkeep`.
- RAAM is young software. Keep backups.

## Develop

```bash
git clone https://github.com/raarion/raam.git && cd raam
python3 -m raam
xvfb-run -a python3 -m unittest discover -s tests -t .
pyflakes raam tests tools
python3 tools/build_site.py   # regenerate the website after editing it
```

| Path | Contents |
|---|---|
| `raam/core/` | Storage, drafts, cache, copy and git logic, no widgets |
| `raam/plugins/` | Storage providers and optional actions |
| `raam/ui/` | GTK window, one mixin per feature |
| `tools/build_site.py` | Source of the website |

A plugin is one file:

```python
PLUGIN = {"id": "count", "name": "Count selection", "description": "Shows how many items are selected."}

def register(api):
    api.add_action("Count selection",
                   lambda window, paths: window.status_label.set_text(f"{len(paths)} item"))
```

Releases: bump `raam/__init__.py`, add a `CHANGELOG.md` section, merge to `main`. The tag and release are created after CI passes.

## License

[GPL-3.0](LICENSE). The bundled Plus Jakarta Sans font on the website is under the SIL Open Font License.
