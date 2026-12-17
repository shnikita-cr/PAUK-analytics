# Local data

How to bring the PAUK MongoDB and Neo4j dumps from the staging server to the
local databases started by `compose.yml`.

`refresh_local_data.sh` in the repository root runs the whole flow: pick a
dump, download it into `tmp/dumps/<id>/`, load Mongo, load Neo4j, print row
counts.

```bash
bash refresh_local_data.sh auto      # no questions
bash refresh_local_data.sh confirm   # ask before every step
bash refresh_local_data.sh resume    # retry the newest download in tmp/dumps
```

`tmp/` is ignored by git. The dumps are large and `manifest.json` carries
credentials, so never commit them.

## Settings

Server coordinates live in `.env` (untracked). The script exports it itself;
source it before manual commands:

```bash
set -a; . ./.env; set +a
```

- `PAUK_DUMP_SSH`: ssh target of the staging server.
- `PAUK_DUMP_DIR`: directory that holds the dump folders.
- `NEO4J_PASSWORD`: local Neo4j password. `MONGO_DB`: local database name.

The script sets `MSYS_NO_PATHCONV=1` so Git Bash does not rewrite docker
volume paths; export it yourself for manual `docker` commands.

## Modes

- `auto`: takes the dump folder with the newest modification time, downloads,
  loads and checks it in one run.
- `confirm`: prints the dump folders, lets you type any id (empty = freshest),
  then asks before every step. Answering `n` stops the script there; a later
  `resume` continues.
- `resume`: takes the newest folder in `tmp/dumps` and runs the remaining
  steps. The download repairs what a broken run left behind (see step 2), so
  after a network drop or a killed run this is the mode to reach for.

## What each step does

1. Pick: the working `ID` is the newest dump folder by modification time,
   unless `confirm` was given another id.
2. Download: a lock `tmp/.refresh.lock` refuses a second concurrent run, so
   two processes cannot append to one file at once. Per file the script
   compares the local size with the server one, streams the missing tail with
   `sudo -n tail -c +N` and prints lines like
   `  neo4j.dump: 42%, 34.1 MiB of 208.0 MiB, 2.9 MiB/s`. A local file longer
   than the server copy is refetched from zero. When all files are complete it
   checks every sha256 against `manifest.json`; files that fail are deleted
   and refetched inside the same run, up to three passes. Dump files are
   written once and never edited, so appending is safe.
3. Mongo: `mongorestore --archive --gzip --drop` replaces the collections.
4. Neo4j: the container stops, `neo4j-admin database load` runs from a
   throwaway container over the compose volume, then the container starts
   again. `system.dump` downloads for the record but is never loaded: it
   would replace the local Neo4j password.
5. Check: repository count in Mongo, node count in Neo4j.

On a machine that has `rsync` (POSIX or WSL) the same transfer is one command
with progress built in; it needs `rsync` and passwordless `sudo rsync` on the
server:

```bash
rsync -ah --partial --append-dest --info=progress2 \
  --rsync-path="sudo -n rsync" \
  "$PAUK_DUMP_SSH:$PAUK_DUMP_DIR/$ID/" "tmp/dumps/$ID/"
```
