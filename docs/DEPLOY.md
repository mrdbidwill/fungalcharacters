# Deploying fungalcharacters.org

Server: a shared Hostinger VPS (Ubuntu 24.04). Its address and the SSH key to use are in `deploy/server.env` on the maintainer's computer (not in git, because the repository is public).
nginx, certbot and Docker are already installed there. This site only adds its own pieces; nothing belonging to
other sites is changed.

| Piece | Where |
|---|---|
| Deploy user | set up by the Website Administrator (assumed `fc`, key-only SSH, in the docker group) |
| Code | `/home/fc/app/` (copied from the Mac by `deploy/deploy.sh`) |
| Secrets | `/home/fc/app/.env` (only on the server; template `.env.example`) |
| App | Docker: `docker-compose.prod.yml`, gunicorn on `127.0.0.1:8030` (gulfcoastfungi uses 8010, mrdbid.com 8020) |
| Database | PostgreSQL 17 in Docker, Compose project `fungalcharacters`, volume `fungalcharacters_pgdata` |
| Web server | nginx, set up by the Website Administrator (proposed block: `deploy/nginx_fungalcharacters.conf`) |
| Certificate | Let's Encrypt for fungalcharacters.org, www, .com, www.com — Website Administrator |
| Backups | nightly `deploy/backup.sh` → `/home/fc/backups/` (30 days), plus copies pulled to the Mac |
| Email | Resend, sending domain `mail.fungalcharacters.org`, SMTP `smtp.resend.com:465` |
| Server address and SSH key | `deploy/server.env` (`DEPLOY_HOST`, `DEPLOY_KEY`), not in git |

## Who does what (2026-11-25)
- **Website Administrator project:** server setup (deploy user, docker group, folders), nginx, DNS and the
  certificate. Its input from this project: the proposed nginx block `deploy/nginx_fungalcharacters.conf`
  (app on 127.0.0.1:8030; 8020 is the live mrdbid.com app) and the table above.
- **This project (Claude in VS Code):** deploys the app after that, with `deploy/deploy.sh`.

## First launch (after the Website Administrator's setup)
1. Confirm with the Website Administrator: deploy user and folders (assumed `fc`, `/home/fc/app`,
   `/home/fc/backups`), and the SSH key to use (`deploy/server.env`). Adjust `deploy/deploy.sh`
   and `deploy/backup.sh` if they differ.
2. Write `.env` on the server (new secret key and database password; a Resend API key created for this domain only,
   sending access), back up the local database, and run `deploy/deploy.sh --restore <dump>` so the live site
   starts from the local database (Will's review edits included).
3. Add the nightly backup to the deploy user's crontab.
4. Check: pages, email (a real password-reset message), two-factor sign-in, the accessibility audit against the live
   site. Then Will signs in and confirms.

## Updates after launch
`deploy/deploy.sh` (copies the code, waits while a photo description is running, rebuilds, restarts; migrations run at start). Claude runs it after tests pass.

## Photo descriptions (2026-11-29)
- A second container, `worker`, describes visitors' photos; only it has the Anthropic API key. Photos are in the Docker volume `uploads` (not backed up).
- The key is on the server only, at `/home/fc/app/secrets/anthropic_key`; deploy.sh does not copy or touch `secrets/`. It must exist **before** `up` (otherwise Docker makes a directory there). Folder `secrets` mode 700 (other users on the shared server cannot enter it); file mode 644 (the container's user can read the mounted file).
- To replace the key (expires 2027-03-31): copy the new file over it, then `docker compose -f docker-compose.prod.yml restart worker`.
- Off switch: set `DESCRIBE_ENABLED` to "0" in docker-compose.prod.yml and deploy. Monthly limit: `DESCRIBE_MONTH_LIMIT_USD` (default 95).

## Proposals and switches (2026-11-30; flag published 2026-12-01)
`RELEASE_PHOTO_FLAG_AND_SCHEMA` is on (the photo flag is public, Will 2026-12-01). These stay off in the server's
`.env` until Will says otherwise: `INAT_NOTES_ENABLED`, `INAT_POSTING_ENABLED`. (`SHOW_PROPOSALS` was removed with
release 1.4.0.) Before Stage B: the
privacy page says that the iNaturalist token sits in the sign-in session. Stage B also needs `INAT_CLIENT_ID`, the client secret in the file
`INAT_CLIENT_SECRET_FILE` (like the Anthropic key, never in git or `.env`), and `INAT_FIELDS`
(`FCC00082:917,…`). iNaturalist's redirect address: `https://fungalcharacters.org/describe/inat/callback/`.

Deploy of 2026-12-01 (Will: publish the photo flag; push and deploy after review):
1. deploy.sh (migrations 0010–0012 run at start).
2. Once: `manage.py rewrite_definitions --set corrections` (Atomate/Micaceous definitions with sources, FCC00655/661
   placeholders removed; safe to run again) and `manage.py load_photo_access` (loads the reviewed flag into the
   empty table; keeps rows already there).
3. Then server `.env`: `RELEASE_PHOTO_FLAG_AND_SCHEMA=1` and `SITE_OWNER_USERNAME` (Will's username); restart `web`.
   Loading the flag first means it is never public half-empty.
4. Check: /characters/all/ shows 748 characters with "What it takes to observe"; /characters/all.csv and .json load;
   FCC00270 shows its new definition.

Stage B secret: Claude puts the iNaturalist client secret in `/home/fc/app/secrets/inat_client_secret` (mode 644,
like the Anthropic key; deploy.sh never touches `secrets/`), piped from the Mac's Keychain item `fungalcharacters-inat`
(filled once by Will through a hidden-entry dialog) and never displayed. Only once that file exists, add
`- ./secrets/inat_client_secret:/run/secrets/inat_client_secret:ro` to the `web` service's volumes in
docker-compose.prod.yml (otherwise Docker makes a directory there), then switch Stage B on.

Deploy of 2026-12-01 (review fixes): after deploy.sh, once: `manage.py credit_history` and
`manage.py apply_review_2026_12_01` (both safe to run again).

Deploy of 2026-12-01 (definition sources): migration 0014 runs at start; then once, in this order:
`manage.py apply_review_2026_12_01` (renames the MushroomExpert source) and `manage.py import_definitions 1` (adds
the glossary sources and links batch 1's definitions). Both safe to run again.

Deploy of 2026-12-01 (clearer pages): after deploy.sh, once: `manage.py relabel_value_types` (safe to run again).
