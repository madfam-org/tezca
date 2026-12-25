#!/usr/bin/env bash
#
# scripts/ci/web-image-smoke.sh — run the web image the way the pod runs it, and
# ask it for what a crawler and a link-preview fetcher ask for.
#
# WHY THIS EXISTS
# ---------------
# On 2026-12-24 every law's preview picture, `/leyes/<id>/opengraph-image`,
# answered 502 in production, and a law that did not exist answered 200.
# Nothing in CI ran the IMAGE or asked it for either: the build was checked
# (`filtered-install-check.sh`) and the pages were tested piece by piece.
#
# The picture's cause, which this job's first run printed: its markup had a
# `<div>` with two children and no `display`, which the renderer refuses. It
# refuses while the picture streams, after the status was sent, so the
# connection broke and the proxy answered 502. It had failed since the route
# was written (2026-03-17).
#
# So this runs the image under the limits of
# `k8s/production/tezca-web-deployment.yaml`: a read-only root file system with
# its two writable mounts, 512 MB, half a CPU, the image's own user, and a
# network with no way out, since the pod reaches the API and nothing on the
# internet. It runs it twice:
#
#   1. with NO API to reach. That is the «unknown» case of
#      `apps/web/lib/law-heads.ts`: a law page and its picture must still be
#      served, and nothing may answer 404.
#   2. beside a stub API (a few lines of Node, run from this same image) that
#      lists two laws, knows a third that is not in the list, and answers 404
#      for any other. Then: a listed law has its own title and picture; the
#      law that is not in the list is found; a law that does not exist answers
#      HTTP 404, says `noindex` and names no canonical address.
#
# Requests are made from inside the container, by Node, and the whole body is
# read: a picture that fails while it streams has a good status and a broken body.
#
# On any failure the container's log is printed, so the cause is in the job's
# output and not in a pod nobody is reading.
#
# USAGE
#   scripts/ci/web-image-smoke.sh <image>
#
set -euo pipefail

IMAGE="${1:?usage: web-image-smoke.sh <image>}"
WEB="tezca-web-smoke-$$"
STUB="tezca-api-stub-$$"
NET="tezca-smoke-$$"
ORIGIN="http://127.0.0.1:3000"

finish() {
  status=$?
  if [ "$status" -ne 0 ]; then
    echo "::group::container log (last 120 lines)"
    docker logs "$WEB" 2>&1 | tail -n 120 || true
    echo "::endgroup::"
    docker inspect -f 'state: {{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' "$WEB" 2>/dev/null || true
  fi
  docker rm -f "$WEB" "$STUB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  exit "$status"
}
trap finish EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

# No way out: the pod reaches the API and nothing else.
docker network create --internal "$NET" >/dev/null

# The stub API. `law-heads` is the inventory; `ley_nueva` is a law ingested
# after the inventory was read; `cpeum` has a text of two articles, and its
# second article says on whose behalf it was asked for; everything else does
# not exist.
STUB_JS='
const http = require("http");
const fields = ["id","updated_at","name","short_name","tier","category","state","status","source_url"];
const heads = { count: 2, fields, laws: [
  ["cpeum", "2026-01-01T00:00:00Z", "Constitucion de prueba del humo", null, "federal", "Constitucional", null, "vigente", null],
  ["30_75167", "2026-01-01T00:00:00Z", "Ley estatal de prueba del humo", null, "state", null, "Veracruz", "vigente", null],
] };
http.createServer((req, res) => {
  const path = req.url.split("?")[0];
  const json = (code, body) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };
  if (path === "/api/v1/law-heads/") return json(200, heads);
  if (path === "/api/v1/laws/ley_nueva/") return json(200, { id: "ley_nueva", name: "Ley nueva de prueba del humo", tier: "federal" });
  if (path === "/api/v1/laws/cpeum/articles/") return json(200, { law_id: "cpeum", total: 2, articles: [
    { article_id: "1", kind: "articulo", text: "Texto de prueba del humo, articulo uno." },
    { article_id: "2", kind: "articulo", text: "Leido para " + (req.headers["x-forwarded-for"] || "nadie") + "." },
  ] });
  json(404, { detail: "Not found." });
}).listen(8000, "0.0.0.0");
'

start_web() {
  docker rm -f "$WEB" >/dev/null 2>&1 || true
  docker run -d --name "$WEB" \
    --read-only \
    --tmpfs /tmp:rw,size=64m \
    --tmpfs /app/apps/web/.next/cache:rw,size=256m,uid=1001,gid=1001 \
    --memory 512m --cpus 0.5 \
    --network "$NET" \
    --user 1001 --cap-drop ALL --security-opt no-new-privileges \
    -e NEXT_PUBLIC_API_URL=https://api.tezca.mx/api/v1 \
    -e INTERNAL_API_URL=http://tezca-api-stub:8000/api/v1 \
    "$IMAGE" >/dev/null

  for _ in $(seq 1 45); do
    if [ "$(docker inspect -f '{{.State.Running}}' "$WEB")" != "true" ]; then
      fail "the container stopped before it was ready"
    fi
    set -- $(get /api/health)
    if [ "$1" = "200" ]; then echo "ok: health answers 200"; return 0; fi
    sleep 2
  done
  fail "the health route never answered 200"
}

# One request, from inside the container. Prints «<status> <bytes>» and leaves
# the body in /tmp/body. «000» when the request or its body failed.
get() {
  docker exec -e TARGET="$ORIGIN$1" "$WEB" node -e '
    fetch(process.env.TARGET, { signal: AbortSignal.timeout(60000) })
      .then(async (res) => {
        const body = Buffer.from(await res.arrayBuffer());
        require("fs").writeFileSync("/tmp/body", body);
        console.log(res.status + " " + body.length);
      })
      .catch(() => console.log("000 0"));
  '
}

# The same, as a visitor at address $1, named as the edge names it.
get_from() {
  docker exec -e TARGET="$ORIGIN$2" -e VISITOR="$1" "$WEB" node -e '
    fetch(process.env.TARGET, { headers: { "cf-connecting-ip": process.env.VISITOR }, signal: AbortSignal.timeout(60000) })
      .then(async (res) => {
        const body = Buffer.from(await res.arrayBuffer());
        require("fs").writeFileSync("/tmp/body", body);
        console.log(res.status + " " + body.length);
      })
      .catch(() => console.log("000 0"));
  '
}

body_has() { docker exec "$WEB" grep -qi -- "$1" /tmp/body; }

# Whether the page carries $1 as SERVED: in its markup, not in what React sends
# as JSON inside <script> for the browser to draw later.
served_has() {
  docker exec -e NEEDLE="$1" "$WEB" node -e '
    const html = require("fs").readFileSync("/tmp/body", "utf8").replace(/<script[\s\S]*?<\/script>/g, "");
    process.exit(html.includes(process.env.NEEDLE) ? 0 : 1);
  '
}

alive() { [ "$(docker inspect -f '{{.State.Running}}' "$WEB")" = "true" ] || fail "the container died $1"; }

# The text of the page's <h1> as it is SERVED, before any script runs. What React
# sends for later is JSON inside <script>, so it does not count. With «visible»,
# neither does what it sends as `<div hidden id="S:…">` for a script to reveal:
# a reader that skips hidden elements never sees it.
heading() {
  docker exec -e MODE="${1:-}" "$WEB" node -e '
    let html = require("fs").readFileSync("/tmp/body", "utf8").replace(/<script[\s\S]*?<\/script>/g, "");
    if (process.env.MODE === "visible") html = html.split(/<div hidden(?:="")? id="S:/)[0];
    const h1 = html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/);
    console.log(h1 ? h1[1].replace(/<[^>]*>/g, "").trim() : "");
  '
}

# A law page that must be served, and must not say the law was not found.
check_page() {
  set -- "$1" "${2:-}" $(get "/leyes/$1")
  [ "$3" = "200" ] || fail "/leyes/$1 answered $3, not 200"
  if body_has "no encontrada"; then fail "/leyes/$1 says «no encontrada»"; fi
  if [ -n "$2" ] && ! body_has "$2"; then fail "/leyes/$1 does not carry the law's own name «$2»"; fi
  if [ -n "$2" ] && [ "$(heading)" != "$2" ]; then fail "/leyes/$1 is not served with the law's name as its heading: «$(heading)»"; fi
  echo "ok: /leyes/$1 answers 200${2:+ with its own name}"
}

# A law's picture: all of it read, and a PNG.
check_picture() {
  set -- "$1" $(get "/leyes/$1/opengraph-image")
  alive "drawing the picture of $1"
  [ "$2" = "200" ] || fail "/leyes/$1/opengraph-image answered $2, not 200 (000 = the picture broke while it streamed)"
  magic=$(docker exec "$WEB" sh -c 'head -c 8 /tmp/body | od -An -tx1' | tr -d ' \n')
  [ "$magic" = "89504e470d0a1a0a" ] || fail "/leyes/$1/opengraph-image is not a PNG (first bytes: $magic, $3 bytes)"
  [ "$3" -gt 2000 ] || fail "/leyes/$1/opengraph-image is a PNG of only $3 bytes"
  echo "ok: /leyes/$1/opengraph-image is a PNG of $3 bytes"
}

echo "── 1. no API to reach ──"
start_web
# The Constitution and a state law: the two shapes of id.
for law in cpeum 30_75167; do
  check_page "$law"
  check_picture "$law"
done
# Nothing is known to be missing when nothing could be read.
set -- $(get /leyes/no_existe_zz)
[ "$1" = "200" ] || fail "/leyes/no_existe_zz answered $1 with the API unreachable: an API that cannot be reached must never answer 404"
echo "ok: with the API unreachable, no law answers 404"

echo "── 2. beside a stub API ──"
docker run -d --name "$STUB" --network "$NET" --network-alias tezca-api-stub \
  --read-only --user 1001 --cap-drop ALL --security-opt no-new-privileges \
  "$IMAGE" node -e "$STUB_JS" >/dev/null
stub_up=""
for _ in $(seq 1 20); do
  if docker exec "$STUB" node -e 'fetch("http://127.0.0.1:8000/api/v1/law-heads/").then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))' 2>/dev/null; then
    stub_up=yes
    break
  fi
  sleep 1
done
[ -n "$stub_up" ] || { docker logs "$STUB" 2>&1 | tail -n 20; fail "the stub API never answered"; }
start_web
# The law's text is in the page as served, and it was read on the visitor's
# behalf. Until 2026-12-25 a law page was served with the law's name and none of
# its text, so a search engine or an assistant read no article. This is the
# first read of the law here: a later one is answered from memory.
set -- $(get_from 203.0.113.9 /leyes/cpeum)
[ "$1" = "200" ] || fail "/leyes/cpeum answered $1, not 200"
served_has "Texto de prueba del humo, articulo uno." || fail "/leyes/cpeum is served without the law's text"
served_has "Leido para 203.0.113.9." || fail "the law's text was not asked for on the visitor's behalf"
echo "ok: /leyes/cpeum is served with the law's text, read on the visitor's behalf"
check_page cpeum "Constitucion de prueba del humo"
served_has "Texto de prueba del humo, articulo uno." || fail "/leyes/cpeum lost the law's text on its second read"
echo "ok: a second reader of /leyes/cpeum is served the text too"
check_picture cpeum
check_page 30_75167 "Ley estatal de prueba del humo"
check_picture 30_75167
# A law ingested since the inventory was read is found, not answered 404.
check_page ley_nueva "Ley nueva de prueba del humo"

set -- $(get /leyes/no_existe_zz)
[ "$1" = "404" ] || fail "/leyes/no_existe_zz answered $1, not 404, for a law that does not exist"
body_has "noindex" || fail "the page of a law that does not exist does not say noindex"
if body_has 'rel="canonical"'; then fail "the page of a law that does not exist names a canonical address"; fi
echo "ok: a law that does not exist answers 404, noindex, with no canonical address"

set -- $(get /leyes/no_existe_zz/opengraph-image)
[ "$1" = "404" ] || fail "/leyes/no_existe_zz/opengraph-image answered $1, not 404"
echo "ok: the picture of a law that does not exist answers 404"

set -- $(get /)
[ "$1" = "200" ] || fail "the home page answered $1, not 200"
body_has 'rel="canonical"' || fail "the home page names no canonical address"
echo "ok: the home page answers 200 and names its canonical address"

# Pages built ahead of time. Until 2026-12-24 they were served with no text: a
# component around the whole page left all of it for the browser to draw, so a
# reader that runs no script, as most AI crawlers do not, saw an empty page.
for path in / /precios /acerca-de /desarrolladores; do
  set -- $(get "$path")
  [ "$1" = "200" ] || fail "$path answered $1, not 200"
  [ -n "$(heading visible)" ] || fail "$path is served with no visible heading: its text is left for a script to draw or to reveal"
  echo "ok: $path is served with its heading, «$(heading visible)»"
done

echo "web_image_smoke=OK image=$IMAGE"
