import hashlib
import math
import random
import sqlite3
import string
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from scraper import fetch_latest_fares

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "airfare.db"
FRONTEND_DIR = BASE_DIR.parent / "frontend"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user'
        );
        CREATE TABLE IF NOT EXISTS fares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            route TEXT, origin TEXT, destination TEXT,
            airline TEXT, flight_no TEXT, source TEXT,
            window TEXT, base_fare INTEGER, taxes INTEGER,
            total_fare INTEGER, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pnr TEXT UNIQUE,
            user_email TEXT,
            passenger_name TEXT,
            route TEXT, airline TEXT, flight_no TEXT, window TEXT,
            base_total INTEGER, offer_code TEXT, discount INTEGER,
            final_paid INTEGER, payment_method TEXT,
            status TEXT DEFAULT 'CONFIRMED',
            booked_at TEXT
        );
    """)
    # Seed default MoSPI Admin & Demo User accounts
    cur.execute(
        "INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("MoSPI Analyst", "admin@mospi.gov.in", hash_pw("admin123"), "admin"),
    )
    cur.execute(
        "INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Demo Traveler", "user@demo.com", hash_pw("user123"), "user"),
    )
    conn.commit()
    conn.close()

def run_scheduled_scrape():
    fares = fetch_latest_fares()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM fares")
    cur.executemany("""
        INSERT INTO fares (route, origin, destination, airline, flight_no, source, window, base_fare, taxes, total_fare, updated_at)
        VALUES (:route, :origin, :destination, :airline, :flight_no, :source, :window, :base_fare, :taxes, :total_fare, :updated_at)
    """, fares)
    conn.commit()
    conn.close()
    print(f"[AUTO-SCRAPER] Updated {len(fares)} fares at {datetime.now().strftime('%H:%M:%S')}")

scheduler = BackgroundScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    run_scheduled_scrape()
    # Automatically updates prices every 60 seconds
    scheduler.add_job(run_scheduled_scrape, "interval", seconds=60)
    scheduler.start()
    yield
    scheduler.shutdown()

app = FastAPI(title="SIH26056 Airfare CPI & Booking API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- MODELS ---
class RegisterReq(BaseModel):
    name: str
    email: str
    password: str

class LoginReq(BaseModel):
    email: str
    password: str

class BookingReq(BaseModel):
    user_email: str
    passenger_name: str
    fare_id: int
    offer_code: str = "NONE"
    payment_method: str

OFFERS = {
    "NONE": 0,
    "HDFCFLY": 750,
    "SBICARD12": 600,
    "UPIZERO": 350,
    "RUPAY500": 500,
}

# --- AUTH ENDPOINTS ---
@app.post("/api/register")
def register(req: RegisterReq):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'user')",
            (req.name, req.email.lower(), hash_pw(req.password)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Email already registered")
    finally:
        conn.close()
    return {"message": "Account created", "email": req.email.lower(), "name": req.name, "role": "user"}

@app.post("/api/login")
def login(req: LoginReq):
    conn = get_db()
    user = conn.execute(
        "SELECT name, email, role FROM users WHERE email=? AND password_hash=?",
        (req.email.lower(), hash_pw(req.password)),
    ).fetchone()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return dict(user)

# --- LIVE FARES & SCRAPER ---
@app.get("/api/fares")
def get_fares(route: str = "ALL", window: str = "ALL"):
    conn = get_db()
    query = "SELECT * FROM fares WHERE 1=1"
    params = []
    if route != "ALL":
        query += " AND route=?"
        params.append(route)
    if window != "ALL":
        query += " AND window=?"
        params.append(window)
    rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return {"count": len(rows), "fares": rows}

@app.post("/api/scrape-now")
def trigger_scrape():
    run_scheduled_scrape()
    return {"status": "success", "message": "Live prices refreshed across all routes."}

# --- BOOKING & PAYMENT ---
@app.post("/api/book")
def create_booking(req: BookingReq):
    conn = get_db()
    fare = conn.execute("SELECT * FROM fares WHERE id=?", (req.fare_id,)).fetchone()
    if not fare:
        conn.close()
        raise HTTPException(status_code=404, detail="Selected fare expired. Please refresh.")
    discount = OFFERS.get(req.offer_code.upper(), 0)
    final_paid = max(1000, fare["total_fare"] - discount)
    pnr = "IN" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn.execute("""
        INSERT INTO bookings (pnr, user_email, passenger_name, route, airline, flight_no, window,
                              base_total, offer_code, discount, final_paid, payment_method, booked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pnr, req.user_email, req.passenger_name, fare["route"], fare["airline"],
        fare["flight_no"], fare["window"], fare["total_fare"], req.offer_code.upper(),
        discount, final_paid, req.payment_method, now
    ))
    conn.commit()
    conn.close()
    return {"status": "CONFIRMED", "pnr": pnr, "final_paid": final_paid, "discount": discount}

@app.get("/api/bookings")
def list_bookings(email: str = "ALL"):
    conn = get_db()
    if email == "ALL":
        rows = conn.execute("SELECT * FROM bookings ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute("SELECT * FROM bookings WHERE user_email=? ORDER BY id DESC", (email,)).fetchall()
    conn.close()
    return {"bookings": [dict(r) for r in rows]}

# --- MOSPI CPI INDEX & CSV EXPORT ---
@app.get("/api/cpi-summary")
def cpi_summary():
    conn = get_db()
    fares = [dict(r) for r in conn.execute("SELECT * FROM fares").fetchall()]
    conn.close()
    if not fares:
        return {"jevons_index": 100.0, "avg_fare": 0}
    # Jevons Geometric Mean Index (Base = ₹5,200 = 100.0)
    ratios = [f["total_fare"] / 5200.0 for f in fares]
    jevons = round(math.exp(sum(math.log(r) for r in ratios) / len(ratios)) * 100, 2)
    avg_fare = int(sum(f["total_fare"] for f in fares) / len(fares))
    return {
        "jevons_index": jevons,
        "avg_fare": avg_fare,
        "total_quotes": len(fares),
        "last_updated": fares[0]["updated_at"],
    }

@app.get("/api/export-csv")
def export_csv():
    conn = get_db()
    rows = conn.execute("SELECT route,airline,flight_no,source,window,base_fare,taxes,total_fare,updated_at FROM fares").fetchall()
    conn.close()
    lines = ["route,airline,flight_no,source,window,base_fare,taxes,total_fare,updated_at"]
    for r in rows:
        lines.append(",".join(str(x) for x in r))
    return Response(content="\n".join(lines), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=mospi_airfare_cpi.csv"})

# Serve Frontend HTML Pages automatically on http://localhost:8000
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")