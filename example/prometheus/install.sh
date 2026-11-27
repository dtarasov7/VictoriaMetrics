#!/usr/bin/env bash
set -euo pipefail

die() {
    printf '%s\n' "$*" >&2
    exit 1
}

if [[ "${1:-}" == --help ]]; then
    printf '%s\n' "Usage: $0 ARCHIVE SHA256 {direct|thinned} PASSWORD_FILE [CA_FILE]" \
        'Set VMAUTH_URL to override https://redos7:8427/api/v1/write.'
    exit 0
fi
[[ $# -eq 4 || $# -eq 5 ]] || die "Use $0 --help for the arguments."
[[ $EUID -eq 0 ]] || die 'Run the installer as root.'
[[ $(uname -s):$(uname -m) == Linux:x86_64 ]] || die 'A Linux amd64 host is required.'

archive=$1
sha256=$2
password_file=$4
ca_file=${5:-}
url=${VMAUTH_URL:-https://redos7:8427/api/v1/write}
case "$3" in
    direct) username=prometheus ;;
    thinned) username=prometheus-thinned ;;
    *) die 'Choose direct or thinned.' ;;
esac
[[ $url =~ ^https?://[a-zA-Z0-9.-]+(:[0-9]+)?/api/v1/write$ ]] || die 'Use an HTTP(S) hostname and /api/v1/write in VMAUTH_URL.'
[[ $sha256 =~ ^[a-fA-F0-9]{64}$ ]] || die 'Supply the SHA256 from the official download page.'
[[ -r $archive && -f $archive ]] || die 'The archive is not readable.'
[[ -r $password_file && -f $password_file && -s $password_file ]] || die 'The password file must be readable and non-empty.'
if [[ -n $ca_file ]]; then
    [[ $url == https://* && -r $ca_file && -f $ca_file && -s $ca_file ]] ||
        die 'Supply a readable CA file for an HTTPS URL.'
fi

actual=$(sha256sum < "$archive")
[[ ${actual%% *} == "${sha256,,}" ]] || die 'SHA256 mismatch.'
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
binary_dir=/opt/prometheus-self/bin
install -d -o root -g root -m 0755 "$binary_dir"
# Run the staged promtool on the same executable filesystem as the service.
work_dir=$(mktemp -d "$binary_dir/.install.XXXXXX")
trap 'rm -rf -- "$work_dir"' EXIT
tar -xzf "$archive" -C "$work_dir" --strip-components=1 --wildcards '*/prometheus' '*/promtool'

account=prometheus-self
if ! getent group "$account" >/dev/null; then
    groupadd --system "$account"
fi
if ! id "$account" >/dev/null 2>&1; then
    useradd --system --gid "$account" --no-create-home --shell /sbin/nologin "$account"
fi

config_dir=/etc/prometheus-self
install -d -o root -g "$account" -m 0750 "$config_dir"
install -d -o "$account" -g "$account" -m 0750 /var/lib/prometheus-self
install -o root -g "$account" -m 0640 -- "$password_file" "$config_dir/$username.password"

sed -e "s|@VMAUTH_URL@|$url|g" -e "s|@VMAUTH_USER@|$username|g" \
    "$script_dir/prometheus.yml.in" > "$work_dir/prometheus.yml"
if [[ -n $ca_file ]]; then
    install -o root -g "$account" -m 0640 -- "$ca_file" "$config_dir/root.cer"
    cat >> "$work_dir/prometheus.yml" <<'EOF'
    tls_config:
      ca_file: /etc/prometheus-self/root.cer
EOF
fi
"$work_dir/promtool" check config "$work_dir/prometheus.yml"

install -o root -g root -m 0755 -- "$work_dir/prometheus" "$work_dir/promtool" "$binary_dir/"
install -o root -g "$account" -m 0640 -- "$work_dir/prometheus.yml" "$config_dir/prometheus.yml"
install -o root -g root -m 0644 -- "$script_dir/prometheus-self.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable prometheus-self.service
systemctl restart prometheus-self.service
