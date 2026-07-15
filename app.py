import os
import base64
import json
import sqlite3
from datetime import datetime

import requests
from flask import Flask, render_template, request, redirect, url_for
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
DB_NAME = "scans.db"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.5-flash:generateContent"
)


# ---------- DATABASE ----------
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_name TEXT,
            veg_status TEXT,
            serving_description TEXT,
            calories REAL,
            protein REAL,
            fat REAL,
            carbs REAL,
            sugar REAL,
            fiber REAL,
            sodium REAL,
            weight_category TEXT,
            healthy_status TEXT,
            scanned_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def to_num(value):
    """Safely convert a value (possibly string/None) to a float."""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


# ---------- IDENTIFY FOOD + GET NUTRITION IN ONE STEP (Gemini Vision, free, no card) ----------
def analyze_food_image(image_path):
    """
    Sends the photo to Gemini, which both identifies the food AND estimates
    its nutrition (Gemini has broad general nutrition knowledge, including
    for regional/Indian dishes that plain nutrition-lookup APIs often get
    wrong or return zero values for, e.g. paneer, samosa, biryani).
    """
    with open(image_path, "rb") as f:
        image_data = base64.standard_b64encode(f.read()).decode("utf-8")

    ext = image_path.rsplit(".", 1)[1].lower()
    mime_type = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"

    prompt = (
        "You are a nutrition expert. Identify the food item in this image and "
        "estimate its nutrition for ONE typical serving/plate as commonly eaten "
        "(be as accurate as possible using real-world nutrition knowledge, "
        "including for regional and Indian dishes like paneer, samosa, biryani, dal, etc). "
        "Reply with ONLY a JSON object, no other text, no markdown fences, "
        "in this exact format:\n"
        '{"food_name": "<simple common food name>", '
        '"veg_status": "Veg" or "Non-Veg", '
        '"serving_description": "<e.g. 1 plate (~250g)>", '
        '"calories": <number, kcal for the serving>, '
        '"protein_g": <number>, '
        '"fat_g": <number>, '
        '"carbs_g": <number>, '
        '"sugar_g": <number>, '
        '"fiber_g": <number>, '
        '"sodium_mg": <number>}'
    )

    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime_type, "data": image_data}},
                ]
            }
        ]
    }

    response = requests.post(
        GEMINI_URL,
        params={"key": GEMINI_API_KEY},
        json=body,
        timeout=30,
    )

    if response.status_code != 200:
        raise Exception(
            f"Gemini API error ({response.status_code}): {response.text}. "
            f"Check that GEMINI_API_KEY in your .env file is correct."
        )

    data = response.json()

    try:
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError):
        raise Exception(
            "Gemini didn't return a usable response for this image "
            "(it may have been blocked or the image is unclear). Try a different photo."
        )

    raw_text = raw_text.replace("```json", "").replace("```", "").strip()

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        raise Exception(f"Couldn't parse Gemini's response as JSON: {raw_text[:200]}")

    return {
        "food_name": str(parsed.get("food_name", "Unknown food")).strip(),
        "veg_status": parsed.get("veg_status", "Veg"),
        "serving_description": parsed.get("serving_description", "1 serving"),
        "calories": to_num(parsed.get("calories")),
        "protein_g": to_num(parsed.get("protein_g")),
        "fat_g": to_num(parsed.get("fat_g")),
        "carbs_g": to_num(parsed.get("carbs_g")),
        "sugar_g": to_num(parsed.get("sugar_g")),
        "fiber_g": to_num(parsed.get("fiber_g")),
        "sodium_mg": to_num(parsed.get("sodium_mg")),
    }


# ---------- CLASSIFY (light/medium/heavy, healthy or not) ----------
def classify_weight_category(calories):
    if calories < 200:
        return "Light"
    elif calories < 450:
        return "Medium"
    else:
        return "Heavy"


def classify_healthy(calories, protein, fat, sugar):
    """Simple general-purpose heuristic — not medical advice."""
    score = 0

    if calories > 500:
        score -= 2
    elif calories > 350:
        score -= 1
    elif calories < 200:
        score += 1

    if fat > 20:
        score -= 1
    elif fat < 10:
        score += 1

    if sugar > 15:
        score -= 1
    elif sugar < 5:
        score += 1

    if protein > 10:
        score += 1

    if score >= 2:
        return "Healthy"
    elif score >= 0:
        return "Moderate — okay in controlled portions"
    else:
        return "Not Healthy — consume occasionally"


# ---------- ROUTES ----------
@app.route("/")
def index():
    conn = get_db_connection()
    history = conn.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 10").fetchall()
    conn.close()
    return render_template("index.html", history=history)


@app.route("/scan", methods=["POST"])
def scan():
    if "photo" not in request.files:
        return redirect(url_for("index"))

    file = request.files["photo"]
    if file.filename == "" or not allowed_file(file.filename):
        return render_template(
            "index.html",
            error="Please choose or capture a valid image file (jpg/png/webp).",
            history=[],
        )

    filepath = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
    file.save(filepath)

    try:
        info = analyze_food_image(filepath)

        weight_category = classify_weight_category(info["calories"])
        healthy_status = classify_healthy(
            info["calories"], info["protein_g"], info["fat_g"], info["sugar_g"]
        )

        result = {
            "food_name": info["food_name"].title(),
            "veg_status": info["veg_status"],
            "serving_description": info["serving_description"],
            "calories": round(info["calories"], 1),
            "protein": round(info["protein_g"], 1),
            "fat": round(info["fat_g"], 1),
            "carbs": round(info["carbs_g"], 1),
            "sugar": round(info["sugar_g"], 1),
            "fiber": round(info["fiber_g"], 1),
            "sodium": round(info["sodium_mg"], 1),
            "weight_category": weight_category,
            "healthy_status": healthy_status,
        }

        conn = get_db_connection()
        conn.execute("""
            INSERT INTO scans (food_name, veg_status, serving_description, calories, protein, fat,
                                carbs, sugar, fiber, sodium, weight_category, healthy_status, scanned_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            result["food_name"], result["veg_status"], result["serving_description"],
            result["calories"], result["protein"], result["fat"], result["carbs"],
            result["sugar"], result["fiber"], result["sodium"],
            result["weight_category"], result["healthy_status"],
            datetime.now().strftime("%Y-%m-%d %H:%M")
        ))
        conn.commit()
        conn.close()

        return render_template("result.html", result=result)

    except Exception as e:
        return render_template("index.html", error=f"Something went wrong: {str(e)}", history=[])

    finally:
        if os.path.exists(filepath):
            os.remove(filepath)


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
else:
    init_db()
