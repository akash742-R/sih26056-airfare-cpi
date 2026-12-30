import random
from datetime import datetime

ROUTES = [
    ("DEL-BOM", "Delhi", "Mumbai", "IndiGo", "6E-2045", "MakeMyTrip", 5200),
    ("DEL-BOM", "Delhi", "Mumbai", "Air India", "AI-865", "Airline Direct", 5950),
    ("BLR-DEL", "Bengaluru", "Delhi", "Akasa Air", "QP-1350", "Cleartrip", 5600),
    ("MAA-BOM", "Chennai", "Mumbai", "IndiGo", "6E-5312", "Ixigo", 4450),
    ("CJB-MAA", "Coimbatore", "Chennai", "IndiGo", "6E-712", "EaseMyTrip", 3400),
    ("HYD-BLR", "Hyderabad", "Bengaluru", "Air India Express", "IX-912", "Goibibo", 3150),
]

WINDOWS = ["T+1", "T+7", "T+15", "T+30", "T+45"]
WINDOW_MULT = {"T+1": 1.38, "T+7": 1.12, "T+15": 1.00, "T+30": 0.88, "T+45": 0.82}

def fetch_latest_fares():
    """
    Generates/fetches updated fares across routes and advance-purchase windows.
    Replace the loop body with `scrape_live_portal()` when targeting live OTA selectors.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    records = []
    for route, origin, dest, airline, flight_no, source, base in ROUTES:
        for win in WINDOWS:
            fluctuation = random.uniform(-0.04, 0.05)
            base_fare = int(base * WINDOW_MULT[win] * (1 + fluctuation))
            taxes = int(base_fare * 0.14) + 380  # UDF + GST + PSF
            total = base_fare + taxes
            records.append({
                "route": route,
                "origin": origin,
                "destination": dest,
                "airline": airline,
                "flight_no": flight_no,
                "source": source,
                "window": win,
                "base_fare": base_fare,
                "taxes": taxes,
                "total_fare": total,
                "updated_at": now,
            })
    return records


# --- REAL WEBSITE SCRAPER TEMPLATE (PLAYWRIGHT) ---
# Run `playwright install chromium` in terminal to activate live scraping.
async def scrape_live_portal(url: str, price_selector: str):
    """Ethically fetches a live rendered DOM price from a target portal."""
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(user_agent="MoSPI-SIH26056-AcademicBot/1.0")
        await page.goto(url, wait_until="networkidle", timeout=30000)
        raw_price = await page.locator(price_selector).first.inner_text()
        await browser.close()
        return int("".join(filter(str.isdigit, raw_price)))