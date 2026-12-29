#!/usr/bin/env bash
# =============================================================================
# install-raam.sh — Pemasang RAAM satu berkas (Fase 4a · "One room, every storage")
#
# Jalankan langsung dari terminal TANPA clone/unduh manual:
#
#   curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh \
#     -o install-raam.sh && bash install-raam.sh
#
# Yang dilakukan skrip ini (urut):
#   1. Deteksi OS + manajer paket (apt/dnf/yum/pacman/zypper/apk; macOS: brew).
#   2. Pengecekan dependensi cerdas — sudah ada -> SKIP; belum ada -> pasang otomatis:
#      wajib   : Python >= 3.10 (+venv/pip), GTK 3 + PyGObject, git, curl/wget, tar+gzip
#      opsional (ditanya dulu): libsecret (token GitHub), rclone (Google Drive), gnome-keyring
#   3. Unduh sumber RAAM (tarball GitHub; fallback git clone) ke $PREFIX/src.
#   4. Buat virtualenv (--system-site-packages agar gi dari distro terpakai) lalu
#      pasang paket raam via pip (keyring & dependensi lain ikut).
#   5. Pasang launcher `raam`, ikon aplikasi, dan entri menu RAAM.desktop.
#   6. Verifikasi impor (GTK + keyring + raam) dan cetak ringkasan lokasi.
#
# Idempoten: dijalankan ulang kapan saja — langkah yang sudah benar dilewati.
# Mencopot : bash install-raam.sh --uninstall
#
# Catatan: skrip ini TIDAK menyentuh .github/workflows, tidak memasang apa pun
# sebagai root kecuali paket distro (via sudo), dan tidak pernah meminta token
# atau rahasia apa pun. Semua data aplikasi RAAM tetap di $HOME pemilik.
# =============================================================================
set -euo pipefail

# ----------------------------------------------------------------------------
# Konfigurasi default (bisa di-override lewat opsi CLI)
# ----------------------------------------------------------------------------
REPO="raarion/raam"
SRC_BRANCH="main"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
PREFIX="$DATA_HOME/raam"                          # root instalasi (src + venv)
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"       # launcher `raam`
APPS_DIR="$DATA_HOME/applications"                # entri menu
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps" # ikon aplikasi
VENV="$PREFIX/venv"
ASSUME_YES=0
NO_OPTIONAL=0
FORCE=0
DEV=0
UNINSTALL=0
OS="$(uname -s)"
PM=""
PYBIN=""
PYVER=""
REQ_MISSING=""
OPT_MISSING=""
APT_UPDATED=0

# ----------------------------------------------------------------------------
# Logging (warna mati otomatis bila bukan terminal / NO_COLOR diset)
# ----------------------------------------------------------------------------
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  C_INFO=$'\033[1;36m'; C_OK=$'\033[1;32m'; C_WARN=$'\033[1;33m'
  C_ERR=$'\033[1;31m'; C_DIM=$'\033[2m'; C_OFF=$'\033[0m'
else
  C_INFO=''; C_OK=''; C_WARN=''; C_ERR=''; C_DIM=''; C_OFF=''
fi
info()  { printf '%s▸%s %s\n' "$C_INFO" "$C_OFF" "$*"; }
ok()    { printf '%s✓%s %s\n' "$C_OK" "$C_OFF" "$*"; }
skipl() { printf '%s○ %s%s — sudah ada, dilewati\n' "$C_DIM" "$*" "$C_OFF"; }
warn()  { printf '%s!%s %s\n' "$C_WARN" "$C_OFF" "$*"; }
die()   { printf '%s✗ GAGAL:%s %s\n' "$C_ERR" "$C_OFF" "$*" >&2; exit 1; }

trap 'printf "%s✗ Installer berhenti tiba-tiba (baris %s). Baca pesan error paling atas, perbaiki lalu jalankan ulang.%s\n" "$C_ERR" "$LINENO" "$C_OFF" >&2' ERR

# ----------------------------------------------------------------------------
# Bantuan
# ----------------------------------------------------------------------------
usage() {
  cat <<USAGE
RAAM installer — satu berkas (One room, every storage)

Penggunaan:
  bash install-raam.sh [opsi]

Opsi:
  --prefix DIR    Lokasi instalasi aplikasi (default: ~/.local/share/raam)
  --bin DIR       Lokasi launcher 'raam' (default: ~/.local/bin)
  --branch NAMA   Cabang sumber di GitHub raarion/raam (default: main)
  --yes           Tanpa pertanyaan (terima semua nilai default)
  --no-optional   Jangan tawarkan pemasangan libsecret/rclone/gnome-keyring
  --dev           Mode editable + dependensi dev (ruff/black/mypy/pytest)
  --force         Unduh ulang sumber & pasang ulang walau sudah ada
  --uninstall     Copot RAAM (venv, sumber, launcher, ikon, entri menu)
  -h, --help      Tampilkan bantuan ini

Contoh:
  bash install-raam.sh                         # pasang (pertanyaan opsional)
  bash install-raam.sh --yes                   # pasang tanpa pertanyaan
  bash install-raam.sh --branch main --force   # pasang ulang dari main
  bash install-raam.sh --uninstall             # copot

Direkomendasikan mengunduh berkas ini dulu (bukan curl | bash) agar bisa
dibaca/diaudit sebelum dijalankan.
USAGE
}

parse_args() {
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --prefix)     PREFIX="${2:?--prefix butuh nilai DIR}"; VENV="$PREFIX/venv"; shift 2 ;;
      --bin)        BIN_DIR="${2:?--bin butuh nilai DIR}"; shift 2 ;;
      --branch)     SRC_BRANCH="${2:?--branch butuh nilai NAMA}"; shift 2 ;;
      --yes)        ASSUME_YES=1; shift ;;
      --no-optional) NO_OPTIONAL=1; shift ;;
      --dev)        DEV=1; shift ;;
      --force)      FORCE=1; shift ;;
      --uninstall)  UNINSTALL=1; shift ;;
      -h|--help)    usage; exit 0 ;;
      *)            die "Opsi tidak dikenal: $1 (lihat --help)" ;;
    esac
  done
}

# Pertanyaan y/n; default diikuti bila non-interaktif (mis. curl | bash)
ask() { # $1 = pertanyaan, $2 = default "y"|"n" -> status 0 bila jawab ya
  if [ "$ASSUME_YES" -eq 1 ]; then return 0; fi
  local ans=""
  if [ -t 0 ]; then
    printf '%s [%s] ' "$1" "$2" >&2
    read -r ans || ans=""
  elif [ -e /dev/tty ]; then
    printf '%s [%s] ' "$1" "$2" >/dev/tty 2>/dev/null || true
    read -r ans </dev/tty || ans=""
  else
    [ "$2" = "y" ]
    return $?
  fi
  case "$ans" in
    "")     [ "$2" = "y" ] ;;
    [Yy]*)  return 0 ;;
    *)      return 1 ;;
  esac
}

# ----------------------------------------------------------------------------
# Deteksi sistem & manajer paket
# ----------------------------------------------------------------------------
detect_pm() {
  case "$OS" in
    Linux)
      if command -v apt-get >/dev/null 2>&1; then PM="apt"
      elif command -v dnf >/dev/null 2>&1; then PM="dnf"
      elif command -v yum >/dev/null 2>&1; then PM="yum"
      elif command -v pacman >/dev/null 2>&1; then PM="pacman"
      elif command -v zypper >/dev/null 2>&1; then PM="zypper"
      elif command -v apk >/dev/null 2>&1; then PM="apk"
      fi
      ;;
    Darwin)
      if command -v brew >/dev/null 2>&1; then PM="brew"; fi
      ;;
    *) PM="" ;;
  esac
}

run_root() {
  if [ "$(id -u)" = "0" ]; then
    "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    die "Perlu hak admin untuk memasang paket, tapi sudo tidak tersedia. Pasang manual: $*"
  fi
}

# ----------------------------------------------------------------------------
# Pemetaan token dependensi -> nama paket per manajer paket
# ----------------------------------------------------------------------------
pkgs_python()  {
  case "$PM" in
    apt)     printf 'python3 python3-venv python3-pip' ;;
    dnf|yum) printf 'python3 python3-pip' ;;
    pacman)  printf 'python python-pip' ;;
    zypper)  printf 'python3 python3-pip' ;;
    apk)     printf 'python3 py3-pip' ;;
    brew)    printf 'python' ;;
  esac
}
pkgs_gtk() {
  case "$PM" in
    apt)     printf 'python3-gi python3-gi-cairo gir1.2-gtk-3.0' ;;
    dnf|yum) printf 'python3-gobject gtk3' ;;
    pacman)  printf 'python-gobject gtk3' ;;
    zypper)  printf 'python3-gobject gtk3' ;;
    apk)     printf 'py3-gobject3 gtk+3.0' ;;
    brew)    printf 'pygobject3 gtk+3' ;;
  esac
}
pkgs_git()     { printf 'git'; }
pkgs_tar()     { printf 'tar gzip'; }
pkgs_curl()    { printf 'curl'; }
pkgs_secret()  { case "$PM" in apt) printf 'gir1.2-secret-1' ;; zypper) printf 'typelib-1_0-Secret-1' ;; brew) printf 'libsecret' ;; *) printf 'libsecret' ;; esac; }
pkgs_rclone()  { printf 'rclone'; }
pkgs_keyring() { case "$PM" in brew) return 0 ;; *) printf 'gnome-keyring' ;; esac; }

missing_pkgs_for() { # $@ = token; cetak daftar nama paket unik utk $PM
  printf '%s\n' "$@" | while IFS= read -r t; do
    case "$t" in
      python3|venv) pkgs_python ;;
      gtk)          pkgs_gtk ;;
      git)          pkgs_git ;;
      tar)          pkgs_tar ;;
      curl)         pkgs_curl ;;
      secret)       pkgs_secret ;;
      rclone)       pkgs_rclone ;;
      keyring)      pkgs_keyring ;;
    esac
  done | sort -u | tr '\n' ' '
}

pm_install() { # $@ = nama paket
  if [ "$#" -eq 0 ]; then return 0; fi
  info "Memasang paket sistem: $*"
  case "$PM" in
    apt)
      if [ "$APT_UPDATED" -eq 0 ]; then
        info "apt-get update ..."
        run_root env DEBIAN_FRONTEND=noninteractive apt-get update -y
        APT_UPDATED=1
      fi
      run_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
      ;;
    dnf)    run_root dnf install -y "$@" ;;
    yum)    run_root yum install -y "$@" ;;
    pacman) run_root pacman -Sy --needed --noconfirm "$@" ;;
    zypper) run_root zypper --non-interactive install --auto-agree-with-licenses "$@" ;;
    apk)    run_root apk add "$@" ;;
    brew)   brew install "$@" ;;
    *)      die "Tidak ada manajer paket dikenal — pasang manual: $*" ;;
  esac
  ok "Paket sistem terpasang: $*"
}

install_missing() { # $@ = token dependensi yang kurang
  local pkgs
  pkgs="$(missing_pkgs_for "$@")"
  if [ -z "${pkgs// /}" ]; then
    warn "Tidak ada pemetaan paket otomatis di '$PM' untuk:$* — pasang manual lalu jalankan ulang"
    return 0
  fi
  # shellcheck disable=SC2086
  pm_install $pkgs
}

# ----------------------------------------------------------------------------
# Pengecekan dependensi (smart: ada -> skip, kurang -> dicatat untuk dipasang)
# ----------------------------------------------------------------------------
py_ver_ge_310() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null
}
gi_ok() {
  "$1" -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk, Gdk, Gio' 2>/dev/null
}
venv_ok() {
  local t
  t="$(mktemp -d 2>/dev/null)" || return 1
  if "$1" -m venv "$t/v" >/dev/null 2>&1 && "$t/v/bin/python" -m pip --version >/dev/null 2>&1; then
    rm -rf "$t"
    return 0
  fi
  rm -rf "$t"
  return 1
}

check_deps() {
  REQ_MISSING=""
  PYBIN=""
  PYVER=""

  if command -v python3 >/dev/null 2>&1 && py_ver_ge_310 "$(command -v python3)"; then
    PYBIN="$(command -v python3)"
    PYVER="$($PYBIN -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
    skipl "Python 3 >= 3.10 ($PYVER)"
  else
    warn "Python 3 (>= 3.10) belum ada atau terlalu lama"
    REQ_MISSING="$REQ_MISSING python3 venv"
  fi

  if [ -n "$PYBIN" ]; then
    if venv_ok "$PYBIN"; then
      skipl "Modul venv + pip"
    else
      warn "venv/pip tidak berfungsi untuk $PYBIN"
      REQ_MISSING="$REQ_MISSING venv"
    fi
  fi

  if [ -n "$PYBIN" ] && gi_ok "$PYBIN"; then
    skipl "GTK 3 + PyGObject"
  else
    warn "GTK 3 + PyGObject belum tersedia untuk Python"
    REQ_MISSING="$REQ_MISSING gtk"
  fi

  if command -v git >/dev/null 2>&1; then
    skipl "git"
  else
    warn "git belum ada"
    REQ_MISSING="$REQ_MISSING git"
  fi

  if command -v tar >/dev/null 2>&1 && command -v gzip >/dev/null 2>&1; then
    skipl "tar + gzip"
  else
    warn "tar/gzip belum ada"
    REQ_MISSING="$REQ_MISSING tar"
  fi

  if command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1; then
    skipl "Pengunduh (curl/wget)"
  else
    warn "curl/wget belum ada"
    REQ_MISSING="$REQ_MISSING curl"
  fi
}

check_optional() {
  OPT_MISSING=""
  if [ "$NO_OPTIONAL" -eq 1 ]; then
    info "Lewati pengecekan opsional (--no-optional)"
    return 0
  fi
  if "${PYBIN:-python3}" -c 'import gi; gi.require_version("Secret", "1"); from gi.repository import Secret' >/dev/null 2>&1; then
    skipl "libsecret (penyimpan token GitHub)"
  elif ask "Pasang 'libsecret' — agar token GitHub tersimpan di keyring?" y; then
    OPT_MISSING="$OPT_MISSING secret"
  else
    warn "Lewati libsecret — token GitHub harus ditempel ulang setiap membuka RAAM"
  fi
  if command -v rclone >/dev/null 2>&1; then
    skipl "rclone (Google Drive)"
  elif ask "Pasang 'rclone' — dipakai fitur Google Drive RAAM?" y; then
    OPT_MISSING="$OPT_MISSING rclone"
  else
    warn "Lewati rclone — fitur Drive RAAM tidak aktif sampai rclone dipasang"
  fi
  if [ "$OS" = "Linux" ]; then
    if command -v gnome-keyring-daemon >/dev/null 2>&1; then
      skipl "gnome-keyring (backend keyring)"
    elif ask "Pasang 'gnome-keyring' — agar keyring bekerja di luar GNOME?" y; then
      OPT_MISSING="$OPT_MISSING keyring"
    else
      warn "Lewati gnome-keyring — token RAAM akan memakai backend keyring yang tersedia"
    fi
  fi
}

prefer_brew_python() { # macOS: cari python3 milik Homebrew yang punya gi
  local cand
  for cand in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [ -x "$cand" ] && py_ver_ge_310 "$cand" && gi_ok "$cand"; then
      PYBIN="$cand"
      PYVER="$($cand -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
      return 0
    fi
  done
  return 1
}

recheck_core() {
  if command -v python3 >/dev/null 2>&1; then
    PYBIN="$(command -v python3)"
  fi
  if [ -z "$PYBIN" ] || ! py_ver_ge_310 "$PYBIN"; then
    die "Python >= 3.10 tetap tidak tersedia. Distro mungkin terlalu tua — pasang Python 3.10+ manual (pyenv/uv/deadsnakes) lalu jalankan ulang installer."
  fi
  PYVER="$($PYBIN -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
  if [ "$OS" = "Darwin" ] && ! gi_ok "$PYBIN"; then
    prefer_brew_python || true
  fi
  if ! gi_ok "$PYBIN"; then
    die "PyGObject/GTK 3 tetap tidak tersedia untuk Python. Manual: Debian/Ubuntu -> sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0; Fedora -> sudo dnf install python3-gobject gtk3; Arch -> sudo pacman -S python-gobject gtk3."
  fi
  if ! venv_ok "$PYBIN"; then
    die "Modul venv/pip tetap tidak berfungsi. Manual: Debian/Ubuntu -> sudo apt install python3-venv python3-pip."
  fi
  ok "Dependensi inti terverifikasi: Python $PYVER + GTK 3 + venv"
}

# ----------------------------------------------------------------------------
# Langkah 3: unduh sumber RAAM (tanpa clone manual oleh pengguna)
# ----------------------------------------------------------------------------
download() { # $1 = url, $2 = berkas keluaran
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --retry 2 --retry-delay 2 "$1" -o "$2"
  elif command -v wget >/dev/null 2>&1; then
    wget -q --tries=2 -O "$2" "$1"
  else
    return 1
  fi
}

get_source() {
  local url tmp new="$PREFIX/src.new"
  rm -rf "$new"
  mkdir -p "$new"
  url="https://codeload.github.com/$REPO/tar.gz/refs/heads/$SRC_BRANCH"
  tmp="$(mktemp -d)"
  info "Mengunduh sumber RAAM (cabang: $SRC_BRANCH) ..."
  if download "$url" "$tmp/raam.tar.gz" && tar -tzf "$tmp/raam.tar.gz" >/dev/null 2>&1; then
    tar -xzf "$tmp/raam.tar.gz" -C "$new" --strip-components=1
    rm -rf "$tmp"
  elif command -v git >/dev/null 2>&1; then
    warn "Tarball gagal — fallback git clone (dangkal)"
    rm -rf "$tmp"
    rm -rf "$new"
    git clone --depth 1 --branch "$SRC_BRANCH" "https://github.com/$REPO.git" "$new" || true
  else
    rm -rf "$tmp"
  fi
  # Sumber lama baru diganti setelah unduhan terbukti lengkap
  if [ ! -f "$new/pyproject.toml" ]; then
    rm -rf "$new"
    if [ -f "$PREFIX/src/pyproject.toml" ] && [ "$FORCE" -eq 0 ]; then
      warn "Unduhan gagal — memakai sumber lama, RAAM TIDAK diperbarui"
      return 0
    fi
    die "Unduhan gagal atau tidak lengkap. Periksa koneksi dan cabang '$SRC_BRANCH'."
  fi
  rm -rf "$PREFIX/src"
  mv "$new" "$PREFIX/src"
  ok "Sumber siap: $PREFIX/src"
}

# ----------------------------------------------------------------------------
# Langkah 4: virtualenv + pip install
# ----------------------------------------------------------------------------
make_venv() {
  if [ -x "$VENV/bin/python" ] && [ "$FORCE" -eq 0 ]; then
    skipl "Virtualenv: $VENV"
    return 0
  fi
  rm -rf "$VENV"
  info "Membuat virtualenv (system-site-packages: ya, agar gi dari distro terpakai) ..."
  "$PYBIN" -m venv --system-site-packages "$VENV"
  ok "Virtualenv siap: $VENV"
}

install_pkg() {
  local ver want
  want="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$PREFIX/src/raam/__init__.py")"
  # -I: baca paket yang terpasang di venv, bukan folder tempat skrip dijalankan
  if [ "$FORCE" -eq 0 ] && [ "$("$VENV/bin/python" -I -c 'import raam; print(raam.__version__)' 2>/dev/null)" = "$want" ]; then
    ver="$want"
    skipl "Paket raam $ver di venv"
    return 0
  fi
  info "Memasang paket raam via pip (keyring & dependensi ikut otomatis) ..."
  if ! "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1; then
    warn "Upgrade pip dilewati (kemungkinan offline — tidak menghalangi)"
  fi
  if [ "$DEV" -eq 1 ]; then
    "$VENV/bin/python" -m pip install -e "$PREFIX/src[dev]"
  else
    "$VENV/bin/python" -m pip install "$PREFIX/src"
  fi
  ok "Paket raam terpasang di venv"
}

# ----------------------------------------------------------------------------
# Langkah 5: launcher, ikon, entri menu
# ----------------------------------------------------------------------------
install_launcher() {
  mkdir -p "$BIN_DIR"
  local target want
  target="$BIN_DIR/raam"
  want='#!/usr/bin/env bash
# RAAM launcher — dibuat oleh install-raam.sh (Fase 4a). Jangan sunting manual; jalankan ulang installer bila perlu.
exec "PLACEHOLDER_PYTHON" -m raam "$@"
'
  want="${want/PLACEHOLDER_PYTHON/$VENV/bin/python}"
  if [ -f "$target" ] && printf '%s\n' "$want" | diff -q - "$target" >/dev/null 2>&1; then
    skipl "Launcher: $target"
    return 0
  fi
  printf '%s\n' "$want" > "$target"
  chmod 0755 "$target"
  ok "Launcher: $target"
}

install_icon_desktop() {
  mkdir -p "$ICON_DIR" "$APPS_DIR"

  local logo="$PREFIX/src/assets/logo-raam.svg"
  if [ -f "$logo" ]; then
    cp "$logo" "$ICON_DIR/raam.svg"
    ok "Ikon aplikasi: $ICON_DIR/raam.svg"
  else
    warn "Logo tidak ditemukan di $logo"
  fi

  local desk
  desk="[Desktop Entry]
Type=Application
Name=RAAM
GenericName=File Manager
Comment=File manager & hub lintas penyimpanan — lokal, GitHub, Google Drive
Exec=$BIN_DIR/raam
TryExec=$BIN_DIR/raam
Icon=raam
Terminal=false
Categories=Utility;FileManager;
StartupWMClass=io.github.raarion.RAAM
Keywords=raam;file;manager;github;drive;storage;"
  if [ -f "$APPS_DIR/RAAM.desktop" ] && printf '%s\n' "$desk" | diff -q - "$APPS_DIR/RAAM.desktop" >/dev/null 2>&1; then
    skipl "Entri menu: $APPS_DIR/RAAM.desktop"
  else
    printf '%s\n' "$desk" > "$APPS_DIR/RAAM.desktop"
    ok "Entri menu: $APPS_DIR/RAAM.desktop"
  fi
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" 2>/dev/null || true
  fi
}

# ----------------------------------------------------------------------------
# Langkah 6: verifikasi
# ----------------------------------------------------------------------------
verify() {
  info "Verifikasi impor di dalam venv ..."
  "$VENV/bin/python" -I - <<'PY'
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: F401

import keyring  # noqa: F401
import raam

print(
    "RAAM %s siap (GTK %d.%d.%d)"
    % (
        raam.__version__,
        Gtk.get_major_version(),
        Gtk.get_minor_version(),
        Gtk.get_micro_version(),
    )
)
PY
  ok "Verifikasi lolos"
}

# ----------------------------------------------------------------------------
# Uninstall
# ----------------------------------------------------------------------------
uninstall() {
  info "Mencopot RAAM ..."
  if [ "$ASSUME_YES" -eq 0 ]; then
    if ! ask "Hapus $PREFIX, $BIN_DIR/raam, ikon & entri menu RAAM?" n; then
      info "Batal — tidak ada yang dihapus."
      return 0
    fi
  fi
  # Draft yang belum dikirim tinggal di $PREFIX juga: jangan pernah ikut terhapus
  rm -rf "$PREFIX/src" "$VENV"
  if [ -s "$PREFIX/drafts/drafts.json" ] || [ -s "$PREFIX/drafts-drive/drafts.json" ]; then
    warn "Draft disimpan di $PREFIX/drafts dan drafts-drive (tidak dihapus)."
  fi
  rmdir "$PREFIX" 2>/dev/null || true
  rm -f "$BIN_DIR/raam"
  rm -f "$APPS_DIR/RAAM.desktop"
  rm -f "$ICON_DIR/raam.svg"
  ok "RAAM dicopot. Data aplikasi (~/.cache/raam) bisa dihapus manual bila perlu."
}

# ----------------------------------------------------------------------------
# Ringkasan & banner
# ----------------------------------------------------------------------------
print_banner() {
  echo
  info "RAAM installer — satu berkas · One room, every storage"
  info "Repo   : https://github.com/$REPO (cabang: $SRC_BRANCH)"
  info "Tujuan : $PREFIX (src + venv) · $BIN_DIR/raam · menu: RAAM.desktop"
  echo
}

summary() {
  echo
  printf '%s─── RAAM TERPASANG ───%s\n\n' "$C_OK" "$C_OFF"
  printf '  Sumber        : %s\n' "$PREFIX/src"
  printf '  Virtualenv    : %s\n' "$VENV"
  printf '  Launcher      : %s\n' "$BIN_DIR/raam"
  printf '  Ikon          : %s/raam.svg\n' "$ICON_DIR"
  printf '  Entri menu    : %s/RAAM.desktop\n' "$APPS_DIR"
  printf '  Data aplikasi : dibuat otomatis saat berjalan (~/.local/share/raam-data, ~/.cache/raam)\n\n'
  case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
      printf '%s!%s Direktori launcher belum ada di PATH: %s\n' "$C_WARN" "$C_OFF" "$BIN_DIR"
      printf '  Tambahkan ke ~/.bashrc atau ~/.zshrc:\n'
      printf '      export PATH="%s:\044PATH"\n\n' "$BIN_DIR"
      ;;
  esac
  printf '  Jalankan sekarang : '
  printf '%sraam%s  (atau buka menu aplikasi lalu pilih "RAAM")\n' "$C_OK" "$C_OFF"
  printf '  Copot nanti       : bash install-raam.sh --uninstall\n'
  printf '  Cek lingkungan    : bash %s/scripts/raam-env-check.sh\n' "$PREFIX/src"
  echo
}

# ----------------------------------------------------------------------------
# Alur utama
# ----------------------------------------------------------------------------
main() {
  print_banner
  if [ "$(id -u)" = "0" ]; then
    warn "Berjalan sebagai root: data akan ditulis ke home milik root. Disarankan jalankan sebagai user biasa."
  fi
  if [ "$UNINSTALL" -eq 1 ]; then
    uninstall
    return 0
  fi
  mkdir -p "$PREFIX" "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"

  info "Langkah 1/6 · Deteksi sistem"
  detect_pm
  if [ -n "$PM" ]; then
    info "OS: $OS · manajer paket: $PM"
  else
    warn "Tidak ada manajer paket dikenal — tetap aman bila semua dependensi sudah ada"
  fi
  echo

  info "Langkah 2/6 · Pengecekan dependensi (ada -> skip, kurang -> pasang otomatis)"
  check_deps
  if [ -n "$REQ_MISSING" ]; then
    if [ -z "$PM" ]; then
      die "Dependensi kurang:$REQ_MISSING — dan tidak ada manajer paket otomatis. Pasang manual (lihat README 'Lingkungan target') lalu jalankan ulang."
    fi
    # shellcheck disable=SC2086
    install_missing $REQ_MISSING
    recheck_core
  else
    ok "Semua dependensi wajib tersedia — tidak ada paket sistem yang perlu dipasang"
  fi
  check_optional
  if [ -n "$OPT_MISSING" ]; then
    # shellcheck disable=SC2086
    install_missing $OPT_MISSING
  fi
  echo

  info "Langkah 3/6 · Sumber RAAM"
  get_source
  echo

  info "Langkah 4/6 · Lingkungan Python"
  make_venv
  install_pkg
  echo

  info "Langkah 5/6 · Launcher, ikon & entri menu"
  install_launcher
  install_icon_desktop
  echo

  info "Langkah 6/6 · Verifikasi"
  verify
  summary
}

parse_args "$@"
main
