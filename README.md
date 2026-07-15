# 🍽️ Food Scanner — AI Nutrition Analyzer

Open your camera, point it at any food (samosa, paneer, biryani, salad, etc.),
and get an instant, accurate nutrition breakdown: calories, protein, fat,
carbs, sugar, fiber, sodium, veg/non-veg tag, portion-weight category
(Light/Medium/Heavy), and a healthy-or-not verdict.

## How it works (pipeline)

```
[Camera capture or photo upload] → [Gemini AI Vision identifies the food AND
estimates its nutrition] → [App classifies: Light/Medium/Heavy + Healthy/Not]
→ [Result shown + saved to history]
```

## Features
- **Live camera scan** — opens your device camera and captures the food photo
  directly (no need to take a photo separately and upload it); a manual
  file-upload option is also available as a fallback
- AI identifies the food from the photo
- Accurate nutrition breakdown per typical serving, powered by Gemini's own
  nutrition knowledge (more reliable than generic nutrition-lookup APIs,
  especially for regional/Indian dishes)
- Veg / Non-Veg tag, Light/Medium/Heavy portion-size tag, Healthy/Not verdict
- Scan history saved locally in SQLite

## Project Structure

| Requirement | What we used | Where |
|---|---|---|
| Frontend | HTML + CSS + JS (camera capture) | `templates/`, `static/style.css` |
| Backend | Python (Flask) + Gemini AI Vision | `app.py` |
| Database | SQLite (scan history) | `scans.db` (auto-created) |
| Deployment | Render.com | steps below |

## ⚠️ You need 1 free API key before this works — 100% free, no credit card

### Gemini API key (does BOTH food recognition AND nutrition estimation)
1. Go to https://aistudio.google.com
2. Sign in with any Google account
3. Click **"Get API key"** (left sidebar) → **"Create API key"**
4. Copy the key
5. Free tier: ~1,500 requests/day — no credit card ever needed

Note: an earlier version of this project used a separate nutrition-lookup
API. It was dropped because it's a text-parsing tool, not a real food
database, and gave wrong/zero values for many dishes (especially Indian food
like paneer). Gemini's own nutrition knowledge is far more reliable — and
it's one less key to manage.

### Set up your key locally
```bash
cp .env.example .env
```
Open `.env` and paste your key in:
```
GEMINI_API_KEY=your_actual_key_here
```

## How to run locally

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.
- Click **"Open Camera"** → allow camera access → point at food → tap
  **"Capture & Scan"**. It scans automatically.
- Or use the file picker below to upload an existing photo instead.

Note: browsers only allow camera access on `localhost` or over HTTPS — this
works fine for local testing and after deploying to Render (Render serves
over HTTPS by default).

## How to deploy (free) on Render.com

1. Push this project to a GitHub repo (⚠️ do NOT commit your real `.env` file
   — it's already excluded via `.gitignore`)
2. On Render: **New +** → **Web Service** → connect your repo
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `gunicorn app:app`
5. Under **Environment**, add: `GEMINI_API_KEY`
6. Deploy — you'll get a live HTTPS link like `https://your-app.onrender.com`,
   which you can open on your phone to demo the live camera scan

## How to explain it in your presentation

- **Frontend** = the camera-capture page and result page (HTML/CSS/JS) the
  user sees; JavaScript's `getUserMedia` API opens the device camera directly
  in the browser
- **Backend** = `app.py` — receives the captured/uploaded photo, sends it to
  Google Gemini AI which both *identifies* the food and *estimates* its
  nutrition in one step
- **Database** = SQLite `scans.db`, stores every scan so there's a history
- **Deployment** = live Render link, so anyone can scan food from their phone
- **AI part** = this is what makes it "accurate": instead of a keyword-based
  nutrition lookup, Gemini's vision model reads the actual photo and applies
  real nutrition knowledge — including for regional dishes a plain database
  API often gets wrong

## Notes on accuracy

- Works best with clear, well-lit, single-dish photos
- Nutrition values are AI-estimated per typical serving; actual values vary
  by portion size and recipe
- The "Healthy/Not Healthy" verdict is a simple rule-of-thumb (based on
  calories, fat, sugar, protein) meant for a class project — not medical advice
