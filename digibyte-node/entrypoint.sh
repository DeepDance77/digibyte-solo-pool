#!/bin/sh
# Startet digibyted. Erzeugt beim ersten Start zufaellige RPC-Zugangsdaten.
#  - Klartext-Passwort nur in $SECRETS_DIR/node-rpc.env (Modus 0600)
#  - digibyte.conf enthaelt nur den gesalzenen Hash (rpcauth), nie das Passwort
# DGB_DRYRUN=1: schreibt Dateien, gibt die Startargumente aus und beendet sich (fuer Tests).
set -eu
umask 077

die() { echo "entrypoint: $*" >&2; exit 1; }

NETWORK="${DIGIBYTE_NETWORK:-main}"
DATA_DIR="${DATA_DIR:-/data}"
SECRETS_DIR="${SECRETS_DIR:-/secrets}"
DIGIBYTE_BIN="${DIGIBYTE_BIN:-digibyted}"
RPC_PORT=14022
RPC_USER=dgbpool
# Komma-getrennte Netze, die den RPC erreichen duerfen (private Docker-Netze). Der RPC-Port wird nie veroeffentlicht.
RPC_ALLOW_IP="${RPC_ALLOW_IP:-172.16.0.0/12,192.168.0.0/16,10.0.0.0/8}"
DBCACHE_MB="${DBCACHE_MB:-300}"
MAX_CONNECTIONS="${MAX_CONNECTIONS:-40}"
PRUNE_MB="${PRUNE_MB:-0}"

# Vom Dashboard (Einstellungen) geaenderte Werte: <secrets>/node-tuning.env ueberschreibt die Werte aus dem Compose. Es werden nur
# die drei bekannten Schluessel gelesen, und nur reine Zahlen (sonst gilt der Wert aus dem Compose).
TUNING="${SECRETS_DIR:-/secrets}/node-tuning.env"
if [ -f "$TUNING" ]; then
  while IFS='=' read -r k v; do
    case "$k" in
      DBCACHE_MB|MAX_CONNECTIONS|PRUNE_MB)
        case "$v" in ''|*[!0-9]*) echo "node-tuning.env: ignoriere $k (keine Zahl)" ;; *) eval "$k=\$v" ;; esac ;;
    esac
  done < "$TUNING"
fi

case "$NETWORK" in
  main) NETFLAG="" ;;
  test) NETFLAG="-testnet" ;;
  regtest) NETFLAG="-regtest" ;;
  *) die "DIGIBYTE_NETWORK must be main, test or regtest (got: $NETWORK)" ;;
esac
for v in DBCACHE_MB MAX_CONNECTIONS PRUNE_MB; do
  eval "val=\$$v"
  case "$val" in ''|*[!0-9]*) die "$v must be a non-negative integer" ;; esac
done
case "$RPC_ALLOW_IP" in ''|*[!0-9a-fA-F.:/,]*) die "RPC_ALLOW_IP contains invalid characters" ;; esac

mkdir -p "$DATA_DIR" "$SECRETS_DIR"
CREDS="$SECRETS_DIR/node-rpc.env"
CONF="$DATA_DIR/digibyte.conf"

RPC_PASSWORD=""
if [ -f "$CREDS" ]; then
  RPC_PASSWORD="$(sed -n 's/^RPC_PASSWORD=//p' "$CREDS" | head -n 1)"
fi
if [ -z "$RPC_PASSWORD" ]; then
  RPC_PASSWORD="$(openssl rand -hex 32)"
  [ -n "$RPC_PASSWORD" ] || die "could not generate RPC password"
fi
tmp="$CREDS.tmp.$$"
printf 'RPC_USER=%s\nRPC_PASSWORD=%s\nRPC_PORT=%s\n' "$RPC_USER" "$RPC_PASSWORD" "$RPC_PORT" > "$tmp"
chmod 600 "$tmp"
mv "$tmp" "$CREDS"

# rpcauth-Format laut Core (httprpc.cpp): user:salt$HMAC_SHA256(key=salt, msg=password)
SALT="$(openssl rand -hex 16)"
HASH="$(printf '%s' "$RPC_PASSWORD" | openssl dgst -sha256 -hmac "$SALT" -r | cut -d' ' -f1)"
[ -n "$HASH" ] || die "could not compute rpcauth hash"

tmpc="$CONF.tmp.$$"
{
  echo "server=1"
  echo "disablewallet=1"
  echo "listen=1"
  echo "printtoconsole=1"
  echo "rpcauth=$RPC_USER:$SALT\$$HASH"
} > "$tmpc"
chmod 600 "$tmpc"
mv "$tmpc" "$CONF"

# -rpcthreads/-rpcworkqueue: mehr Luft fuer kurze Lastspitzen (Standard 4 Threads / Warteschlange 16). Die eigentliche Ursache der
# Warnung "http work queue depth exceeded" waren blockierte Long-Polls des Pools (siehe stratum/dgbpool/template_manager.py).
set -- "-conf=$CONF" "-datadir=$DATA_DIR" \
  "-rpcbind=0.0.0.0" "-rpcport=$RPC_PORT" \
  "-dbcache=$DBCACHE_MB" "-maxconnections=$MAX_CONNECTIONS" \
  "-rpcthreads=8" "-rpcworkqueue=64"
OLD_IFS="$IFS"; IFS=","
for net in $RPC_ALLOW_IP; do
  [ -n "$net" ] && set -- "$@" "-rpcallowip=$net"
done
IFS="$OLD_IFS"
[ -n "$NETFLAG" ] && set -- "$@" "$NETFLAG"
[ "$PRUNE_MB" != "0" ] && set -- "$@" "-prune=$PRUNE_MB"

if [ "${DGB_DRYRUN:-0}" = "1" ]; then
  echo "DRYRUN: $DIGIBYTE_BIN $*"
  exit 0
fi
exec "$DIGIBYTE_BIN" "$@"
