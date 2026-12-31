#!/usr/bin/env bash
# Install the pinned tools on 64-bit Intel Linux with Python 3.13: GitHub's runners, or the container in
# README.md. The only place their versions are written. Every download is checked against its SHA-256,
# because runs that use these tools hold production credentials (spec 001, research.md R10).
#
#   usage: scripts/install-tools.sh checks|run|site
#   checks: what scripts/checks.sh needs
#   run:    what reaching a server needs
#   site:   what site-prepare needs
set -euo pipefail
cd "$(dirname "$0")/.."

mode="${1:-}"
case "$mode" in checks | run | site) ;; *) echo "usage: $0 checks|run|site" >&2; exit 2 ;; esac

bin="${TOOLS_BIN:-$HOME/.local/bin}"
mkdir -p "$bin"
if [[ -n "${GITHUB_PATH:-}" ]]; then echo "$bin" >> "$GITHUB_PATH"; fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fetch() { # url, sha256, file
  curl -sSfL --retry 3 "$1" -o "$work/$3"
  echo "$2  $work/$3" | sha256sum --check --quiet
}

github=https://github.com

# Spec 009: known vulnerabilities of a hosted site's image (scripts/site_image.py).
install_trivy() {
  fetch "$github/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz" \
    c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 trivy.tar.gz
  tar -xzf "$work/trivy.tar.gz" -C "$work" trivy
  install -m 755 "$work/trivy" "$bin/trivy"
}

# The packages of a requirements file, each with its hash.
install_python() { # requirements file
  python3 -m pip install --quiet --disable-pip-version-check --root-user-action=ignore \
    --require-hashes --requirement "$1"
}

# site-prepare needs nothing else, and the owner waits for it (SC-002).
if [[ "$mode" == site ]]; then
  install_trivy
  awk '/^[^ #]/ { wanted = tolower($0) ~ /^pyyaml==/ } wanted' requirements-dev.txt > "$work/site.txt"
  install_python "$work/site.txt"
  exit 0
fi

fetch "$github/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64" \
  e5bec3346a873ae91d871550f3e698c1aad962aff462a080e40f25fde17fef6b sops
install -m 755 "$work/sops" "$bin/sops"

fetch "$github/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-linux-amd64.tar.gz" \
  63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd age.tar.gz
tar -xzf "$work/age.tar.gz" -C "$work"
install -m 755 "$work/age/age" "$work/age/age-keygen" "$bin/"

if [[ "$mode" == checks ]]; then
  fetch "$github/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz" \
    8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8 actionlint.tar.gz
  tar -xzf "$work/actionlint.tar.gz" -C "$work" actionlint
  install -m 755 "$work/actionlint" "$bin/actionlint"

  # Spec 003: alert rules and the Alertmanager settings. The same versions as the images in
  # roles/monitoring/defaults/main.yml.
  fetch "$github/prometheus/prometheus/releases/download/v3.17.0/prometheus-3.17.0.linux-amd64.tar.gz" \
    9a73a05033c76ccec9dba2285eabdd897d347186908fa79417356f915fdb9427 prometheus.tar.gz
  tar -xzf "$work/prometheus.tar.gz" -C "$work" --strip-components 1 prometheus-3.17.0.linux-amd64/promtool
  install -m 755 "$work/promtool" "$bin/promtool"
  fetch "$github/prometheus/alertmanager/releases/download/v0.35.1/alertmanager-0.35.1.linux-amd64.tar.gz" \
    626bb9ae4486e14044705a6d6a0394f2ad8e3bf40df918f18f15b3d3775aa069 alertmanager.tar.gz
  tar -xzf "$work/alertmanager.tar.gz" -C "$work" --strip-components 1 \
    alertmanager-0.35.1.linux-amd64/amtool alertmanager-0.35.1.linux-amd64/alertmanager
  install -m 755 "$work/amtool" "$work/alertmanager" "$bin/"

  install_trivy
  requirements="requirements-dev.txt"
else
  fetch "$github/cloudflare/cloudflared/releases/download/2026.12.0/cloudflared-linux-amd64" \
    55a73f40dfac9bee4a3bde83d8e8ff9364ba35816c4921adca949dc4fb9ba3ef cloudflared
  install -m 755 "$work/cloudflared" "$bin/cloudflared"
  requirements="requirements.txt"
fi

install_python "$requirements"
# Galaxy first. When it cannot be reached (it was down for hours on 2026-12-26), the same versions from each
# collection's own GitHub repository, pinned by commit (requirements-git.yml). Never a third-party mirror.
if ! ansible-galaxy collection install --requirements-file requirements.yml > "$work/galaxy.log" 2>&1; then
  if grep -q -E "galaxy\.ansible\.com|HTTP Code: 5[0-9][0-9]|Service Unavailable|timed out" "$work/galaxy.log"; then
    echo "::warning::galaxy.ansible.com did not answer; installing the same collection versions from GitHub" >&2
    ansible-galaxy collection install --no-deps --requirements-file requirements-git.yml > "$work/galaxy.log" 2>&1 ||
      { cat "$work/galaxy.log"; exit 1; }
  else
    cat "$work/galaxy.log"
    exit 1
  fi
fi
