# Local data

How to bring the PAUK MongoDB and Neo4j dumps from the staging server to the
local databases started by `compose.yml`.

Three steps: pick the freshest dump on the server, download it into
`tmp/dumps/<id>/`, load it into the local Mongo and Neo4j.

`tmp/` is ignored by git. The dumps are large and `manifest.json` carries
credentials, so never commit them.

## Settings

Server coordinates live in `.env` (untracked). Export it before the commands:

```bash
set -a; . ./.env; set +a
```

- `PAUK_DUMP_SSH`: ssh target of the staging server.
- `PAUK_DUMP_DIR`: directory that holds the dump folders.
- `NEO4J_PASSWORD`: local Neo4j password. `MONGO_DB`: local database name.

In Git Bash prefix the `docker` commands with `MSYS_NO_PATHCONV=1`, otherwise a
volume path gets rewritten.

## 1. Pick a dump

The freshest folder (newest modification time) becomes the working `ID`:

```bash
ID=$(ssh "$PAUK_DUMP_SSH" "sudo ls -1dt $PAUK_DUMP_DIR/*/ | head -1 | xargs -n1 basename")
echo "$ID"
```

To take another dump, list the folders and set `ID` by hand:

```bash
ssh "$PAUK_DUMP_SSH" "sudo ls -1dt $PAUK_DUMP_DIR/*/ | head"
```

Every folder holds `mongo.archive.gz`, `neo4j.dump`, `system.dump` and
`manifest.json` with the sha256 of each file and a `verified` flag.

## 2. Download into tmp/dumps

The loop works the same in Windows Git Bash and on POSIX, with no tools beyond
`ssh`, `stat` and `awk`. Every 5 seconds it prints a line like
`  neo4j.dump: 42%, 34.1 MiB of 81.7 MiB, 2.9 MiB/s`: file, percent done,
downloaded out of the file size, speed in human units. After a network drop
rerun it: each file continues from its last downloaded byte.

```bash
D=tmp/dumps/$ID
mkdir -p "$D"
for f in mongo.archive.gz neo4j.dump system.dump manifest.json; do
  size=$(ssh "$PAUK_DUMP_SSH" "sudo -n stat -c %s $PAUK_DUMP_DIR/$ID/$f")
  have=$(stat -c %s "$D/$f" 2>/dev/null || echo 0)
  if [ "$have" -lt "$size" ]; then
    ssh "$PAUK_DUMP_SSH" "sudo -n tail -c +$((have + 1)) $PAUK_DUMP_DIR/$ID/$f" >> "$D/$f" &
    pid=$!
    while kill -0 "$pid" 2>/dev/null; do
      sleep 5
      now=$(stat -c %s "$D/$f" 2>/dev/null || echo "$have")
      awk -v f="$f" -v n="$now" -v t="$size" -v r="$(( (now - have) / 5 ))" '
        function hum(x,  u, i) { split("B KiB MiB GiB", u, " "); i = 1
          while (x >= 1024 && i < 4) { x /= 1024; i++ }
          return sprintf(i == 1 ? "%d %s" : "%.1f %s", x, u[i]) }
        BEGIN { printf "  %s: %d%%, %s of %s, %s/s\n", f, n * 100 / t, hum(n), hum(t), hum(r) }'
      have=$now
    done
    wait "$pid" || break
    echo "  $f: done"
  fi
done
```

Dump files are written once and never edited, so appending is safe. If a resumed
file fails its sha256 from `manifest.json`, delete it and rerun the loop. Neither
`pv` nor `rsync` ships in the scoop main bucket, so on Windows the loop above is
the dependency-free option.

On a machine that has `rsync` (POSIX or WSL) the same transfer is one command
with progress built in; it needs `rsync` and passwordless `sudo rsync` on the
server:

```bash
rsync -ah --partial --append-dest --info=progress2 \
  --rsync-path="sudo -n rsync" \
  "$PAUK_DUMP_SSH:$PAUK_DUMP_DIR/$ID/" "$D/"
```

## 3. Load Mongo

Starts the container if needed and replaces the collections in `MONGO_DB`:

```bash
docker compose up -d mongo
docker exec -i pauk-analytics-mongo \
  mongorestore --archive --gzip --drop < "$D/mongo.archive.gz"
```

## 4. Load Neo4j

The database must be offline, so stop the container, load from a throwaway
container over the same volume, then start it again:

```bash
docker compose stop neo4j
docker run --rm --volumes-from pauk-analytics-neo4j --user 0 \
  -e NEO4J_server_memory_heap_max__size=1g \
  -v "$PWD/$D:/backup" \
  --entrypoint neo4j-admin neo4j:2026.05.0 \
  database load neo4j --from-path=/backup --overwrite-destination=true
docker compose start neo4j
```

Do not load `system.dump`: it holds users and roles and would replace the local
Neo4j password.

## 5. Check

```bash
docker exec pauk-analytics-mongo mongo --quiet "$MONGO_DB" \
  --eval 'print(db.repositories.countDocuments())'
docker exec pauk-analytics-neo4j cypher-shell -u neo4j -p "$NEO4J_PASSWORD" \
  "MATCH (n) RETURN count(n)"
```
