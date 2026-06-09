#!/usr/bin/env python3
"""
Hyper-Specific Deal Sniper
Author: Senior Python Automation Engineer
Description: Scrapes a search URL, parses listings using configurable CSS selectors,
             applies precise keyword/exclusion/price filtering, persists seen listing state,
             and sends rich alerts to Discord or Telegram.
"""

import os
import re
import sys
import time
import logging
from typing import Set, List, Dict, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import schedule

# Attempt to load curl-cffi for advanced TLS fingerprint emulation (bypasses blocks)
try:
    from curl_cffi import requests as curl_requests
    CURL_CFFI_AVAILABLE = True
except ImportError:
    CURL_CFFI_AVAILABLE = False

# --- Logging Setup ---
# Configure standard logging to output to both console and a file named sniper.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("sniper.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("DealSniper")


class Config:
    """Loads and validates configuration from environment variables."""
    def __init__(self):
        # Load environment variables from .env file
        load_dotenv()

        self.target_url: str = os.getenv("TARGET_URL", "").strip()
        self.scrape_interval: int = int(os.getenv("SCRAPE_INTERVAL_MINUTES", "30"))
        
        # Keyword filtering lists (comma-separated lists cleaned into lists of lowercased strings)
        target_kw_str = os.getenv("TARGET_KEYWORDS", "")
        self.target_keywords: List[str] = [
            kw.strip().lower() for kw in target_kw_str.split(",") if kw.strip()
        ]
        
        exclusion_kw_str = os.getenv("EXCLUSION_KEYWORDS", "")
        self.exclusion_keywords: List[str] = [
            kw.strip().lower() for kw in exclusion_kw_str.split(",") if kw.strip()
        ]

        # Max price constraint
        max_price_str = os.getenv("MAX_PRICE", "").strip()
        self.max_price: Optional[float] = float(max_price_str) if max_price_str else None
        self.price_currency_symbol: str = os.getenv("PRICE_CURRENCY_SYMBOL", "$")

        # Persistence file
        self.seen_items_file: str = os.getenv("SEEN_ITEMS_FILE", "seen_items.txt").strip()

        # Notification endpoints
        self.discord_webhook_url: str = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
        self.telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "").strip()

        # HTML/CSS Selectors
        self.selector_item: str = os.getenv("HTML_ITEM_SELECTOR", ".s-item").strip()
        self.selector_title: str = os.getenv("HTML_TITLE_SELECTOR", ".s-item__title").strip()
        self.selector_price: str = os.getenv("HTML_PRICE_SELECTOR", ".s-item__price").strip()
        self.selector_link: str = os.getenv("HTML_LINK_SELECTOR", ".s-item__link").strip()

    def validate(self):
        """Validates that critical configurations are present."""
        if not self.target_url:
            logger.critical("TARGET_URL is not set in the environment or .env file.")
            sys.exit(1)
        
        # Simple validation of URL structure
        parsed = urlparse(self.target_url)
        if not parsed.scheme or not parsed.netloc:
            logger.critical(f"TARGET_URL is not a valid URL: {self.target_url}")
            sys.exit(1)

        logger.info("Configuration validated successfully.")
        logger.info(f"Target URL: {self.target_url}")
        logger.info(f"Interval: {self.scrape_interval} minute(s)")
        logger.info(f"Keywords: {self.target_keywords}")
        logger.info(f"Exclusions: {self.exclusion_keywords}")
        logger.info(f"Max Price: {self.price_currency_symbol}{self.max_price if self.max_price else 'No limit'}")


class StateTracker:
    """Manages the persistence of listing URLs to prevent duplicate alerts."""
    def __init__(self, filename: str):
        self.filename = filename
        self.seen_urls: Set[str] = self._load_seen_urls()

    def _load_seen_urls(self) -> Set[str]:
        """Loads seen URLs from the persistent text file."""
        if not os.path.exists(self.filename):
            logger.info(f"State file {self.filename} does not exist. A new one will be created.")
            return set()
        
        try:
            with open(self.filename, "r", encoding="utf-8") as f:
                # Read non-empty lines
                urls = {line.strip() for line in f if line.strip()}
                logger.info(f"Loaded {len(urls)} seen listings from state file.")
                return urls
        except Exception as e:
            logger.error(f"Error loading state file {self.filename}: {e}. Starting with an empty set.")
            return set()

    def is_new(self, url: str) -> bool:
        """Checks if a URL has not been seen before."""
        return url not in self.seen_urls

    def add(self, url: str):
        """Adds a URL to the set and appends it directly to the persistent file."""
        if url not in self.seen_urls:
            self.seen_urls.add(url)
            try:
                with open(self.filename, "a", encoding="utf-8") as f:
                    f.write(url + "\n")
            except Exception as e:
                logger.error(f"Failed to append new URL {url} to state file: {e}")


class NotificationClient:
    """Handles sending rich notifications to Discord or Telegram."""
    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()

    def notify(self, title: str, price_str: str, url: str) -> bool:
        """Sends a notification to all configured services. Returns True if any was successful."""
        sent_discord = False
        sent_telegram = False

        if self.config.discord_webhook_url:
            sent_discord = self._send_discord(title, price_str, url)
        
        if self.config.telegram_bot_token and self.config.telegram_chat_id:
            sent_telegram = self._send_telegram(title, price_str, url)

        # If no integrations are configured, default to console logging
        if not self.config.discord_webhook_url and not (self.config.telegram_bot_token and self.config.telegram_chat_id):
            logger.warning(f"[Console Only - Alerts Disabled] MATCH FOUND! Title: {title} | Price: {price_str} | URL: {url}")
            return True

        return sent_discord or sent_telegram

    def _send_discord(self, title: str, price_str: str, url: str) -> bool:
        """Sends a rich embedded card to a Discord Channel via a Webhook."""
        payload = {
            "embeds": [
                {
                    "title": "🎯 DEAL SNIPED!",
                    "description": f"**[{title}]({url})**",
                    "color": 3066993,  # Premium green color code (decimal)
                    "fields": [
                        {
                            "name": "Price",
                            "value": price_str,
                            "inline": True
                        },
                        {
                            "name": "Target Search",
                            "value": f"[View Original Search Results]({self.config.target_url})",
                            "inline": False
                        }
                    ],
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "footer": {
                        "text": "Deal Sniper Automation"
                    }
                }
            ]
        }
        try:
            response = self.session.post(self.config.discord_webhook_url, json=payload, timeout=10)
            if response.status_code in (200, 204):
                logger.info("Successfully sent notification to Discord.")
                return True
            else:
                logger.error(f"Discord API returned status {response.status_code}: {response.text}")
                return False
        except Exception as e:
            logger.error(f"Error sending Discord notification: {e}")
            return False

    def _send_telegram(self, title: str, price_str: str, url: str) -> bool:
        """Sends a formatted MarkdownV2 alert message to a Telegram Bot chat."""
        # Helper to escape reserved MarkdownV2 characters
        def escape_markdown(text: str) -> str:
            # MarkdownV2 requires escaping these characters
            escape_chars = r'_*[]()~`>#+-=|{}.!'
            return re.sub(r'([' + re.escape(escape_chars) + r'])', r'\\\1', text)

        escaped_title = escape_markdown(title)
        escaped_price = escape_markdown(price_str)
        escaped_url = escape_markdown(url)

        message = (
            f"🎯 *DEAL SNIPED\\!*\n\n"
            f"📦 *Title:* [{escaped_title}]({escaped_url})\n"
            f"💰 *Price:* {escaped_price}\n\n"
            f"[Link to Listing]({escaped_url})"
        )

        api_url = f"https://api.telegram.org/bot{self.config.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": self.config.telegram_chat_id,
            "text": message,
            "parse_mode": "MarkdownV2",
            "disable_web_page_preview": False
        }

        try:
            response = self.session.post(api_url, json=payload, timeout=10)
            if response.status_code == 200:
                logger.info("Successfully sent notification to Telegram.")
                return True
            else:
                logger.error(f"Telegram API returned status {response.status_code}: {response.text}")
                return False
        except Exception as e:
            logger.error(f"Error sending Telegram notification: {e}")
            return False


class DealSniper:
    """Core scraping and filtering engine."""
    def __init__(self, config: Config, tracker: StateTracker, notifier: NotificationClient):
        self.config = config
        self.tracker = tracker
        self.notifier = notifier
        
        # Setup session with realistic headers/TLS to mimic browser requests
        if CURL_CFFI_AVAILABLE:
            logger.info("Using curl_cffi for advanced TLS fingerprint emulation.")
            self.session = curl_requests.Session(impersonate="chrome120")
        else:
            logger.warning("curl_cffi not available. Falling back to standard requests (may be blocked by some WAFs).")
            self.session = requests.Session()
            self.session.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.google.com/",
                "Cache-Control": "max-age=0"
            })

    def _parse_price(self, price_text: str) -> Optional[float]:
        """
        Parses numeric float values from standard price strings.
        Example: '$749.99' -> 749.99, '$1,200.00 to $1,500.00' -> 1200.00
        """
        if not price_text:
            return None
        
        try:
            # Strip currency symbol and replace commas
            cleaned = price_text.replace(self.config.price_currency_symbol, "").strip()
            
            # If price is a range, grab the first price (the lowest price)
            if "to" in cleaned.lower():
                cleaned = cleaned.split("to")[0].strip()
            
            # Extract numbers, commas, and dots
            match = re.search(r'([\d,]+(?:\.\d+)?)', cleaned)
            if match:
                num_str = match.group(1).replace(",", "")
                return float(num_str)
        except Exception as e:
            logger.warning(f"Failed to parse price float from '{price_text}': {e}")
        
        return None

    def _match_keywords(self, title: str) -> bool:
        """
        Applies filter rules:
        1. Must contain ALL targets (if set).
        2. Must NOT contain ANY exclusions.
        """
        title_lower = title.lower()

        # Check exclusions first (fail fast)
        for excl in self.config.exclusion_keywords:
            if excl in title_lower:
                logger.debug(f"Excluded: Title '{title}' matches excluded keyword '{excl}'")
                return False

        # Check target keywords (all must match)
        for target in self.config.target_keywords:
            if target not in title_lower:
                logger.debug(f"Filtered: Title '{title}' missing target keyword '{target}'")
                return False

        return True

    def run_check(self):
        """Downloads listings page, processes elements, and dispatches alerts."""
        logger.info("Executing scrape check...")
        
        try:
            response = self.session.get(self.config.target_url, timeout=15)
            if response.status_code == 403:
                logger.error("Scrape failed: 403 Forbidden. The site might be blocking this request. Try updating the User-Agent or adding cookie parameters.")
                return
            elif response.status_code != 200:
                logger.error(f"Scrape failed: HTTP {response.status_code}")
                return
        except Exception as e:
            logger.error(f"Network request exception: {e}")
            return

        # Parse listings
        soup = BeautifulSoup(response.content, "html.parser")
        items = soup.select(self.config.selector_item)
        
        if not items:
            logger.warning(f"No listing containers matched the CSS selector '{self.config.selector_item}'. The page layout may have changed, or the search returned 0 results.")
            return

        logger.info(f"Found {len(items)} listings on the target page. Processing filters...")

        matches_found = 0

        for item in items:
            # Extract fields relative to the item container
            title_el = item.select_one(self.config.selector_title)
            price_el = item.select_one(self.config.selector_price)
            link_el = item.select_one(self.config.selector_link)

            # Skip incomplete or empty dummy container nodes (e.g. eBay promo cards or banner ads)
            if not title_el or not link_el:
                continue

            title = title_el.get_text().strip()
            
            # Resolve relative link URLs to absolute URLs
            relative_link = link_el.get('href', '').strip()
            if not relative_link:
                continue
            item_url = urljoin(self.config.target_url, relative_link)

            # Extract price text
            price_text = price_el.get_text().strip() if price_el else ""
            parsed_price = self._parse_price(price_text)

            # Skip item if title indicates a sponsored query banner (eBay specific wrapper checks)
            if "shop on ebay" in title.lower() or not price_text:
                continue

            # Check if listing is unique
            if not self.tracker.is_new(item_url):
                continue

            # Apply Keyword logic
            if not self._match_keywords(title):
                continue

            # Apply Price constraint logic
            if self.config.max_price is not None:
                if parsed_price is None:
                    # If price parsing failed but price limits are strict, skip or warn
                    logger.warning(f"Listing '{title}' has unparseable price '{price_text}'. Skipping to protect budget filter.")
                    continue
                if parsed_price > self.config.max_price:
                    logger.debug(f"Filtered: Listing '{title}' price {parsed_price} exceeds limit {self.config.max_price}")
                    continue

            # Match confirmed!
            logger.info(f"🎉 SUCCESSFUL MATCH: '{title}' for {price_text} - URL: {item_url}")
            matches_found += 1

            # Dispatch notification
            success = self.notifier.notify(title, price_text, item_url)
            if success:
                # Add to persistent state list
                self.tracker.add(item_url)
            
            # Sleep briefly between notification triggers to prevent hitting webhook rate-limits
            time.sleep(1)

        logger.info(f"Scrape loop cycle finished. Matches notified: {matches_found}")


def main():
    logger.info("=== Starting Deal Sniper Bot ===")
    config = Config()
    config.validate()

    tracker = StateTracker(config.seen_items_file)
    notifier = NotificationClient(config)
    sniper = DealSniper(config, tracker, notifier)

    # Execute an immediate check at startup
    sniper.run_check()

    # Schedule the recurring job
    schedule.every(config.scrape_interval).minutes.do(sniper.run_check)
    logger.info(f"Scheduler successfully configured. Next run in {config.scrape_interval} minutes.")

    # Main thread runner loop
    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("=== Deal Sniper Bot terminated by user. ===")


if __name__ == "__main__":
    main()
