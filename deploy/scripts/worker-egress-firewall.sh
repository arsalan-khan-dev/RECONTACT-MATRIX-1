#!/usr/bin/env sh
set -eu

# Fail-closed IPv4 + IPv6 outbound firewall for rtm-secondpc worker.
# Must run as root inside the worker network namespace BEFORE Celery starts.
# Allows ONLY:
#   - Loopback (127.0.0.1 / ::1)
#   - recontact_internal (172.31.10.0/24) to Postgres (5432) and Redis (6379)
#   - Docker embedded DNS (127.0.0.11:53)
#   - Outbound IPv4 TCP 443 ONLY to comma-separated ALLOWED_EGRESS_IPS
# Drops all IPv6 outbound traffic and all private/loopback/link-local/metadata IPv4.

if ! command -v iptables >/dev/null 2>&1; then
  echo "ERROR: iptables binary is missing; failing closed." >&2
  exit 1
fi
if ! command -v ip6tables >/dev/null 2>&1; then
  echo "ERROR: ip6tables binary is missing; failing closed." >&2
  exit 1
fi
if [ -z "${ALLOWED_EGRESS_IPS:-}" ]; then
  echo "ERROR: ALLOWED_EGRESS_IPS must be set to comma-separated public IPv4 addresses." >&2
  exit 1
fi

# IPv6 default-deny so IPv6 cannot bypass IPv4 rules
ip6tables -F OUTPUT
ip6tables -P OUTPUT DROP
ip6tables -A OUTPUT -o lo -j ACCEPT
ip6tables -A OUTPUT -j DROP

# IPv4 default-deny
iptables -F OUTPUT
iptables -P OUTPUT DROP

iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -d 127.0.0.11 -p udp --dport 53 -j ACCEPT
iptables -A OUTPUT -d 127.0.0.11 -p tcp --dport 53 -j ACCEPT

# Internal database & Redis only
iptables -A OUTPUT -d 172.31.10.0/24 -p tcp --dport 5432 -j ACCEPT
iptables -A OUTPUT -d 172.31.10.0/24 -p tcp --dport 6379 -j ACCEPT

# Explicit deny for private, loopback, link-local, and cloud metadata destinations
iptables -A OUTPUT -d 10.0.0.0/8 -j DROP
iptables -A OUTPUT -d 172.16.0.0/12 -j DROP
iptables -A OUTPUT -d 192.168.0.0/16 -j DROP
iptables -A OUTPUT -d 127.0.0.0/8 -j DROP
iptables -A OUTPUT -d 169.254.0.0/16 -j DROP
iptables -A OUTPUT -d 224.0.0.0/4 -j DROP

is_public_ipv4() {
  candidate="$1"
  case "$candidate" in
    *[!0-9.]*|""|.*|*.) return 1 ;;
  esac
  OLD_DOT_IFS="$IFS"
  IFS="."
  set -- $candidate
  IFS="$OLD_DOT_IFS"
  [ "$#" -eq 4 ] || return 1
  for octet in "$1" "$2" "$3" "$4"; do
    case "$octet" in
      ""|*[!0-9]*) return 1 ;;
    esac
    [ "$octet" -ge 0 ] 2>/dev/null && [ "$octet" -le 255 ] 2>/dev/null || return 1
  done
  o1="$1"
  o2="$2"
  # Reject unspecified (0/8), loopback (127/8), private (10/8, 172.16/12, 192.168/16),
  # CGNAT (100.64/10), link-local/metadata (169.254/16), multicast/reserved (224+/4)
  [ "$o1" -eq 0 ] && return 1
  [ "$o1" -eq 10 ] && return 1
  [ "$o1" -eq 127 ] && return 1
  [ "$o1" -eq 169 ] && [ "$o2" -eq 254 ] && return 1
  [ "$o1" -eq 172 ] && [ "$o2" -ge 16 ] && [ "$o2" -le 31 ] && return 1
  [ "$o1" -eq 192 ] && [ "$o2" -eq 168 ] && return 1
  [ "$o1" -eq 100 ] && [ "$o2" -ge 64 ] && [ "$o2" -le 127 ] && return 1
  [ "$o1" -ge 224 ] && return 1
  return 0
}

allowed_count=0
OLD_IFS="$IFS"
IFS=","
for ip in $ALLOWED_EGRESS_IPS; do
  trimmed="$(printf '%s' "$ip" | tr -d '[:space:]')"
  if [ -n "$trimmed" ]; then
    if ! is_public_ipv4 "$trimmed"; then
      IFS="$OLD_IFS"
      echo "ERROR: Invalid or non-public IPv4 address in ALLOWED_EGRESS_IPS: ${trimmed}" >&2
      exit 1
    fi
    iptables -A OUTPUT -d "$trimmed" -p tcp --dport 443 -j ACCEPT
    allowed_count=$((allowed_count + 1))
  fi
done
IFS="$OLD_IFS"

if [ "$allowed_count" -eq 0 ]; then
  echo "ERROR: No valid ALLOWED_EGRESS_IPS entries were applied; failing closed." >&2
  exit 1
fi

# Verify default-deny policies are active before allowing Celery to start
iptables -S OUTPUT | grep -q "^-P OUTPUT DROP$"
ip6tables -S OUTPUT | grep -q "^-P OUTPUT DROP$"

echo "Applied fail-closed IPv4+IPv6 worker egress rules for port 443 -> ${ALLOWED_EGRESS_IPS}"
