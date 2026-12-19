#!/usr/bin/env bash
# raam-env-check.sh — cek kesiapan lingkungan untuk mengembangkan & menguji RAAM
# Target utama: Ubuntu/Debian + GNOME (keputusan proyek 2026-12-20)
# Pakai: bash raam-env-check.sh   (aman dijalankan berulang, tidak mengubah sistem)

set -u

PASS=0; FAIL=0; WARN=0

pass() { printf "  \033[32mPASS\033[0m  %s\n" "$1"; PASS=$((PASS+1)); }
fail() { printf "  \033[31mFAIL\033[0m  %s\n" "$1"; FAIL=$((FAIL+1)); }
warn() { printf "  \033[33mWARN\033[0m  %s\n" "$1"; WARN=$((WARN+1)); }

# ver_ge <aktual> <minimum> — true jika aktual >= minimum
ver_ge() {
  [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n1)" = "$2" ]
}

echo "== RAAM environment check =="
echo

echo "[1/6] Python"
if command -v python3 >/dev/null 2>&1; then
  PYV="$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"
  if ver_ge "$PYV" "3.10"; then
    pass "python3 $PYV (butuh >= 3.10)"
  else
    fail "python3 $PYV — butuh >= 3.10 (Ubuntu: sudo apt install python3 python3-venv python3-pip)"
  fi
  if python3 -m venv --help >/dev/null 2>&1; then
    pass "modul venv tersedia"
  else
    fail "python3-venv tidak ada (sudo apt install python3-venv)"
  fi
else
  fail "python3 tidak ditemukan (sudo apt install python3 python3-venv python3-pip)"
fi

echo "[2/6] GTK 3 + PyGObject"
if python3 -c "import gi" >/dev/null 2>&1; then
  if python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" >/dev/null 2>&1; then
    pass "PyGObject + GTK 3.0 bisa di-import"
  else
    fail "PyGObject ada tetapi GTK 3.0 gagal di-load (sudo apt install gir1.2-gtk-3.0 libgtk-3-0)"
  fi
else
  fail "PyGObject tidak ada (sudo apt install python3-gi gir1.2-gtk-3.0)"
fi

echo "[3/6] git (>= 2.23)"
if command -v git >/dev/null 2>&1; then
  GITV="$(git --version | awk '{print $3}')"
  if ver_ge "$GITV" "2.23"; then
    pass "git $GITV"
  else
    fail "git $GITV < 2.23 (sudo apt install git)"
  fi
else
  fail "git tidak ditemukan (sudo apt install git)"
fi

echo "[4/6] GitHub CLI gh (>= 2.0)"
if command -v gh >/dev/null 2>&1; then
  GHV="$(gh --version | head -n1 | awk '{print $3}')"
  if ver_ge "$GHV" "2.0"; then
    pass "gh $GHV"
    if gh auth status >/dev/null 2>&1; then
      pass "gh sudah login (gh auth status OK)"
    else
      warn "gh belum login — jalankan: gh auth login (RAAM juga memakai alur ini)"
    fi
  else
    fail "gh $GHV < 2.0 (sudo apt install gh, atau unduh: https://cli.github.com)"
  fi
else
  fail "gh tidak ditemukan (sudo apt install gh, atau unduh: https://cli.github.com)"
fi

echo "[5/6] rclone (>= 1.60)"
if command -v rclone >/dev/null 2>&1; then
  RCV="$(rclone version 2>/dev/null | head -n1 | awk '{print $2}' | tr -d 'v')"
  if ver_ge "$RCV" "1.60"; then
    pass "rclone $RCV"
    if [ -f "$HOME/.config/rclone/rclone.conf" ]; then
      warn "rclone.conf ada — RAAM akan mengecek mode filenya 0600 saat start (§11.2.c)"
    else
      warn "rclone.conf belum ada — setup Google Drive nanti lewat dialog RAAM / rclone config"
    fi
  else
    fail "rclone $RCV < 1.60 (sudo apt install rclone, atau unduh: https://rclone.org/install)"
  fi
else
  fail "rclone tidak ditemukan (sudo apt install rclone, atau unduh: https://rclone.org/install)"
fi

echo "[6/6] Keyring & integrasi desktop"
if command -v gio >/dev/null 2>&1; then
  pass "gio tersedia (gio trash untuk delete → trash)"
else
  fail "gio tidak ada (sudo apt install libglib2.0-bin)"
fi
if command -v gnome-keyring-daemon >/dev/null 2>&1 || busctl --user list 2>/dev/null | grep -q org.freedesktop.secrets; then
  pass "GNOME Keyring / Secret Service terdeteksi (backend keyring)"
else
  warn "GNOME Keyring / Secret Service belum terdeteksi (sudo apt install gnome-keyring libsecret-tools)"
fi
if python3 -c "import keyring" >/dev/null 2>&1; then
  pass "python keyring lib terpasang"
else
  warn "python keyring lib belum ada — akan di-install di venv saat Fase 2 (pip install keyring)"
fi

echo
echo "[opsional]"
command -v xvfb-run >/dev/null 2>&1 \
  && pass "xvfb-run (smoke test UI tanpa display)" \
  || warn "xvfb-run tidak ada — opsional untuk smoke test (sudo apt install xvfb)"
command -v flatpak >/dev/null 2>&1 \
  && pass "flatpak (packaging Fase 4)" \
  || warn "flatpak tidak ada — opsional, baru dipakai di Fase 4 (sudo apt install flatpak)"

echo
echo "== Ringkasan: $PASS pass, $FAIL fail, $WARN warn =="
if [ "$FAIL" -gt 0 ]; then
  echo "Perbaiki item FAIL di atas, lalu jalankan lagi: bash raam-env-check.sh"
  exit 1
fi
echo "Lingkungan siap untuk pengembangan RAAM."
exit 0
