# 🎯 Hyper-Specific Deal Sniper

A robust, lightweight Python automation script that monitors listing sites (like eBay) for specific deals, filters results by keywords and price boundaries, tracks seen items to prevent duplication, and sends instant rich notifications to your Discord or Telegram.

---

## 🛠️ Features
*   **TLS Handshake Emulation (`curl-cffi`)**: Mimics Chrome browser signatures to prevent WAFs and bot blockers (like Akamai) from rejecting requests.
*   **State Persistence**: Tracks previously processed deal links in a local `seen_items.txt` file to guarantee no duplicate notifications.
*   **Flexible Filtering**: Supports both inclusive keywords (must match all) and exclusive keywords (must not match any), as well as price ceiling filters.
*   **Rich Integrations**: Dispatches rich embedded card notifications to Discord Webhooks and Telegram bots.
*   **Custom Selectors**: Configurable CSS selectors directly in the `.env` settings to support other e-commerce or listing websites easily.

---

## 📂 Project Structure
*   `sniper.py` — The core logic, including config loader, scraper parser, persistence manager, and notification dispatcher.
*   `requirements.txt` — Python libraries needed (`requests`, `beautifulsoup4`, `python-dotenv`, `schedule`, `curl-cffi`).
*   `.env` — Local configuration containing search URLs, keywords, and private API credentials (never committed to Git).
*   `.env.example` — Template environment file to distribute the config structure safely.

---

## 🚀 How to Set Up & Run the Bot

### 1. Installation
Ensure Python 3.8+ is installed on your computer. Open your terminal or command prompt inside the project folder and run:
```bash
pip install -r requirements.txt
```

### 2. Configure Environment Settings
Create a file named `.env` in the root of the project (if it doesn't exist already) and configure your variables:
```env
# URL to scrape (Make sure you sort listings by "Newly Listed" on the target site)
TARGET_URL=https://www.ebay.com/sch/i.html?_nkw=fender+stratocaster&_sop=10

# Scraping frequency in minutes
SCRAPE_INTERVAL_MINUTES=30

# Filtering Rules
TARGET_KEYWORDS=Fender Stratocaster
EXCLUSION_KEYWORDS=case,bag,knob,pickguard,t-shirt,poster,mim,neck
MAX_PRICE=850.00

# Integrations (Add your credentials here)
DISCORD_WEBHOOK_URL=your_webhook_url_here
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

### 3. Run the Bot
To launch the automation loop:
```bash
python sniper.py
```
Upon launching, it executes an immediate check, alerts your Discord/Telegram if matches are found, and then sleeps. It repeats this cycle automatically at your configured scrape interval.

---

## ⏹️ How to Turn Off the Bot

Depending on how you ran it, here is how you turn it off:

1.  **If running in a terminal / Command Prompt (Standard):**
    Click on the terminal window and press **`Ctrl + C`** on your keyboard. This will interrupt the loop execution and safely shut down the bot.
2.  **If running in the background:**
    Close the terminal window or command prompt application where the bot is running. This will terminate the Python process instantly.

---

## 🔐 Security Reminder (Protecting API Keys)
Private credentials such as `DISCORD_WEBHOOK_URL` or `TELEGRAM_BOT_TOKEN` must **never** be checked into version control (like Git or GitHub). 
*   We use a `.gitignore` file containing `.env` to prevent Git from uploading your private credentials.
*   Keep your active credentials inside `.env` on your local machine only.
