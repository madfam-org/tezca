#!/usr/bin/env bash
#
# scripts/ci/web-image-smoke.sh — run the web image the way the pod runs it, and
# ask it for what a link-preview fetcher asks for.
#
# WHY THIS EXISTS
# ---------------
# On 2026-12-24 every law's preview picture, `/leyes/<id>/opengraph-image`,
# answered 502 in production while the same route drew a PNG on a developer's
# machine and in `next start`. Nothing in CI ran the IMAGE: the build was
# checked (`filtered-install-check.sh`), the pages were tested on the whole
# install, and the picture failed only where the pod's limits apply.
#
# So this runs the image under the limits of
# `k8s/production/tezca-web-deployment.yaml`: a read-only root file system with
# its two writable mounts, 512 MB, half a CPU, the image's own user, and NO
# network, since the pod reaches the API and nothing on the internet. The API
# is therefore unreachable here, which is the «unknown» case of
# `apps/web/lib/law-heads.ts`: a page and its picture must still be served.
#
# Then it asserts, from inside the container (there is no network to publish a
# port on):
#   * the health route answers;
#   * a law page answers 200 and does not say «no encontrada»;
#   * the law's preview picture answers 200 with a PNG.
#
# On any failure the container's log is printed, so the cause is in the job's
# output and not in a pod nobody is reading.
#
# USAGE
#   scripts/ci/web-image-smoke.sh <image>
#
set -euo pipefail

IMAGE="${1:?usage: web-image-smoke.sh <image>}"
NAME="tezca-web-smoke-$$"
ORIGIN="http://127.0.0.1:3000"

finish() {
  status=$?
  if [ "$status" -ne 0 ]; then
    echo "::group::container log (last 120 lines)"
    docker logs "$NAME" 2>&1 | tail -n 120 || true
    echo "::endgroup::"
    docker inspect -f 'state: {{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' "$NAME" 2>/dev/null || true
  fi
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  exit "$status"
}
trap finish EXIT

docker run -d --name "$NAME" \
  --read-only \
  --tmpfs /tmp:rw,size=64m \
  --tmpfs /app/apps/web/.next/cache:rw,size=256m,uid=1001,gid=1001 \
  --memory 512m --cpus 0.5 \
  --network none \
  --user 1001 --cap-drop ALL --security-opt no-new-privileges \
  -e NEXT_PUBLIC_API_URL=https://api.tezca.mx/api/v1 \
  -e INTERNAL_API_URL=http://tezca-api.tezca.svc.cluster.local:8000/api/v1 \
  "$IMAGE" >/dev/null

# One request, from inside the container. Prints «<status> <bytes>» and leaves the body in /tmp/body.
get() {
  docker exec "$NAME" sh -c '
    rm -f /tmp/body /tmp/headers
    wget -q -S -T 60 -O /tmp/body "$1" 2>/tmp/headers || true
    status=$(sed -n "s/^ *HTTP\/[0-9.]* \([0-9]*\).*/\1/p" /tmp/headers | tail -n 1)
    bytes=$(wc -c </tmp/body 2>/dev/null || echo 0)
    echo "${status:-000} ${bytes}"
  ' sh "$1"
}

fail() { echo "FAIL: $*" >&2; exit 1; }

ready=""
for _ in $(seq 1 45); do
  if [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != "true" ]; then
    fail "the container stopped before it was ready"
  fi
  set -- $(get "$ORIGIN/api/health")
  if [ "$1" = "200" ]; then ready=yes; break; fi
  sleep 2
done
[ -n "$ready" ] || fail "the health route never answered 200"
echo "ok: health answers 200"

check_law() {
  law="$1"
  set -- $(get "$ORIGIN/leyes/$law")
  [ "$1" = "200" ] || fail "/leyes/$law answered $1, not 200, with the API unreachable"
  if docker exec "$NAME" grep -qi "no encontrada" /tmp/body; then
    fail "/leyes/$law says «no encontrada» when the API could not be reached"
  fi
  echo "ok: /leyes/$law answers 200 and does not say «no encontrada»"

  set -- $(get "$ORIGIN/leyes/$law/opengraph-image")
  [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = "true" ] || fail "the container died drawing the picture of $law"
  [ "$1" = "200" ] || fail "/leyes/$law/opengraph-image answered $1, not 200"
  magic=$(docker exec "$NAME" sh -c 'head -c 8 /tmp/body | od -An -tx1' | tr -d ' \n')
  [ "$magic" = "89504e470d0a1a0a" ] || fail "/leyes/$law/opengraph-image is not a PNG (first bytes: $magic, $2 bytes)"
  [ "$2" -gt 2000 ] || fail "/leyes/$law/opengraph-image is a PNG of only $2 bytes"
  echo "ok: /leyes/$law/opengraph-image is a PNG of $2 bytes"
}

# The Constitution and a state law: the two shapes of id.
check_law cpeum
check_law 30_75167

echo "web_image_smoke=OK image=$IMAGE"
