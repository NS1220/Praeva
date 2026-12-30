# Deploying PRAEVA: backend on Render, frontend on Netlify

Render runs the Python backend (Netlify cannot run Python). Netlify serves the website files and forwards /api/* to Render.

## Render (backend)
Build command:  pip install -r requirements.txt
Start command:  gunicorn --chdir backend app:app --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT
Health check path: /healthz
Environment variables:
  PRODUCTION=1
  APP_SECRET=<run: python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())">
  GEMINI_API_KEY=<your key>
  GEMINI_MODEL=gemini-3.5-flash
Optional (paid plan with a Disk mounted at /var/data):  DB_PATH=/var/data/medai.db

## Netlify (frontend)
1. Edit frontend/_redirects: put your Render address in place of REPLACE-WITH-YOUR-RENDER-ADDRESS.onrender.com
2. Drag the frontend folder onto https://app.netlify.com/drop

## Known limits
- Render free instances sleep after ~15 min idle (first request takes up to a minute) and have NO persistent disk: accounts/saved results are lost on restart or redeploy.
- Netlify's proxy gives up on requests that take longer than about 26 seconds.
- Never upload .env, venv or *.db to GitHub. Keep APP_SECRET safe: losing it makes stored data unreadable.
