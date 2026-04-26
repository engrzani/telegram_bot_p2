"""
Amazon Flex Bot - Playwright Automation
Handles bot operations for multiple users with real browser automation.

SETUP:
  pip install playwright python-dotenv requests flask
  playwright install chromium

BEFORE RUNNING:
  - Turn ON your USA VPN first, then start the bot.
  - Fill in Amazon Flex credentials in Bot Settings (profile page) OR in .env file.
"""

import threading
import time
import logging
import re
import os
import asyncio
import random
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Dict, Optional
import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()

# ─── Configuration ────────────────────────────────────────────────────────────
NODE_API     = "http://localhost:3000"
FLEX_URL     = "https://flex.amazon.com/"
LOG_DIR      = os.path.join(os.path.dirname(__file__), "logs")
COOLDOWN_MIN = 15   # Minutes to wait after reserving a block

os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, "bot.log")),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ─── Data Classes ─────────────────────────────────────────────────────────────
@dataclass
class BotConfig:
    user_id: int
    email: str           = ""
    password: str        = ""
    auto_accept: bool    = False
    min_block_value: float = 0.0
    bot_token: str       = ""
    proxy: Optional[Dict] = None
    captcha_service: str = ""
    captcha_api_key: str = ""
    telegram_chat_id: str = ""
    telegram_notifications: bool = False


# ─── CAPTCHA Solver ───────────────────────────────────────────────────────────
def solve_captcha(service: str, api_key: str, site_key: str, page_url: str) -> Optional[str]:
    """Solve reCAPTCHA via 2Captcha or Anti-Captcha. Returns token or None."""
    if not api_key or not service:
        return None
    try:
        if service == "2captcha":
            # Submit task
            r = requests.post("http://2captcha.com/in.php", data={
                "key": api_key, "method": "userrecaptcha",
                "googlekey": site_key, "pageurl": page_url, "json": 1
            }, timeout=15)
            result = r.json()
            if result.get("status") != 1:
                logger.error(f"2Captcha submit error: {result}")
                return None
            task_id = result["request"]
            # Poll for result
            for _ in range(24):
                time.sleep(5)
                poll = requests.get(
                    f"http://2captcha.com/res.php?key={api_key}&action=get&id={task_id}&json=1",
                    timeout=10).json()
                if poll.get("status") == 1:
                    return poll["request"]
                if poll.get("request") not in ("CAPCHA_NOT_READY", "CAPTCHA_NOT_READY"):
                    logger.error(f"2Captcha error: {poll}")
                    return None
        elif service == "anticaptcha":
            # Submit task
            r = requests.post("https://api.anti-captcha.com/createTask", json={
                "clientKey": api_key,
                "task": {"type": "NoCaptchaTaskProxyless",
                         "websiteURL": page_url, "websiteKey": site_key}
            }, timeout=15)
            result = r.json()
            if result.get("errorId", 1) != 0:
                logger.error(f"Anti-Captcha submit error: {result}")
                return None
            task_id = result["taskId"]
            # Poll for result
            for _ in range(24):
                time.sleep(5)
                poll = requests.post("https://api.anti-captcha.com/getTaskResult", json={
                    "clientKey": api_key, "taskId": task_id
                }, timeout=10).json()
                if poll.get("status") == "ready":
                    return poll["solution"]["gRecaptchaResponse"]
                if poll.get("errorId", 0) != 0:
                    logger.error(f"Anti-Captcha error: {poll}")
                    return None
    except Exception as e:
        logger.error(f"CAPTCHA solving error: {e}")
    return None


# ─── Telegram Notifier ────────────────────────────────────────────────────────
def send_telegram_message(bot_token: str, chat_id: str, text: str) -> bool:
    """Send a message via Telegram Bot API."""
    if not bot_token or not chat_id:
        return False
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        r = requests.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=10)
        return r.json().get("ok", False)
    except Exception as e:
        logger.error(f"Telegram send error: {e}")
        return False


# ─── FlexBot ──────────────────────────────────────────────────────────────────
class FlexBot:
    """Amazon Flex automation bot for a single user."""

    def __init__(self, config: BotConfig):
        self.config         = config
        self.running        = False
        self._thread: Optional[threading.Thread] = None
        self.session_active = False
        self.last_check:    Optional[datetime] = None
        self.last_reserved: Optional[datetime] = None
        self.blocks_found    = 0
        self.blocks_accepted = 0
        logger.info(f"[User {config.user_id}] Bot initialized")

    # ── Public interface ──────────────────────────────────────────────────────

    def start(self) -> bool:
        if self.running:
            logger.warning(f"[User {self.config.user_id}] Already running")
            return False
        # Load latest settings from Node API (proxy, captcha, telegram)
        self._load_settings_from_api()
        if not self.config.email or not self.config.password:
            msg = "Amazon Flex email/password not configured. Go to Bot Settings and fill them in."
            logger.error(f"[User {self.config.user_id}] {msg}")
            self._log("credentials_missing", msg, "error")
            return False
        if not self._check_license():
            logger.error(f"[User {self.config.user_id}] License check failed")
            return False
        self.running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info(f"[User {self.config.user_id}] Bot started")
        return True

    def stop(self) -> bool:
        if not self.running:
            return False
        self.running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info(f"[User {self.config.user_id}] Bot stopped")
        return True

    def is_running(self) -> bool:
        return self.running

    def get_status(self) -> Dict:
        return {
            "user_id":         self.config.user_id,
            "is_running":      self.running,
            "session_active":  self.session_active,
            "last_check":      self.last_check.isoformat() if self.last_check else None,
            "last_reserved":   self.last_reserved.isoformat() if self.last_reserved else None,
            "blocks_found":    self.blocks_found,
            "blocks_accepted": self.blocks_accepted,
        }

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _check_license(self) -> bool:
        try:
            r = requests.get(
                f"{NODE_API}/api/bot/license-status/{self.config.user_id}", timeout=5)
            return r.json().get("active", False)
        except Exception as e:
            logger.error(f"[User {self.config.user_id}] License check error: {e}")
            return False

    def _load_settings_from_api(self):
        """Fetch proxy, captcha, and telegram settings from Node API and merge into config."""
        try:
            r = requests.get(f"{NODE_API}/api/bot/settings/{self.config.user_id}", timeout=5)
            if r.status_code != 200:
                return
            data = r.json()
            # Proxy
            if data.get("proxy"):
                self.config.proxy = data["proxy"]
            # CAPTCHA
            if data.get("captcha"):
                self.config.captcha_service = data["captcha"].get("service", "")
                self.config.captcha_api_key = data["captcha"].get("api_key", "")
            # Telegram
            tg = data.get("telegram", {})
            self.config.telegram_chat_id = tg.get("chat_id", self.config.telegram_chat_id)
            if not self.config.bot_token:
                self.config.bot_token = tg.get("bot_token", "")
            self.config.telegram_notifications = data.get("notifications", {}).get("telegram", False)
            # Credentials fallback
            bot = data.get("bot", {})
            if not self.config.email:
                self.config.email = bot.get("amazon_flex_email", "")
            if not self.config.password:
                self.config.password = bot.get("amazon_flex_password", "")
            if not self.config.auto_accept:
                self.config.auto_accept = bot.get("auto_accept", False)
            if not self.config.min_block_value:
                self.config.min_block_value = float(bot.get("min_block_value", 0))
            logger.info(f"[User {self.config.user_id}] Settings loaded from API")
        except Exception as e:
            logger.error(f"[User {self.config.user_id}] Failed to load settings: {e}")

    def _log(self, action: str, details: str, result: str = "info",
             block_id: str = None, pickup: str = None, delivery: str = None, payout: float = None):
        payload = {
            "user_id":   self.config.user_id,
            "action":    action,
            "details":   details,
            "result":    result,
            "timestamp": datetime.now().isoformat()
        }
        if block_id is not None:
            payload["block_id"] = block_id
        if pickup is not None:
            payload["pickup_location"] = pickup
        if delivery is not None:
            payload["delivery_location"] = delivery
        if payout is not None:
            payload["payout"] = payout
        try:
            requests.post(f"{NODE_API}/api/bot/log", json=payload, timeout=5)
        except Exception:
            pass

    def _run_loop(self):
        logger.info(f"[User {self.config.user_id}] Loop thread started")
        asyncio.run(self._async_loop())
        logger.info(f"[User {self.config.user_id}] Loop thread ended")

    # ── Async Playwright loop ─────────────────────────────────────────────────

    async def _async_loop(self):
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            msg = "Playwright not installed. Run: pip install playwright && playwright install chromium"
            logger.error(msg)
            self._log("error", msg, "error")
            self.running = False
            return

        async with async_playwright() as p:
            launch_kwargs = {
                "headless": False,
                "args": [
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--disable-infobars",
                ],
            }
            if self.config.proxy:
                launch_kwargs["proxy"] = {
                    "server":   f"http://{self.config.proxy.get('host')}:{self.config.proxy.get('port')}",
                    "username": self.config.proxy.get("username", ""),
                    "password": self.config.proxy.get("password", ""),
                }

            browser = await p.chromium.launch(**launch_kwargs)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                timezone_id="America/New_York",
            )
            page = await context.new_page()

            # Mask automation fingerprint
            await page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins',   { get: () => [1, 2, 3] });
                window.chrome = { runtime: {} };
            """)

            self.session_active = True
            self._log("session_started", "Browser session started", "info")

            logged_in = await self._login(page)
            if not logged_in:
                logger.error(f"[User {self.config.user_id}] Login failed")
                self._log("login_failed", "Could not login to Amazon Flex", "error")
                await browser.close()
                self.running = False
                self.session_active = False
                return

            self._log("login_success", "Logged in to Amazon Flex", "success")
            logger.info(f"[User {self.config.user_id}] Logged in successfully")

            while self.running:
                try:
                    # Cooldown after last reservation
                    if self.last_reserved:
                        cooldown_end = self.last_reserved + timedelta(minutes=COOLDOWN_MIN)
                        if datetime.now() < cooldown_end:
                            remaining = int((cooldown_end - datetime.now()).total_seconds() // 60)
                            logger.info(
                                f"[User {self.config.user_id}] Cooldown: {remaining} min left")
                            self._log("cooldown", f"Cooling down — {remaining} min remaining", "info")
                            await asyncio.sleep(60)
                            continue

                    if not self._check_license():
                        self._log("license_expired", "License expired, stopping bot", "warning")
                        break

                    self.last_check = datetime.now()
                    await self._monitor_blocks(page)
                    await asyncio.sleep(random.uniform(4, 10))

                except Exception as e:
                    logger.error(f"[User {self.config.user_id}] Loop error: {e}")
                    self._log("error", f"Loop error: {e}", "error")
                    await asyncio.sleep(15)

            await browser.close()
            self.session_active = False
            self.running = False
            self._log("session_ended", "Bot session ended", "info")

    # ── Login ─────────────────────────────────────────────────────────────────

    async def _login(self, page) -> bool:
        try:
            logger.info(f"[User {self.config.user_id}] Navigating to {FLEX_URL}")
            await page.goto(FLEX_URL, wait_until="networkidle", timeout=30_000)
            await asyncio.sleep(random.uniform(1, 2))

            if self._is_flex_dashboard(page.url):
                return True

            # Click sign-in link if present
            sign_in = page.locator(
                "a[href*='signin'], a:has-text('Sign in'), button:has-text('Sign In')")
            if await sign_in.count() > 0:
                await sign_in.first.click()
                await page.wait_for_load_state("networkidle", timeout=15_000)
                await asyncio.sleep(random.uniform(1, 2))

            # Email
            email_field = page.locator(
                "#ap_email, input[name='email'], input[type='email']")
            if await email_field.count() > 0:
                await email_field.first.click()
                await asyncio.sleep(random.uniform(0.3, 0.6))
                await email_field.first.fill("")
                await email_field.first.type(self.config.email, delay=random.randint(60, 130))
                await asyncio.sleep(random.uniform(0.5, 1.0))
                continue_btn = page.locator(
                    "#continue, input[id='continue'], button:has-text('Continue')")
                if await continue_btn.count() > 0:
                    await continue_btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=15_000)
                    await asyncio.sleep(random.uniform(1, 2))

            # Password
            pw_field = page.locator("#ap_password, input[type='password']")
            if await pw_field.count() > 0:
                await pw_field.first.click()
                await asyncio.sleep(random.uniform(0.3, 0.6))
                await pw_field.first.fill("")
                await pw_field.first.type(self.config.password, delay=random.randint(60, 130))
                await asyncio.sleep(random.uniform(0.5, 1.0))
                signin_btn = page.locator(
                    "#signInSubmit, input[id='signInSubmit'], "
                    "button:has-text('Sign-In'), button:has-text('Sign In')")
                if await signin_btn.count() > 0:
                    await signin_btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=20_000)
                    await asyncio.sleep(random.uniform(2, 3))

            # 2FA / OTP
            url = page.url
            if any(x in url for x in ("approveaccess", "challenge", "cvf", "mfa", "otp")):
                # Try auto-solve reCAPTCHA if captcha service configured
                try:
                    captcha_frame = page.locator("iframe[src*='recaptcha']")
                    if await captcha_frame.count() > 0 and self.config.captcha_service and self.config.captcha_api_key:
                        site_key_match = re.search(r'[?&]k=([A-Za-z0-9_-]+)', await captcha_frame.first.get_attribute("src") or "")
                        if site_key_match:
                            site_key = site_key_match.group(1)
                            logger.info(f"[User {self.config.user_id}] Solving CAPTCHA via {self.config.captcha_service}...")
                            self._log("captcha_solving", f"Attempting CAPTCHA solve via {self.config.captcha_service}", "info")
                            token = solve_captcha(self.config.captcha_service, self.config.captcha_api_key, site_key, page.url)
                            if token:
                                await page.evaluate(f"document.getElementById('g-recaptcha-response').value = '{token}';")
                                await asyncio.sleep(1)
                                self._log("captcha_solved", "CAPTCHA solved successfully", "success")
                except Exception as cap_err:
                    logger.warning(f"[User {self.config.user_id}] CAPTCHA auto-solve failed: {cap_err}")

                logger.warning(
                    f"[User {self.config.user_id}] 2FA required — waiting 90 s for manual input")
                self._log("2fa_required",
                          "Two-factor authentication required — approve on your device/email",
                          "warning")
                for _ in range(90):
                    if not self.running:
                        return False
                    await asyncio.sleep(1)
                    if self._is_flex_dashboard(page.url):
                        return True
                return False

            return self._is_flex_dashboard(page.url)

        except Exception as e:
            logger.error(f"[User {self.config.user_id}] Login error: {e}")
            return False

    def _is_flex_dashboard(self, url: str) -> bool:
        return "flex.amazon.com" in url and not any(
            x in url for x in ("/ap/", "signin", "/register"))

    # ── Block monitoring ──────────────────────────────────────────────────────

    async def _monitor_blocks(self, page):
        try:
            if "flex.amazon.com" not in page.url:
                await page.goto(FLEX_URL, wait_until="networkidle", timeout=30_000)
                await asyncio.sleep(random.uniform(1, 2))

            await page.reload(wait_until="networkidle", timeout=30_000)
            await asyncio.sleep(random.uniform(1.5, 3))

            card_selectors = [
                "[data-testid*='offer']",
                "[data-automation*='offer']",
                "div[class*='OfferCard']",
                "div[class*='offer-card']",
                "div[class*='block-card']",
                "div[class*='BlockCard']",
                "li[class*='offer']",
                "article[class*='offer']",
                "ul[class*='offer'] > li",
                "ul[class*='block'] > li",
            ]
            cards = None
            for sel in card_selectors:
                els = page.locator(sel)
                cnt = await els.count()
                if cnt > 0:
                    cards = els
                    self.blocks_found += cnt
                    logger.info(
                        f"[User {self.config.user_id}] Found {cnt} block(s) [{sel}]")
                    self._log("blocks_found", f"{cnt} block(s) visible on page", "info")
                    break

            if cards is None:
                logger.info(f"[User {self.config.user_id}] No blocks visible — retrying soon")
                return

            count = await cards.count()
            for i in range(count):
                if not self.running:
                    break
                card = cards.nth(i)
                try:
                    text = await card.inner_text()
                except Exception:
                    continue

                value = self._parse_value(text)
                pickup, delivery = self._parse_locations(text)
                block_id = self._make_block_id(text, i)
                logger.info(
                    f"[User {self.config.user_id}] Block {i+1}/{count} — "
                    f"${value:.2f} — {text[:80].strip()}")
                self._log("block_detected",
                          f"Block ${value:.2f}: {text[:100].strip()}", "info",
                          block_id=block_id, pickup=pickup, delivery=delivery, payout=value)

                if value < self.config.min_block_value:
                    logger.info(
                        f"[User {self.config.user_id}] "
                        f"${value:.2f} < min ${self.config.min_block_value:.2f}, skipping")
                    continue

                if not self.config.auto_accept:
                    logger.info(f"[User {self.config.user_id}] auto_accept is OFF, skipping")
                    continue

                accepted = await self._accept_block(page, card)
                if accepted:
                    self.blocks_accepted += 1
                    self.last_reserved = datetime.now()
                    self._log("block_accepted",
                              f"Block accepted: ${value:.2f} — {text[:80].strip()}", "success",
                              block_id=block_id, pickup=pickup, delivery=delivery, payout=value)
                    logger.info(
                        f"[User {self.config.user_id}] Block accepted! "
                        f"Cancelling then starting {COOLDOWN_MIN}-min cooldown.")
                    # Telegram notification
                    if self.config.telegram_notifications and self.config.bot_token and self.config.telegram_chat_id:
                        msg = (f"✅ <b>Block Accepted!</b>\n"
                               f"💰 Payout: <b>${value:.2f}</b>\n"
                               f"📦 {text[:120].strip()}\n"
                               f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                        send_telegram_message(self.config.bot_token, self.config.telegram_chat_id, msg)
                    await asyncio.sleep(random.uniform(4, 8))
                    await self._cancel_block(page)
                    return

        except Exception as e:
            logger.error(f"[User {self.config.user_id}] _monitor_blocks error: {e}")
            raise

    # ── Accept block ──────────────────────────────────────────────────────────

    async def _accept_block(self, page, card) -> bool:
        try:
            for sel in [
                "button:has-text('Accept')", "button:has-text('Grab')",
                "button:has-text('Claim')",  "[data-testid*='accept']",
                "[data-automation*='accept']", "a:has-text('Accept')",
            ]:
                btn = card.locator(sel)
                if await btn.count() > 0:
                    await asyncio.sleep(random.uniform(0.5, 1.5))
                    await btn.first.click()
                    await page.wait_for_load_state("networkidle", timeout=15_000)
                    await asyncio.sleep(random.uniform(1, 2))
                    logger.info(f"[User {self.config.user_id}] Clicked accept button")
                    return True

            # Fallback: click card → confirm modal
            await asyncio.sleep(random.uniform(0.5, 1.0))
            await card.click()
            await page.wait_for_load_state("networkidle", timeout=10_000)
            await asyncio.sleep(random.uniform(1, 2))
            confirm = page.locator(
                "button:has-text('Accept'), button:has-text('Grab'), "
                "button:has-text('Confirm'), button:has-text('Claim')")
            if await confirm.count() > 0:
                await asyncio.sleep(random.uniform(0.5, 1.0))
                await confirm.first.click()
                await page.wait_for_load_state("networkidle", timeout=15_000)
                return True
            return False
        except Exception as e:
            logger.error(f"[User {self.config.user_id}] _accept_block error: {e}")
            return False

    # ── Cancel block ──────────────────────────────────────────────────────────

    async def _cancel_block(self, page) -> bool:
        try:
            logger.info(f"[User {self.config.user_id}] Cancelling reserved block...")
            self._log("cancel_attempt", "Attempting to cancel reserved block", "info")

            for sel in [
                "a[href*='schedule']", "a[href*='my-block']", "a[href*='accepted']",
                "a:has-text('Schedule')", "a:has-text('My Blocks')",
                "nav a:has-text('Schedule')", "button:has-text('My Schedule')",
            ]:
                nav = page.locator(sel)
                if await nav.count() > 0:
                    await nav.first.click()
                    await page.wait_for_load_state("networkidle", timeout=15_000)
                    await asyncio.sleep(random.uniform(1.5, 2.5))
                    break

            for sel in [
                "button:has-text('Cancel')", "a:has-text('Cancel')",
                "[data-testid*='cancel']", "[data-automation*='cancel']",
                "button[class*='cancel']",
            ]:
                btn = page.locator(sel).first
                if await btn.count() > 0:
                    await asyncio.sleep(random.uniform(0.5, 1.5))
                    await btn.click()
                    await page.wait_for_load_state("networkidle", timeout=15_000)
                    await asyncio.sleep(random.uniform(1, 2))

                    confirm = page.locator(
                        "button:has-text('Yes'), button:has-text('Confirm'), "
                        "button:has-text('Cancel Block'), button:has-text('OK')")
                    if await confirm.count() > 0:
                        await asyncio.sleep(random.uniform(0.5, 1.0))
                        await confirm.first.click()
                        await page.wait_for_load_state("networkidle", timeout=15_000)

                    logger.info(f"[User {self.config.user_id}] Block cancelled")
                    self._log("block_cancelled", "Reserved block cancelled successfully", "success")
                    return True

            logger.warning(f"[User {self.config.user_id}] Cancel button not found")
            self._log("cancel_failed", "Could not find cancel button — cancel manually", "warning")
            return False

        except Exception as e:
            logger.error(f"[User {self.config.user_id}] _cancel_block error: {e}")
            self._log("cancel_error", f"Cancel error: {e}", "error")
            return False

    @staticmethod
    def _parse_value(text: str) -> float:
        matches = re.findall(r"\$(\d+(?:\.\d{1,2})?)", text)
        return float(matches[0]) if matches else 0.0

    @staticmethod
    def _parse_locations(text: str) -> tuple:
        """Extract pickup and delivery location from block text."""
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        pickup = ""
        delivery = ""
        for line in lines:
            low = line.lower()
            if any(k in low for k in ("warehouse", "hub", "station", "pickup", "amazon logistics", "report to")):
                if not pickup:
                    pickup = line[:80]
            elif any(k in low for k in ("deliver to", "delivery", "drop off", "dropoff", "destination")):
                if not delivery:
                    delivery = line[:80]
        # Fallback: first two meaningful lines
        if not pickup and len(lines) > 0:
            pickup = lines[0][:80]
        if not delivery and len(lines) > 1:
            delivery = lines[1][:80]
        return pickup, delivery

    @staticmethod
    def _make_block_id(text: str, index: int) -> str:
        """Generate a stable short block ID from content."""
        import hashlib
        raw = f"{index}:{text[:120]}"
        return hashlib.md5(raw.encode()).hexdigest()[:10].upper()


# ─── BotManager ───────────────────────────────────────────────────────────────
class BotManager:
    def __init__(self):
        self._bots: Dict[int, FlexBot] = {}
        logger.info("BotManager initialized")

    def start_bot(self, user_id: int, config: BotConfig) -> bool:
        if user_id in self._bots and self._bots[user_id].is_running():
            return False
        bot = FlexBot(config)
        if bot.start():
            self._bots[user_id] = bot
            return True
        return False

    def stop_bot(self, user_id: int) -> bool:
        if user_id not in self._bots:
            return False
        return self._bots[user_id].stop()

    def get_bot_status(self, user_id: int) -> Optional[Dict]:
        if user_id not in self._bots:
            return None
        return self._bots[user_id].get_status()

    @property
    def active_count(self) -> int:
        return sum(1 for b in self._bots.values() if b.is_running())


# ─── Flask API ────────────────────────────────────────────────────────────────
app = Flask(__name__)
bot_manager = BotManager()


@app.route("/bot/start", methods=["POST"])
def start_bot():
    try:
        data     = request.json or {}
        user_id  = data.get("userId")
        cfg_data = data.get("config", {})
        if not user_id:
            return jsonify({"error": "Missing userId"}), 400

        # Credentials: from Node.js (database) OR fallback to .env
        email    = cfg_data.get("amazon_flex_email")    or os.getenv("AMAZON_FLEX_EMAIL", "")
        password = cfg_data.get("amazon_flex_password") or os.getenv("AMAZON_FLEX_PASSWORD", "")

        config = BotConfig(
            user_id             = user_id,
            email               = email,
            password            = password,
            auto_accept         = cfg_data.get("auto_accept", False),
            min_block_value     = float(cfg_data.get("min_block_value", 0)),
            bot_token           = cfg_data.get("bot_token", ""),
            proxy               = cfg_data.get("proxy"),
            captcha_service     = cfg_data.get("captcha_service", ""),
            captcha_api_key     = cfg_data.get("captcha_api_key", ""),
            telegram_chat_id    = cfg_data.get("telegram_chat_id", ""),
            telegram_notifications = cfg_data.get("telegram_notifications", False),
        )

        if bot_manager.start_bot(user_id, config):
            return jsonify({"success": True, "message": "Bot started"})
        return jsonify({"error": "Failed to start bot (check credentials/license)"}), 500

    except Exception as e:
        logger.error(f"start_bot error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/bot/stop", methods=["POST"])
def stop_bot():
    try:
        data    = request.json or {}
        user_id = data.get("userId")
        if not user_id:
            return jsonify({"error": "Missing userId"}), 400
        if bot_manager.stop_bot(user_id):
            return jsonify({"success": True, "message": "Bot stopped"})
        return jsonify({"error": "Bot not found or already stopped"}), 404
    except Exception as e:
        logger.error(f"stop_bot error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/bot/status/<int:user_id>", methods=["GET"])
def get_status(user_id):
    try:
        status = bot_manager.get_bot_status(user_id)
        if status:
            return jsonify(status)
        return jsonify({
            "user_id": user_id, "is_running": False,
            "session_active": False, "last_check": None
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "online", "active_bots": bot_manager.active_count})


# ─── Entry Point ──────────────────────────────────────────────────────────────
def main():
    logger.info("=" * 55)
    logger.info("  Amazon Flex Bot API Server — port 5000")
    logger.info("  Make sure USA VPN is ON before starting the bot")
    logger.info("=" * 55)
    app.run(host="0.0.0.0", port=5000, debug=False)

if __name__ == "__main__":
    main()
