#!/usr/bin/env bash
# Bring the PAUK MongoDB and Neo4j dumps from the staging server into the
# local databases started by compose.yml. See docs/local-data.md.
#
#   bash refresh_local_data.sh auto      run every step without asking
#   bash refresh_local_data.sh confirm   ask before every step
#   bash refresh_local_data.sh resume    retry the newest download in tmp/dumps
#
# After a network drop rerun the same command: each file continues from its
# last downloaded byte. Needs ssh, stat, awk, docker and uv.
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash: stop docker from rewriting volume paths

MODE=${1:-}
case "$MODE" in
  auto | confirm | resume) ;;
  -r | --resume) MODE=resume ;;
  *) echo "usage: $0 auto|confirm|resume" >&2; exit 2 ;;
esac

cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
for var in PAUK_DUMP_SSH PAUK_DUMP_DIR MONGO_DB NEO4J_USER NEO4J_PASSWORD NEO4J_DATABASE; do
  if [ -z "${!var:-}" ]; then
    echo "missing $var, put it in .env (see docs/local-data.md)" >&2
    exit 1
  fi
done

LOCK=tmp/.refresh.lock
mkdir -p tmp
if ! mkdir "$LOCK" 2>/dev/null; then
  lpid=$(cat "$LOCK/pid" 2>/dev/null || echo)
  if [ -n "$lpid" ] && kill -0 "$lpid" 2>/dev/null; then
    echo "another refresh runs as pid $lpid; wait for it or remove $LOCK" >&2
    exit 1
  fi
  echo "taking over a stale lock from pid ${lpid:-unknown}"
fi
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT

FILES="mongo.archive.gz neo4j.dump system.dump manifest.json"
INTERVAL=${PAUK_PROGRESS_INTERVAL:-5}
ID=${ID:-}
D=

pause() {
  local answer
  [ "$MODE" = confirm ] || return 0
  read -r -p "  run this step? [y/N] " answer
  if [ "$answer" != y ] && [ "$answer" != Y ]; then
    echo "stopped, rerun later to continue"
    exit 0
  fi
}

progress() {
  awk -v f="$1" -v n="$2" -v t="$3" -v r="$4" '
    function hum(x,  u, i) { split("B KiB MiB GiB", u, " "); i = 1
      while (x >= 1024 && i < 4) { x /= 1024; i++ }
      return sprintf(i == 1 ? "%d %s" : "%.1f %s", x, u[i]) }
    BEGIN { printf "  %s: %d%%, %s of %s, %s/s\n", f, n * 100 / t, hum(n), hum(t), hum(r) }'
}

resume_dump() {
  echo "resume: continue the newest dump in tmp/dumps"
  D=$(ls -1dt tmp/dumps/*/ 2>/dev/null | head -1)
  [ -n "$D" ] || { echo "no dump under tmp/dumps to resume" >&2; exit 1; }
  D=${D%/}
  ID=${D#tmp/dumps/}
  echo "  resuming $ID, sha256 mismatches will refetch on their own"
}

pick_dump() {
  echo "step 1: pick a dump"
  pause
  if [ "$MODE" = confirm ]; then
    ssh "$PAUK_DUMP_SSH" "sudo ls -1dt $PAUK_DUMP_DIR/*/"
    read -r -p "  dump id [empty = freshest]: " ID
  fi
  if [ -z "$ID" ]; then
    ID=$(ssh "$PAUK_DUMP_SSH" "sudo ls -1dt $PAUK_DUMP_DIR/*/ | head -1 | xargs -n1 basename")
  fi
  D=tmp/dumps/$ID
  echo "  dump $ID -> $D"
}

download_dump() {
  echo "step 2: download into $D"
  pause
  mkdir -p "$D"
  local f size have now attempt=1 pid
  while :; do
    for f in $FILES; do
      size=$(ssh "$PAUK_DUMP_SSH" "sudo -n stat -c %s $PAUK_DUMP_DIR/$ID/$f" 2>/dev/null) || {
        echo "  $f: not readable on the server" >&2; exit 1; }
      have=$(stat -c %s "$D/$f" 2>/dev/null || echo 0)
      if [ "$have" -gt "$size" ]; then
        echo "  $f: local copy is $have bytes, server has $size, refetching"
        rm -f "$D/$f"; have=0
      fi
      if [ "$have" -lt "$size" ]; then
        [ "$have" -gt 0 ] && echo "  $f: resuming from $have bytes"
        ssh "$PAUK_DUMP_SSH" "sudo -n tail -c +$((have + 1)) $PAUK_DUMP_DIR/$ID/$f" >>"$D/$f" &
        pid=$!
        while kill -0 "$pid" 2>/dev/null; do
          sleep "$INTERVAL"
          now=$(stat -c %s "$D/$f" 2>/dev/null || echo "$have")
          progress "$f" "$now" "$size" "$(( (now - have) / INTERVAL ))"
          have=$now
        done
        wait "$pid" || { echo "  $f: transfer failed, rerun with resume" >&2; exit 1; }
        have=$(stat -c %s "$D/$f")
        if [ "$have" -ne "$size" ]; then
          rm -f "$D/$f"
          echo "  $f: got $have of $size bytes, refetching on the next pass"
        fi
      fi
      echo "  $f: complete"
    done
    if uv run python - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path

d = Path(sys.argv[1])
try:
    files = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["files"]
except Exception:
    sys.exit(1)  # unreadable manifest: retry the pass
bad = []
for name, want in files.items():
    f = d / name
    if not f.is_file():
        bad.append(name)
        continue
    if len(want) == 64 and hashlib.sha256(f.read_bytes()).hexdigest() != want:
        f.unlink()
        bad.append(name)
for name in bad:
    print(f"  bad: {name}")
sys.exit(1 if bad else 0)
PY
    then echo "  all sha256 match manifest.json"; break; fi
    attempt=$(( attempt + 1 ))
    if [ "$attempt" -gt 3 ]; then
      echo "files stay wrong after 3 passes, check the network and the server" >&2
      exit 1
    fi
    echo "pass $attempt: refetching the files that failed sha256"
  done
}

load_mongo() {
  echo "step 3: load Mongo into $MONGO_DB"
  pause
  docker compose up -d mongo
  docker compose exec -T mongo mongorestore --archive --gzip --drop <"$D/mongo.archive.gz"
}

load_neo4j() {
  echo "step 4: load Neo4j (system.dump stays on disk, it would reset the password)"
  pause
  docker compose stop neo4j
  docker run --rm --volumes-from "$(docker compose ps -qa neo4j)" --user 0 \
    -e NEO4J_server_memory_heap_max__size=1g \
    -v "$PWD/$D:/backup" \
    --entrypoint neo4j-admin neo4j:2026.05.0 \
    database load "$NEO4J_DATABASE" --from-path=/backup --overwrite-destination=true
  docker compose start neo4j
}

check() {
  echo "step 5: check"
  pause
  docker compose exec -T mongo mongo --quiet "$MONGO_DB" \
    --eval 'print("mongo repositories:", db.repositories.countDocuments())'
  docker compose exec -T neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" -d "$NEO4J_DATABASE" \
    "MATCH (n) RETURN count(n)"
}

case "$MODE" in
  resume) resume_dump ;;
  *) pick_dump ;;
esac
download_dump
load_mongo
load_neo4j
check
echo "done: $ID is loaded into the local databases"
