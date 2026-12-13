# BOS — from this folder to a live link

This package is complete: every feature, the redesigned screens, the tests and the Google Cloud scripts.
You do **not** run any database migration yourself. When the app starts on Cloud Run it sets up and updates its
own database (`backend/start.sh`, `RUN_MIGRATIONS=1`).

Everything below runs in **Google Cloud Shell**, in your browser. You install nothing on your laptop.

Time: about 25 minutes, of which 10 is waiting for the database to be created.

---

## 0. What you need before you start

| You need | Where |
|---|---|
| A Google Cloud project with billing switched on | console.cloud.google.com → project picker. Note its **Project ID** (not the name). |
| A GitHub account | github.com |
| A GitHub personal access token (for `git push` from Cloud Shell) | github.com → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate, tick **repo**. Copy it once, keep it private. Never paste it into a chat. |
| This file: `bos-final.zip` | Saved on your laptop |

---

## 1. Create the new GitHub repository (2 minutes)

1. github.com → **New repository**.
2. Name: `bos-final` (or any name). Private or public, as you like.
3. **Do not** add a README, .gitignore or licence. The repository must be empty.
4. Create it. Keep the page open: you need the URL, `https://github.com/<your-user>/bos-final.git`.

---

## 2. Open Cloud Shell and bring the package in (3 minutes)

1. Open https://shell.cloud.google.com and sign in with the Google account that owns the project.
2. In the Cloud Shell window: **⋮ (More) → Upload** → choose `bos-final.zip`.
3. Unpack it into a new folder:

```bash
cd ~
rm -rf bos-final                 # only if an old copy exists from a previous try
unzip -q bos-final.zip -d ~      # creates ~/bos-final
cd ~/bos-final
ls                               # you should see: backend  infra  mobile  shared  START_HERE.md ...
```

---

## 3. Put it in the new repository (2 minutes)

```bash
cd ~/bos-final
git init -b main
git config user.name  "Your Name"
git config user.email "you@example.com"
git add -A
git commit -m "BOS finale build"
git remote add origin https://github.com/<your-user>/bos-final.git
git push -u origin main
```

When asked: **Username** = your GitHub username. **Password** = the personal access token, not your GitHub
password. Nothing shows while you paste it. That is normal.

Check: refresh the GitHub page and your files are there. `.env` files and keys are never in this package, and
`.gitignore` keeps them out if you add them later.

---

## 4. Tell the scripts which Google Cloud project to use (1 minute)

```bash
cd ~/bos-final
printf 'export PROJECT_ID=%s\nexport GITHUB_REPO=%s\n' YOUR-PROJECT-ID your-user/bos-final > infra/gcp/env.local.sh
source infra/gcp/env.sh
gcloud config set project "$PROJECT_ID"
echo "$PROJECT_ID  $REGION  $SERVICE"     # expect: your project id, asia-south1, bos-api
```

`env.local.sh` stays on Cloud Shell only; git ignores it.

---

## 5. Create the cloud pieces and go live (about 20 minutes)

Run these one at a time, from `~/bos-final`. Each one is safe to run again if it stops halfway.

```bash
bash infra/gcp/01_bootstrap.sh   # turns on the Google APIs, image registry, two service accounts   (~2 min)
bash infra/gcp/02_cloudsql.sh    # creates the Postgres database and stores its password safely   (~5-10 min)
bash infra/gcp/03_secrets.sh     # creates the app's signing keys; asks for 5 optional keys       (~1 min)
bash infra/gcp/04_deploy.sh      # builds the app and deploys it; prints the live link             (~5-8 min)
```

For `03_secrets.sh`: it asks for five optional keys one by one (ANTHROPIC, SARVAM, TWOFACTOR, GSP key, GSP
secret). **Press Enter five times to skip them all.** BOS works fully without them: the rules engine
understands sentences, the browser does the speech, sign-in shows its code on screen, and GST runs in practice
mode.

At the end, `04_deploy.sh` prints:

```
BOS is live:   https://bos-api-xxxxxxxx-el.a.run.app/app
Health:        {"ok":true,"database":true,...}
```

**That first line is your app's link.** Open it on your phone. Tap **Explore the demo**. On Home, tap
**All demos** at the bottom: the three **Guided stories** are at the top (a kirana store, a construction company,
a manufacturing plant). Each one opens its own sample business and walks through it step by step.

The first start takes about 30 seconds longer, because the app creates its tables. That is automatic.

---

## 5b. Already deployed this morning's package? Update instead (about 8 minutes)

You do not create anything again. Replace the code, push, run only `04_deploy.sh`. The new floor tables are added
by the app itself when the new version starts.

```bash
cd ~
mv bos-final bos-final-old                 # keep the old copy; it has your env.local.sh and .git
unzip -q bos-final.zip -d ~                # the new package -> ~/bos-final
cp bos-final-old/infra/gcp/env.local.sh bos-final/infra/gcp/
cp -r bos-final-old/.git bos-final/        # same repository history
cd ~/bos-final
git add -A && git commit -m "Machine floor, guided stories" && git push
source infra/gcp/env.sh && bash infra/gcp/04_deploy.sh
```

The link stays the same. Sample businesses that guests open after this update include **Kaveri Industries**, the
factory with the machine floor.

---

## 6. When you change the code later

```bash
cd ~/bos-final
git add -A && git commit -m "what changed" && git push
source infra/gcp/env.sh && bash infra/gcp/04_deploy.sh      # same link, new version, about 5 minutes
```

---

## 7. If something stops you

| What you see | What it means | Do this |
|---|---|---|
| `Set PROJECT_ID first` | Step 4 was skipped or the ID is wrong | Redo step 4 with the **Project ID** from the console |
| `Billing account ... not found` / `FAILED_PRECONDITION` on 01 | Billing is off for the project | Console → Billing → link a billing account, then rerun 01 |
| `PERMISSION_DENIED` on 01 | Your account is not Owner/Editor of the project | Use the project's owner account, or ask them to make you Owner |
| `already exists` messages | You ran a step before | Fine. The scripts skip what exists |
| 02 seems stuck | Cloud SQL takes 5–10 minutes to create | Wait. Do not press Ctrl+C |
| 04 fails at `gcloud builds submit` with a permission error | A new project's build account needs a minute after 01 | Wait 2 minutes, rerun `bash infra/gcp/04_deploy.sh` |
| The link opens but says `Service Unavailable` | The first start is creating tables | Wait 60 seconds and reload |
| `git push` says authentication failed | A password was used instead of the token | Push again and paste the **token** as the password |
| `unzip: cannot find` | The upload went to a different folder | `ls ~` to find `bos-final.zip`, then rerun step 2 |
| Mic does nothing on the phone | The browser needs mic permission, and HTTPS (Cloud Run is HTTPS) | Allow the microphone when the browser asks; on Android Chrome, site settings → Microphone → Allow |

Logs, if you need them: `gcloud run services logs read bos-api --region asia-south1 --limit 50`

---

## 8. After the hackathon: stop the costs

```bash
cd ~/bos-final && source infra/gcp/env.sh && bash infra/gcp/99_teardown.sh
```

This removes the Cloud Run service, the database, the images and the secrets, so nothing keeps billing.

---

## What is in this package

| Folder | What |
|---|---|
| `backend/` | The API (FastAPI), the agents, the database models and migrations, and the web app in `backend/app/web/` |
| `backend/Dockerfile`, `backend/start.sh` | The container Cloud Run runs. `start.sh` updates the database, then starts the app |
| `infra/gcp/` | The deploy scripts used above |
| `shared/` | The interface text in eight languages |
| `mobile/` | The Flutter shell (optional; the web link is the app) |
| `scan/` | The checking harnesses (off-script, voice lab, interaction crawl) |
| `sprint/` | The two tested build kits from the guide, Chapter 13 |
