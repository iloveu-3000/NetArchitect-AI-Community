# Operating a private project library

Use one current Community server on a trusted computer with encrypted storage. Keep the local port private. Host and Docker administrators have full access. Back up before upgrading or changing access rules. Do not start older versions against the restricted database because they do not enforce membership.

## Assign a project

The default library is shared. `NA_TEAM=1` requires sign-in for calculations. **Starting with `NA_PROJECT_ACL=1` also requires sign-in and permanently enables assignments for that database.** Removing the flag on a later start preserves restrictions. Activation invalidates sessions. Existing projects have no assignments until the operator grants them. A new project's creator receives access automatically.

For Docker Compose in PowerShell, after creating accounts as described in the [README](../README.md), run the first three lines. Replace 1 and account names with real local identifiers before running any grants.

```powershell
$env:NA_PROJECT_ACL = "1"
docker compose up -d --build --wait
docker compose exec planner python -m enterprise.members list
docker compose exec planner python -m enterprise.members grant 1 engineer1
docker compose exec planner python -m enterprise.members grant 1 reviewer1
docker compose exec planner python -m enterprise.members revoke 1 reviewer1
```

For a native installation, omit `docker compose exec planner` and start the server with the same setting. Grant at least one engineer before a reviewer. The last engineer cannot be removed. Assignments cover the full history. Reviewers can decide only on submissions by a separate engineer. Revocation blocks subsequent requests. It cannot recall downloaded documents or clear an open screen. Sign out and close the browser on shared computers.

## Optional authenticator

Use a private interactive terminal. The local operator and account holder should verify each other in person before setup or recovery.

```sh
docker compose exec planner python -m enterprise.mfa enroll engineer1
```

Enter the displayed setup key into the account holder's authenticator as a time-based code. Type the current six digits at the hidden prompt. Enrollment invalidates existing sessions. Clear the terminal history and scrollback, then sign in with a fresh code. Use a synchronized clock. The server accepts only the current 30-second code once. For a lost device the trusted operator can use `reset` in place of `enroll` after verifying identity. That removes the factor, so enroll the replacement immediately. Factor secrets reside in the database. Protect both live data and backups.

## Exercise recovery before relying on it

Use an installation with the same release and a Python build with SQLite serialization. Keep keys in a private location separate from backups. The example assumes existing protected directories outside the checkout. All outputs must be new files. Never put files in public repositories.

```sh
python -m enterprise.backup key ../keys/recovery.key
python -m enterprise.backup create ../backups/day1.nab --key ../keys/recovery.key
python -m enterprise.backup restore ../backups/day1.nab --key ../keys/recovery.key --out ../recovery/test.sqlite3
```

For Docker, run the following from the project folder using the same protected directories. The first two lines replace the native key and create commands. Use a new name on each run. Keep the output key outside the container. Replace `/keys/recovery.key` with an existing key path inside the mount when taking subsequent backups. Mount only the necessary trusted directories.

```powershell
docker compose run --rm --no-deps -v "$((Resolve-Path ../keys).Path):/keys" planner python -m enterprise.backup key /keys/recovery.key
docker compose run --rm --no-deps -v "$((Resolve-Path ../keys).Path):/keys:ro" -v "$((Resolve-Path ../backups).Path):/backups" planner python -m enterprise.backup create /backups/day1.nab --key /keys/recovery.key
docker compose run --rm --no-deps -v "$((Resolve-Path ../keys).Path):/keys:ro" -v "$((Resolve-Path ../backups).Path):/backups:ro" -v "$((Resolve-Path ../recovery).Path):/recovery" planner python -m enterprise.backup restore /backups/day1.nab --key /keys/recovery.key --out /recovery/test.sqlite3
```

The container runs as UID 10001. Grant only that account write access to its destination. Snapshot creation uses the [SQLite online backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup) and [Fernet authenticated encryption](https://cryptography.io/en/latest/fernet/). The 64 MiB source limit keeps the in-memory operation bounded. Lost keys cannot be recovered. The database snapshot excludes sessions and includes project history, accounts, authenticator seeds and access rules. Back up exports, attachments, evidence and provider settings separately.

A successful restore checks the archive, database integrity and current revisions. The restored database is plaintext. On an isolated workstation with no server running, place a copy in an empty native installation as `data/community.sqlite3`. Start that release, inspect assignments, sign in again and verify an expected revision, its review history and exports. Check for grants and factor changes made since the backup before allowing any users in. Keep the previous database offline for rollback. Record date, elapsed time, release, restore result and responsible operator privately.
