# Deploying Paxen, step by step

| Piece | What it does | Where |
|---|---|---|
| **API** | serves the app (`backend/`, Dockerfile default command) | Railway service `api` |
| **Worker** | records every Tube, Overground, Elizabeth line, DLR and tram prediction (every 30 s; buses are shown live only, never recorded); infers arrivals, sends alerts, retrains (`python -m paxen.worker`) | Railway service `worker`, same code |
| **Database** | PostgreSQL: users, trips, alerts, sampled predictions, arrivals | Railway Postgres |
| **Raw archive** | every TfL response, gzip-compressed, so history can always be rebuilt | Cloudflare R2 bucket |
| **Web app** | the Next.js app (`web/`) | Vercel |

Total time: about 30 minutes. Tested locally on PostgreSQL 16 with live TfL data.

---

## Step 1: Cloudflare R2 for the raw archive (~10 min)

1. Sign up or log in at **https://dash.cloudflare.com/sign-up**.
2. In the left menu open **R2 Object Storage**. If asked, add a payment method. The free tier covers 10 GB;
   Paxen adds about **1 GB a day** compressed (rail only), about $0.45 a month for each month of history.
3. Click **Create bucket** and name it `paxen-raw`. Location: **Automatic** (or a European jurisdiction hint).
4. Back on the R2 page, click **Manage R2 API Tokens** (or **API → Manage API tokens**) → **Create API token**:
   - Permissions: **Object Read & Write**
   - Specify bucket: **paxen-raw**
   - Click **Create**.
5. Copy these three values from the page shown (they're only shown once):
   - **Access Key ID**
   - **Secret Access Key**
   - **Endpoint for S3 clients**: `https://<account-id>.r2.cloudflarestorage.com`

## Step 2: Railway project and database (~5 min)

1. Sign in at **https://railway.com** with GitHub.
2. **New Project → Deploy from GitHub repo → `Paxdolmes/Paxen`**. This creates the first service.
3. Open the service → **Settings**:
   - **Source → Root directory:** `backend`
   - **Source → Branch:** `claude/happy-shannon-mkx82r` (or `main` once merged)
   - **Deploy → Region:** **EU West (Amsterdam)**. Users' places and trips are personal data, so keep them in the EU.
   - **Networking → Generate domain.** Note the URL, e.g. `https://paxen-api-production.up.railway.app`.
   - Rename the service `api`.
4. In the project: **+ Create → Database → PostgreSQL**. Set its region to **EU West** too.

## Step 3: Variables for the `api` service (~3 min)

`api` → **Variables → Raw editor**, paste and fill in:

```
DATABASE_URL=${{Postgres.DATABASE_URL}}
PAXEN_PROVIDER=tfl
TFL_APP_KEY=<your TfL "paxen" primary key>
PAXEN_RUN_WORKERS=0
```

## Step 4: The `worker` service (~5 min)

1. In the project: **+ Create → GitHub repo → `Paxdolmes/Paxen`**.
2. **Settings:** Root directory `backend`, same branch, region **EU West**.
3. **Settings → Deploy → Custom start command:** `python -m paxen.worker`
4. No domain needed. Rename it `worker`.
5. **Variables → Raw editor:**
   ```
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   PAXEN_PROVIDER=tfl
   TFL_APP_KEY=<your TfL "paxen" primary key>
   PAXEN_POLL_INTERVAL=30
   PAXEN_RECORD_MODES=tube,overground,elizabeth-line,tram
   PAXEN_PREDICTION_RETENTION_DAYS=0   # keep every day (0); a number deletes days older than that
   PAXEN_DB_PAUSE_MB=4200              # disk safety switch: see Costs; raise it with a bigger volume
   PAXEN_DB_KEEP_DAYS=3                # days the database keeps; older days are read from the history store
   PAXEN_ARCHIVE_URL=s3://paxen-raw/london
   AWS_ACCESS_KEY_ID=<R2 Access Key ID>
   AWS_SECRET_ACCESS_KEY=<R2 Secret Access Key>
   AWS_ENDPOINT_URL=<R2 endpoint for S3 clients>
   AWS_REGION=auto
   APNS_KEY_ID=${{api.APNS_KEY_ID}}
   APNS_TEAM_ID=${{api.APNS_TEAM_ID}}
   APNS_PRIVATE_KEY=${{api.APNS_PRIVATE_KEY}}
   ```

   The three `APNS_` lines copy the iPhone push settings from the `api` service: the worker sends the alerts and daily
   briefings, so without them no push reaches a phone. Check `/v1/health` → `data.push.worker.apns_configured`.

   Buses are shown live only (arrivals and journey planning come straight from TfL): nothing about them is recorded
   or archived. `PAXEN_ARCHIVE_ONLY_MODES` is no longer used; delete it if it is still set.

## Step 5: Check the backend (~2 min)

1. Open `https://<your-api-domain>/v1/health`. You should see `"provider":"tfl"`, and within a minute `"fresh":true`.
2. Refresh after a few minutes: `predictions_recorded` and `observed_arrivals` should keep rising.
3. `worker` → **Logs**: look for lines like
   `recorder: {'network': [{'mode': 'tube', 'seen': 3560, 'kept': 520, 'archived': True}, …]` every 30 s.
   `archived: True` means R2 is working.
4. In Cloudflare → R2 → `paxen-raw`, files appear under `london/raw/tfl/<date>/<hour>/`.

## Step 6: The web app on Vercel (~5 min)

1. **https://vercel.com/new → Import `Paxdolmes/Paxen`.**
2. **Root directory:** `web`.
3. **Environment variables:** `NEXT_PUBLIC_PAXEN_API_URL` = your Railway API URL (no trailing slash).
4. **Deploy.** Open the URL on your phone → Share → **Add to Home Screen**.
5. Optional: on both Railway services set `PAXEN_CORS_ORIGINS=https://<your-app>.vercel.app`.

## Step 7: Leave it running

- **~1 day:** enough raw samples network-wide.
- **~2 weeks:** every weekday and time of day seen twice.
- **~3 weeks:** the real test, on a held-out week. The model switches itself on only if it beats TfL.
- **2–3 months:** disruption-specific patterns.

---

## What's stored where
| Data | Location | Retention |
|---|---|---|
| Users, places (~10 m precision), commutes, trips, alerts | Postgres | until the user deletes it |
| Rail/DLR/tram predictions: every snapshot in the last 2 min before arrival, one per lead-time group earlier (~15% of the feed) | Postgres | the last 3 days (`PAXEN_DB_KEEP_DAYS`) |
| Inferred and measured arrivals (with bounds + quality) | Postgres | the last 3 days |
| Every finished day of predictions, arrivals and station crowding, plus each day's training sample | R2 history store (Parquet) | kept |
| Raw TfL responses for per-stop polls | Postgres | payload dropped after 2 days |
| Raw TfL responses for whole-network rail polls (every 30 s) | R2 (gzip) | kept; set an R2 lifecycle rule if you want expiry |
| Buses | nowhere: shown live only | none |

## Buses: live only
Bus arrivals, nearby stops and bus legs of journeys come straight from TfL each time the app asks. Nothing about
buses is recorded, archived or trained on (`domain.UNRECORDED_MODES`). The bus history stored before
2 December 2026 (bus predictions and arrivals in the database; the whole-network bus polls and road disruptions in
the raw archive) is deleted by the 2-hourly run; its progress is in `app_secrets.bus_history`.

## If something goes wrong
- **TfL rejects the key:** the logs show `TfL rejected TFL_APP_KEY`, and Paxen falls back to key-less access
  (50 requests/min, enough for the API but tight for the worker). Fix the variable.
- **R2 unreachable:** recording continues, the logs show `archive write failed`, and `archived: False`.
- **Rebuild arrivals after an inference change:** run `python -m paxen.reinfer` as a one-off on the worker.

## Running the same layout locally

```bash
export DATABASE_URL=postgres://localhost/paxen PAXEN_PROVIDER=tfl TFL_APP_KEY=...
PAXEN_RUN_WORKERS=0 uvicorn paxen.main:app --port 8000                      # API
PAXEN_ARCHIVE_URL=file:///tmp/paxen-archive python -m paxen.worker          # worker
```
Tests against Postgres: `PAXEN_TEST_DATABASE_URL=postgresql://postgres@localhost/paxen pytest -q`

## Costs (rough)
Measured on live data (3 Nov 2026):
- **Postgres** (measured 9 Nov 2026): about 1.8M prediction rows a day (~0.55 GB) and 380k arrivals a day
  (~0.1 GB). Predictions from before yesterday are thinned to the sample the model evaluation reads (about 1 in 17, see
  docs/model-evaluation.md), so a day of history costs ~0.13 GB once it's old; the same days' arrivals that no kept
  prediction can pair with are then deleted too (`trim_arrivals`). The database keeps only the last 3 days
  (`PAXEN_DB_KEEP_DAYS`), about 1.5 GB of rows, so it fits Railway's 5 GB Hobby volume with room to spare. `/v1/health`
  shows the live size (`data.db_mb`). Postgres reuses the space of deleted rows (the 2-hourly run VACUUMs after each
  drop) and gives back empty pages at the end of a table, so the on-disk size stops growing and drifts down.
- **History store** (`backend/paxen/history.py`): each finished London day is written to R2 as compressed Parquet
  (`history/tfl/<table>/<day>.parquet`), read back and checked, before it may be thinned. About a tenth of its
  Postgres size, kept permanently. Days older than `PAXEN_DB_KEEP_DAYS` (default 3; 0 no longer means "keep them
  all") are dropped from the database once safely stored, after saving the day's training sample
  (`history/tfl/predictions_sample/<day>.parquet`: the thinned predictions the model reads). Training reads those days
  from the store, the most recent 60 (`PAXEN_TRAIN_MAX_DAYS`), and gets exactly the samples it got from the database
  (tests/test_storage_policy.py), so the small database costs no accuracy.
- **Disk safety switch** (`PAXEN_DB_PAUSE_MB`, default 4200 for the 5 GB Hobby volume; 0 turns it off). A full disk
  stops every write and can stop Postgres, so over this size the worker stops saving train data to the database
  and keeps everything else running. The raw responses still go to the R2 archive, so those hours can be rebuilt,
  and they are rebuilt automatically: every pause is logged (`app_secrets.recording_pauses`), a day that overlaps
  one is exported as partial, and the 2-hourly run rebuilds its measured Tube arrivals from the archive before
  the journey replay uses it.
  `/v1/health` shows `data.push.worker.recording_paused` and whether archive writes are succeeding
  (`data.push.worker.archive`). With a bigger volume, set it about 0.8 GB under the volume size.
- **Railway compute** (Hobby: $5/month covers the first $5 of usage). The database is the biggest user. To keep it
  small: training runs once a day (`PAXEN_TRAIN_INTERVAL`, seconds, default 86400), storage thinning every 2 hours
  (`PAXEN_THIN_INTERVAL`, default 7200), and Darwin matches trains from the recorder's memory rather than the database.
- **R2:** about 1 GB/day (rail), so about $0.45 a month for each month of history kept.
- Vercel's hobby tier covers the web app. The TfL API is free.
