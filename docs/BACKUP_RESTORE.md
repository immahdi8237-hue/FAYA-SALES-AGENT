# Backup & Restore Guide

## What to back up (and why)

| Asset | Location | Criticality |
|---|---|---|
| **PostgreSQL database** | `pgdata` volume (Compose) / PG data dir | All opportunities, proposals, conversations, pipeline, accounts (encrypted), audit logs. |
| **`FAYA_FERNET_KEY` / `FAYA_SECRET_KEY`** | Your `.env` (and offline copy) | **Without the Fernet key, stored credentials are permanently undecryptable.** Back this up securely and separately. |
| **Browser profiles** | `backend_data` volume → `/app/data/browser_profiles` | Saved authorized-browser sessions (avoids repeated manual logins). |
| **Uploaded/generated files** | `backend_data` volume → `/app/data` | Any local artifacts. |
| **Config** | root `.env`, `backend/.env` | Environment/secrets needed to restore. |

> Keep the encryption keys **offline** (password manager / sealed envelope). A database dump
> alone is not enough to recover connected accounts without the Fernet key.

---

## Docker Compose deployments

### Back up the database
```bash
# Timestamped SQL dump (custom format, compressed, restorable selectively)
STAMP=$(date +%Y%m%d-%H%M%S)
docker compose exec -T postgres pg_dump -U faya -Fc faya > "backup-faya-$STAMP.dump"
```
Plain SQL alternative:
```bash
docker compose exec -T postgres pg_dump -U faya faya > "backup-faya-$STAMP.sql"
```

### Back up the data volume (browser profiles, files)
```bash
docker run --rm \
  -v faya-sales-agent_backend_data:/data \
  -v "$(pwd)":/backup \
  alpine tar czf "/backup/backend_data-$STAMP.tar.gz" -C /data .
```
(Adjust the volume name with `docker volume ls`; Compose prefixes it with the project name.)

### Back up config/secrets
```bash
cp .env "env-backup-$STAMP"          # store OFFLINE, encrypted; contains secrets
```

### Restore the database
```bash
# From a custom-format dump (recommended)
docker compose exec -T postgres pg_restore -U faya -d faya --clean --if-exists < "backup-faya-<STAMP>.dump"

# From plain SQL
docker compose exec -T postgres psql -U faya -d faya < "backup-faya-<STAMP>.sql"
```

### Restore the data volume
```bash
docker run --rm \
  -v faya-sales-agent_backend_data:/data \
  -v "$(pwd)":/backup \
  alpine sh -c "cd /data && tar xzf /backup/backend_data-<STAMP>.tar.gz"
```

### Restore config
Put the saved `.env` back (with the **same** `FAYA_FERNET_KEY`), then:
```bash
docker compose up -d
```

---

## Manual / bare-metal deployments

### PostgreSQL
```bash
pg_dump -U faya -h 127.0.0.1 -Fc faya > "backup-faya-$STAMP.dump"
# restore:
pg_restore -U faya -h 127.0.0.1 -d faya --clean --if-exists < "backup-faya-$STAMP.dump"
```

### Data directory
```bash
tar czf "backend_data-$STAMP.tar.gz" -C backend/data .
# restore:
tar xzf "backend_data-$STAMP.tar.gz" -C backend/data
```

---

## Local development (SQLite)

The dev database is a single file:
```bash
cp backend/data/faya.db "backend/data/faya-backup-$STAMP.db"
# restore:
cp "backend/data/faya-backup-$STAMP.db" backend/data/faya.db
```
Stop the backend before copying to avoid a mid-write snapshot (SQLite is in WAL mode).

---

## Scheduled backups (cron example)

`/etc/cron.d/faya-backup` — nightly DB dump + weekly volume tar, 14-day retention:
```cron
0 3 * * *  root  cd /opt/faya && STAMP=$(date +\%Y\%m\%d-\%H\%M\%S) && docker compose exec -T postgres pg_dump -U faya -Fc faya > /var/backups/faya/db-$STAMP.dump && find /var/backups/faya -name 'db-*.dump' -mtime +14 -delete
30 3 * * 0 root  cd /opt/faya && STAMP=$(date +\%Y\%m\%d) && docker run --rm -v faya-sales-agent_backend_data:/data -v /var/backups/faya:/backup alpine tar czf /backup/data-$STAMP.tar.gz -C /data .
```

---

## Verify a backup (do this periodically)

1. Restore the dump into a **scratch** database:
   ```bash
   docker compose exec -T postgres createdb -U faya faya_restore_test
   docker compose exec -T postgres pg_restore -U faya -d faya_restore_test < backup-faya-<STAMP>.dump
   ```
2. Sanity-check row counts:
   ```bash
   docker compose exec -T postgres psql -U faya -d faya_restore_test \
     -c "select count(*) from opportunities;"
   ```
3. Drop the scratch DB: `docker compose exec -T postgres dropdb -U faya faya_restore_test`.

## Disaster-recovery notes

- Restoring to a **new** host: install Docker, copy the repo, restore `.env` (same
  `FAYA_FERNET_KEY`), `docker compose up -d`, then restore the DB dump and data volume.
- If the Fernet key is lost, connected-account credentials cannot be recovered — you must
  re-enter and re-verify them from the admin panel. The rest of the data (opportunities,
  proposals, pipeline) is unaffected.
- After restore, run `GET /health` and `GET /api/operations/status`, and trigger a manual daily
  run to confirm end-to-end operation.
