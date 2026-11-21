# ID check service (version 1.0.0)

A small Python web service that checks ID photos for Stay Ease. Backend (Node.js) calls it over HTTPS.
**You deploy this. Backend gets the Node kit instead.**

## What it needs
- A host that can run a Docker container (Tesseract OCR is installed by the Dockerfile).
- One secret: the environment variable `IDCHECK_API_KEY` (a long random string). The service will not start without it.
- About 512 MB of memory is a sensible minimum for OCR. Check your host's plan limits.

## Try it on your own computer first
```
python -m venv venv
venv\Scripts\Activate.ps1                  (Windows PowerShell; Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
set IDCHECK_API_KEY=test123                (Windows cmd; PowerShell: $env:IDCHECK_API_KEY="test123"; Mac/Linux: export IDCHECK_API_KEY=test123)
python -m uvicorn service_main:app --port 8001
```
In a second terminal:  `python smoke_test.py http://localhost:8001 test123`
You should see 10 PASS lines and `10 passed, 0 failed`.

## Deploy it on Render (free plan)
You need a free Render account (render.com) and a GitHub account. Render may ask for a card at sign-up; check their page.
1. Put the **contents** of this folder in a new **private** GitHub repository. The `Dockerfile` must be at the top level of the repository, not inside a sub-folder.
2. In Render click **New +**, then **Web Service**, connect your GitHub account, and pick the repository.
3. Settings: **Name** `stayease-idcheck-yourname` (this becomes your address and must be unique), **Language** `Docker`, **Region** the closest to Backend's server, **Instance Type** `Free`.
4. Under **Environment Variables** add `IDCHECK_API_KEY`. Make a value with: `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep it secret.
5. Under **Advanced** set **Health Check Path** to `/health`.
6. Click **Create Web Service**. The first build takes several minutes (it installs Tesseract and the packages). Watch the logs until the service is live.
7. Open `https://YOUR-NAME.onrender.com/health` in a browser. It should show `{"status":"ok"}`.
8. Test it: `python smoke_test.py https://YOUR-NAME.onrender.com YOUR_KEY`  (the first call can take up to a minute)
9. Send Backend the address, and the key in a separate private message.

To update later: push the new files to the repository. Render redeploys by itself if auto-deploy is on. Backend changes nothing.

## Things to know about the free plan (check Render's current terms; they can change)
- A free service **spins down after 15 minutes without traffic**, and waking it takes **up to about a minute**. Wake it before a demo by opening `/health`.
- Reported free limits are 512 MB of memory and a small share of one CPU (about 0.1). This version is tuned for that: on my test computer one ID needs about 0.2 seconds of CPU, which would be roughly 2 seconds on such a share. Measure it on Render with `smoke_test.py`.
- Render gives 750 free hours per month per account, enough to keep one service running all month.
- Render may restart a free service at any time. The checker keeps no files, so nothing is lost.
- Use the HTTPS address only. The key travels in the `x-api-key` header.
- The photo is never stored. Logs hold only: processing time, result, ID type and failure reason.
- Version 1.0.0. Questions: AI/ML team: Chinwe - ottahmelisa642@gmail.com
