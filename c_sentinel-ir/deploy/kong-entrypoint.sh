#!/bin/sh
# deploy/kong-entrypoint.sh - render gateway/kong.yml with the JWT signing key
# and the ingest token, then hand over to Kong's own entrypoint.
#
# Why this exists. gateway/kong.yml is checked into git, so it cannot contain
# the signing key; the key arrives as $KONG_JWT_SECRET from deploy/.env. Kong
# offers no working way to inject it into a `jwt_secrets.secret` field in DB-less
# mode - `${{ env "..." }}` is decK's templating, not Kong's, and a
# `{vault://env/...}` reference resolves under `kong vault get` but is not
# dereferenced for that field in Kong 3.7. Both fail silently: the gateway
# starts healthy and rejects every valid token with "Invalid signature".
#
# So the substitution happens here, at container start, into a copy under /tmp.
# The mounted config stays read-only and key-free; the rendered copy exists only
# inside the running container's filesystem.
#
# Author: Colile

set -eu

SOURCE_CONFIG=/etc/kong/kong.yml
RENDERED_CONFIG=/tmp/kong.rendered.yml

# Stop with a clear message when a secret, or its place in the config, is missing.
require() {
    if [ -z "$2" ]; then
        echo "Error: $1 is not set; the gateway cannot start without it." >&2
        echo "Description: set $1 in deploy/.env" >&2
        exit 1
    fi
    if ! grep -q "__$1__" "$SOURCE_CONFIG"; then
        echo "Error: __$1__ not found in $SOURCE_CONFIG." >&2
        echo "Description: the gateway config no longer has a place for $1" >&2
        exit 1
    fi
}
require JWT_SECRET "${KONG_JWT_SECRET:-}"
require EVENT_INGEST_TOKEN "${KONG_EVENT_INGEST_TOKEN:-}"

# awk rather than sed: its index and substr cannot misread a character of a
# secret as part of a pattern. The secret goes through the environment, because
# awk -v would turn a backslash in it into something else.
fill() {
    SECRET="$2" awk -v placeholder="__$1__" '
    BEGIN { secret = ENVIRON["SECRET"] }
    {
        position = index($0, placeholder)
        if (position > 0) {
            $0 = substr($0, 1, position - 1) secret substr($0, position + length(placeholder))
        }
        print
    }'
}
umask 077
fill JWT_SECRET "$KONG_JWT_SECRET" < "$SOURCE_CONFIG" \
    | fill EVENT_INGEST_TOKEN "$KONG_EVENT_INGEST_TOKEN" > "$RENDERED_CONFIG"

chmod 600 "$RENDERED_CONFIG"

export KONG_DECLARATIVE_CONFIG="$RENDERED_CONFIG"
echo "Description: rendered gateway config to $RENDERED_CONFIG"

exec /docker-entrypoint.sh "$@"
