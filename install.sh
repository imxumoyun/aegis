#!/bin/sh
# Jarvis o'rnatuvchisi (Linux: Ubuntu, Debian, Mint, Fedora, Arch, Omarchy, openSUSE).
#
#   curl -fsSL https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.sh | sh
#   (curl yo'q bo'lsa: wget -qO- https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.sh | sh)
#
# 1) zarur tizim paketlari (ovoz kutubxonasi, bildirishnomalar, klaviatura/oyna yordamchilari)
# 2) uv (Python va kutubxonalarni o'zi yuklaydi; tizim Python'iga tegmaydi)
# 3) Jarvis
# 4) jarvis setup: Google API kaliti, "Hey Jarvis" modeli, kompyuter yonganda ishga tushish
set -eu

REPO="${JARVIS_REPO:-https://github.com/imxumoyun/jarvis-uz}"
REF="${JARVIS_REF:-main}"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
has() { command -v "$1" >/dev/null 2>&1; }

sudo_run() {
  if [ "$(id -u)" = 0 ]; then "$@"
  elif has sudo; then sudo "$@"
  else warn "sudo yo'q: quyidagini o'zingiz bajaring: $*"; return 1
  fi
}

is_wlroots() {
  case "$(printf %s "${XDG_CURRENT_DESKTOP:-}" | tr '[:upper:]' '[:lower:]')" in
    *hyprland*|*sway*|*river*|*wayfire*|*labwc*|*niri*) return 0 ;;
  esac
  [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ] || [ -n "${SWAYSOCK:-}" ]
}

system_packages() {
  # name of each tool -> package; only missing ones are installed
  need=""
  if ! (ldconfig -p 2>/dev/null | grep -q libportaudio) && ! ls /usr/lib*/libportaudio* /usr/lib/*/libportaudio* >/dev/null 2>&1; then
    need="portaudio"
  fi
  for t in notify-send playerctl wl-paste xclip xdotool wmctrl brightnessctl; do
    has "$t" || need="$need $t"
  done
  if is_wlroots; then
    for t in wtype grim; do has "$t" || need="$need $t"; done
  fi
  [ -z "$need" ] && return 0

  if has apt-get; then
    pkgs=$(echo "$need" | sed 's/portaudio/libportaudio2/; s/notify-send/libnotify-bin/; s/wl-paste/wl-clipboard/')
    say "Tizim paketlari o'rnatilmoqda:$pkgs"
    sudo_run apt-get update -qq || true
    # shellcheck disable=SC2086
    sudo_run apt-get install -y -qq --no-install-recommends $pkgs || warn "Ba'zi paketlar o'rnatilmadi ($pkgs)"
  elif has dnf; then
    pkgs=$(echo "$need" | sed 's/notify-send/libnotify/; s/wl-paste/wl-clipboard/')
    say "Tizim paketlari o'rnatilmoqda:$pkgs"
    # shellcheck disable=SC2086
    sudo_run dnf install -y -q $pkgs || warn "Ba'zi paketlar o'rnatilmadi ($pkgs)"
  elif has pacman; then
    pkgs=$(echo "$need" | sed 's/notify-send/libnotify/; s/wl-paste/wl-clipboard/')
    say "Tizim paketlari o'rnatilmoqda:$pkgs"
    # shellcheck disable=SC2086
    sudo_run pacman -S --needed --noconfirm $pkgs || warn "Ba'zi paketlar o'rnatilmadi ($pkgs)"
  elif has zypper; then
    pkgs=$(echo "$need" | sed 's/notify-send/libnotify-tools/; s/wl-paste/wl-clipboard/')
    say "Tizim paketlari o'rnatilmoqda:$pkgs"
    # shellcheck disable=SC2086
    sudo_run zypper -n install $pkgs || warn "Ba'zi paketlar o'rnatilmadi ($pkgs)"
  else
    warn "Paket menejeri topilmadi. Qo'lda o'rnating:$need"
  fi
}

main() {
  case "$(uname -s)" in
    Linux) ;;
    *) warn "Bu skript Linux uchun. Windows'da PowerShell'da:  irm https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.ps1 | iex"; exit 1 ;;
  esac

  system_packages

  if ! has uv; then
    say "uv o'rnatilmoqda (Python boshqaruvchisi)"
    if has curl; then curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
    else wget -qO- https://astral.sh/uv/install.sh | sh >/dev/null
    fi
  fi
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

  extra=""
  is_wlroots && extra="[wayland]"
  src="jarvis-uz${extra} @ ${REPO}/archive/${REF}.tar.gz"
  [ -n "${JARVIS_SOURCE:-}" ] && src="jarvis-uz${extra} @ ${JARVIS_SOURCE}"

  say "Jarvis o'rnatilmoqda (birinchi marta 1-3 daqiqa)"
  uv tool install --quiet --python 3.11 --force --reinstall-package jarvis-uz "$src"

  bin="$(uv tool dir --bin 2>/dev/null || echo "$HOME/.local/bin")"
  case ":$PATH:" in *":$bin:"*) ;; *) uv tool update-shell >/dev/null 2>&1 || true ;; esac

  if [ -n "${JARVIS_NO_SETUP:-}" ]; then
    say "O'rnatildi. Sozlash: jarvis setup"
    return 0
  fi
  say "Sozlash"
  if [ -r /dev/tty ] && [ -w /dev/tty ]; then
    "$bin/jarvis" setup </dev/tty
  else
    "$bin/jarvis" setup
  fi
}

main "$@"
