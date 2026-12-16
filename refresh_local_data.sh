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
for var in PAUK_DUMP_SSH PAUK_DUMP_DIR MONGO_DB NEO4J_PASSWORD; do
  if [ -z "${!var:-}" ]; then
    echo "missing $var, put it in .env (see docs/local-data.md)" >&2
    exit 1
  fi
done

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
  echo "  resuming $ID"
  # A broken tail can pass the size check after an odd drop, so delete files
  # whose sha256 differs from the manifest; the download step refetches them.
  uv run python - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path

d = Path(sys.argv[1])
try:
    files = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["files"]
except Exception:
    sys.exit(0)  # half manifest: download_dump resumes by size instead
for name, want in files.items():
    f = d / name
    if len(want) != 64 or not f.is_file():
        continue
    if hashlib.sha256(f.read_bytes()).hexdigest() != want:
        f.unlink()
        print(f"  removed bad {name}")
PY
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
  for f in $FILES; do
    size=$(ssh "$PAUK_DUMP_SSH" "sudo -n stat -c %s $PAUK_DUMP_DIR/$ID/$f")
    have=$(stat -c %s "$D/$f" 2>/dev/null || echo 0)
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
      wait "$pid" || { echo "  $f: transfer failed, rerun to resume" >&2; exit 1; }
      have=$(stat -c %s "$D/$f")
      [ "$have" -eq "$size" ] || { echo "  $f: got $have of $size bytes, rerun to resume" >&2; exit 1; }
    fi
    echo "  $f: complete"
  done
  echo "step 2b: sha256 against manifest.json"
  uv run python - "$D" <<'PY'
import hashlib, json, sys
from pathlib import Path

d = Path(sys.argv[1])
files = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["files"]
bad = []
for name, want in files.items():
    if len(want) != 64:  # server left a placeholder, nothing to compare
        continue
    got = hashlib.sha256((d / name).read_bytes()).hexdigest()
    print(f"  {'ok ' if got == want else 'BAD'} {name}")
    if got != want:
        bad.append(name)
if bad:
    sys.exit("checksum mismatch for " + ", ".join(bad) + ": delete those files, rerun")
PY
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
    database load neo4j --from-path=/backup --overwrite-destination=true
  docker compose start neo4j
}

check() {
  echo "step 5: check"
  pause
  docker compose exec -T mongo mongo --quiet "$MONGO_DB" \
    --eval 'print("mongo repositories:", db.repositories.countDocuments())'
  docker compose exec -T neo4j cypher-shell -u neo4j -p "$NEO4J_PASSWORD" \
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
