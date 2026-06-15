# -*- coding: utf-8 -*-
import pandas as pd
import time
import random
import logging
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException

# --- GLOBAL CONFIGURATION ---
# IMPORTANT: Update EMAIL and PASSWORD variables below with your Roundcube credentials!
ROUNDCUBE_URL = 'https://s4.asurahosting.com/roundcube/'
EMAIL = 'editor@mvjournal.com'  # <--- CHANGE THIS TO YOUR ROUNDCUBE EMAIL
PASSWORD = 'dPEnezdEK5JGUsK49HP8'  # <--- CHANGE THIS TO YOUR ROUNDCUBE PASSWORD
EXCEL_FILE = 'Strictly_Cleaned_Data_Sheet_JOE_v3.xlsx'  # Make sure this file is in the same directory or provide full path
SENT_LOG_FILE = 'sent_emails_log.txt'  # NEW: File to keep track of successfully sent emails

# ANTI-SPAM DELAYS (CRITICAL FOR AVOIDING BANS)
# Adjust these values based on your email provider's limits and how aggressive you want to be.
# Longer delays are safer.
MIN_DELAY = 30  # Minimum seconds to wait between sending each email
MAX_DELAY = 120  # Maximum seconds to wait between sending each email (randomly chosen within range)
BATCH_SIZE = 5  # Number of emails to send before taking a longer break
BATCH_BREAK = 600  # Longer break (in seconds) between batches (e.g., 600s = 10 minutes)
DAILY_LIMIT = 50  # Maximum emails to send per 24-hour period
HOURLY_LIMIT = 10  # Maximum emails to send per 1-hour period

# RANDOMIZED EMAIL CONTENT (HELPS PREVENT SPAM DETECTION)
# You can add more subjects and templates to increase variation.
SUBJECTS = [
    'Call for Papers – MV Journal',
    'Research Publication Opportunity - MV Journal',
    'Academic Publishing Invitation - MV Journal',
    'Submit Your Research - MV Journal',
    'Publication Call - Multiverse Journal',
    'Invitation to Publish Your Research in MV Journal',
    'Open Call for Articles: Multiverse Journal'
]

EMAIL_TEMPLATES = [
    """📢 Call for Papers – MV Journal (Multiverse Journal)

Are you a researcher, academic, or professional with groundbreaking work in your field? MV Journal invites original research papers, reviews, and case studies from all disciplines.

🌐 Submit your paper: https://mvjournal.com/index.php/mvj/about/submissions  
🧾 ISSN (Print): 3080-3934 | ISSN (Online): 3080-3942

We accept submissions in:
🔹 Science & Technology  
🔹 Social Sciences  
🔹 Education & Management  
🔹 Health & Environmental Studies  
🔹 Engineering & IT  
🔹 Arts & Humanities

📝 Why Publish with MV Journal?
✅ Affordable APC – PKR 10,000 (National) | $35 (International)  
✅ Peer-reviewed & multidisciplinary scope  
✅ International editorial board  
✅ Fast-track publication process  
✅ DOI assignment & indexing underway  
✅ Indexed in: Academia.edu, Internet Archive, ICI World of Journals, SPI-Hub  
✅ Certificate of Publication provided

📩 Submit now and contribute to a journal that values innovation and cross-disciplinary research!

📧 For queries: editor@mvjournal.com  
🔗 Learn more: https://mvjournal.com/index.php/mvj/index  

#CallForPapers #ResearchPublication #AcademicJournal #MultidisciplinaryResearch #MVJournal #PublishNow #ISSN #OpenAccess
"""
]


# --- LOGGING SETUP ---
# Configures logging to show INFO level messages and above, with a timestamp.
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


class AntiSpamEmailBot:
    """
    A Selenium automation bot designed to send bulk emails through Roundcube webmail
    with anti-spam and human-like behavior features.
    """

    def __init__(self):
        self.driver = None
        self.wait = None  # WebDriverWait instance for explicit waits
        self.sent_count = 0
        self.failed_count = 0
        self.session_start = datetime.now()
        self.hourly_count = 0
        self.last_hour_reset = datetime.now()
        self.failed_emails_list = []  # To store details of failed emails
        self.sent_emails_history = set()  # NEW: To store emails from the log file

    def load_sent_emails_history(self):
        """
        Loads previously sent email addresses from a log file into a set.
        This allows the bot to resume from where it left off.
        """
        try:
            with open(SENT_LOG_FILE, 'r') as f:
                for line in f:
                    email = line.strip().lower()
                    if email:  # Ensure the line isn't empty
                        self.sent_emails_history.add(email)
            logging.info(f"Loaded {len(self.sent_emails_history)} emails from '{SENT_LOG_FILE}'.")
        except FileNotFoundError:
            logging.info(f"'{SENT_LOG_FILE}' not found. Starting with an empty sent history.")
        except Exception as e:
            logging.error(f"Error loading sent emails history: {e}")

    def append_to_sent_log(self, email_address):
        """
        Appends a successfully sent email address to the log file.
        """
        try:
            with open(SENT_LOG_FILE, 'a') as f:  # Open in append mode
                f.write(email_address.lower() + '\n')
            self.sent_emails_history.add(email_address.lower())  # Also add to in-memory set
        except Exception as e:
            logging.error(f"Error writing to sent emails log for {email_address}: {e}")

    def setup_driver(self):
        """
        Initializes the Chrome WebDriver with options to mimic human Browse
        and avoid detection.
        """
        options = Options()
        options.add_argument("--no-sandbox")  # Bypass OS security model
        options.add_argument("--disable-dev-shm-usage")  # Overcome limited resource problems
        options.add_argument("--disable-blink-features=AutomationControlled")  # Disable AutomationControlled feature
        options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        options.add_experimental_option("excludeSwitches",
                                        ["enable-automation"])  # Remove "Chrome is being controlled by automated test software"
        options.add_experimental_option('useAutomationExtension', False)  # Disable automation extension

        # Set window size for consistent visual debugging and maximize it
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--start-maximized")

        try:
            self.driver = webdriver.Chrome(options=options)
            # Inject JavaScript to hide webdriver properties
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            self.wait = WebDriverWait(self.driver, 25)  # Set a default explicit wait timeout
            logging.info("✅ Chrome WebDriver initialized successfully with anti-detection settings.")
            return True
        except WebDriverException as e:
            logging.critical(f"❌ Failed to set up Chrome WebDriver: {e}")
            logging.critical(
                "Please ensure ChromeDriver is compatible with your Chrome browser version and installed correctly.")
            logging.critical("You can download ChromeDriver from: https://chromedriver.chromium.org/downloads")
            return False

    def login(self):
        """
        Attempts to log into Roundcube webmail. Includes checks for already logged-in state
        and human-like typing delays.
        """
        logging.info("🔑 Navigating to Roundcube for login...")
        self.driver.get(ROUNDCUBE_URL)

        # Human-like initial delay after navigating to URL
        time.sleep(random.uniform(3, 6))

        try:
            # Check if already logged in by looking for a common element present *after* login
            # e.g., the compose button on the sidebar
            try:
                self.wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "a[href*='task=mail&_action=compose']")))
                logging.info("✅ Already logged in to Roundcube, skipping login form.")
                return True
            except TimeoutException:
                logging.info("Not currently logged in, proceeding with login form submission.")

            # Find username and password fields using reliable selectors
            username_field = self.wait.until(EC.element_to_be_clickable((By.NAME, "_user")))
            password_field = self.wait.until(EC.element_to_be_clickable((By.NAME, "_pass")))

            # Type username with human-like delays
            logging.info("Typing username...")
            for char in EMAIL:
                username_field.send_keys(char)
                time.sleep(random.uniform(0.05, 0.15))  # Small random delay between characters

            time.sleep(random.uniform(0.5, 1.5))  # Pause after username

            # Type password with human-like delays
            logging.info("Typing password...")
            for char in PASSWORD:
                password_field.send_keys(char)
                time.sleep(random.uniform(0.05, 0.15))  # Small random delay between characters

            time.sleep(random.uniform(1, 2))  # Pause after password

            # Attempt to find and click the login button using multiple selectors
            login_button_selectors = [
                (By.NAME, "_submit"),  # Common form submit button name
                (By.CSS_SELECTOR, "input[type='submit'][value='Login']"),
                (By.CSS_SELECTOR, "button[type='submit']"),
                (By.ID, "rcmloginsubmit"),  # Specific Roundcube login button ID
                (By.XPATH, "//input[@value='Login' or @id='rcmloginsubmit']")  # XPath for login button by value or ID
            ]

            login_button_found = False
            for selector_type, selector_value in login_button_selectors:
                try:
                    login_btn = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))
                    login_btn.click()
                    logging.info(f"Clicked login button using: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    login_button_found = True
                    break
                except (TimeoutException, NoSuchElementException):
                    logging.debug(
                        f"Login button not found/clickable with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except Exception as e:
                    logging.warning(
                        f"Error trying login button {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            if not login_button_found:
                logging.info("No explicit login button found, pressing ENTER on password field as fallback.")
                password_field.send_keys(Keys.RETURN)  # Fallback if button isn't found

            time.sleep(8)  # Crucial: Give the page enough time to load after login submission

            # Verify successful login by checking the current URL or the presence of post-login elements
            current_url = self.driver.current_url.lower()
            if "login" not in current_url and "error" not in current_url and "mail" in current_url:
                logging.info("✅ Successfully logged in to Roundcube.")
                return True
            else:
                logging.error(
                    "❌ Login failed: URL still indicates login or an error. Please check credentials and URL.")
                logging.debug(f"Current URL after login attempt: {current_url}")
                return False

        except TimeoutException as e:
            logging.error(f"❌ Login failed: Element not found or timed out during login process. {e}")
            return False
        except Exception as e:
            logging.error(f"❌ An unexpected error occurred during login: {e}")
            return False

    def check_limits(self):
        """
        Checks if the daily or hourly sending limits have been reached.
        If hourly limit is reached, it waits until the next hour.
        """
        now = datetime.now()

        # Reset hourly counter if a new hour has passed since the last reset
        if now - self.last_hour_reset > timedelta(hours=1):
            self.hourly_count = 0
            self.last_hour_reset = now
            logging.info("Hourly email count reset.")

        # Check daily limit
        if self.sent_count >= DAILY_LIMIT:
            logging.warning(f"⚠️ Daily email limit reached ({DAILY_LIMIT}). Stopping campaign.")
            return False

        # Check hourly limit
        if self.hourly_count >= HOURLY_LIMIT:
            logging.warning(f"⚠️ Hourly email limit reached ({HOURLY_LIMIT}). Waiting for the next hour...")
            # Calculate time remaining until the next hour mark
            time_to_wait = timedelta(hours=1) - (now - self.last_hour_reset)
            logging.info(f"Waiting for {time_to_wait.total_seconds():.0f} seconds until next hour begins.")
            time.sleep(time_to_wait.total_seconds() + random.uniform(5, 15))  # Add a small random buffer
            # Return False so the main loop re-checks limits after the wait
            return True  # Return True to allow re-check after wait, not False to stop immediately

        return True

    def get_random_content(self):
        """
        Selects a random subject and body template, and adds a random variation
        to the body to make each email unique, reducing spam detection.
        """
        subject = random.choice(SUBJECTS)
        body = random.choice(EMAIL_TEMPLATES)

        # Optional variations to append to the email body
        variations = [
            f"\n\nISSN (Print): 3080-3934 | ISSN (Online): 3080-3942",
            f"\n\n📧 Contact: editor@mvjournal.com",
            f"\n\n🌐 Website: www.mvjournal.com",
            f"\n\nDate: {datetime.now().strftime('%B %d, %Y')}",  # Adds current date
            f"\n\nFor more details, visit: https://mvjournal.com/index.php/mvj/index"
        ]

        # Randomly append one of the variations to the body
        if random.random() > 0.4:  # 60% chance to add a variation
            body += random.choice(variations)

        return subject, body

    def send_email(self, recipient):
        """
        Navigates to the compose page, fills in recipient, subject, and body fields,
        and sends the email. Includes robust element finding and error recovery.
        """
        if not self.check_limits():  # Perform a pre-send limit check
            logging.warning(f"Skipping {recipient} due to sending limits.")
            return False

        try:
            logging.info(f"\n--- Attempting to send email to: {recipient} ---")

            # Get randomized subject and body for this email
            subject_to_send, body_to_send = self.get_random_content()

            # --- Navigate to compose page directly ---
            compose_url = f"{ROUNDCUBE_URL}?_task=mail&_action=compose"
            max_nav_retries = 3  # Max retries if compose page doesn't load correctly

            for attempt in range(max_nav_retries):
                try:
                    self.driver.get(compose_url)
                    time.sleep(random.uniform(3, 7))  # Allow time for the page and its elements to render

                    # Explicitly wait for a key element on the compose page to ensure it's loaded
                    self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR,
                                                                      "input[name='_subject'], textarea[name='_message'], iframe[id*='composebody']")))
                    logging.info("✅ Compose page loaded successfully and key elements are visible.")
                    break  # Exit retry loop on success
                except TimeoutException:
                    logging.warning(
                        f"⚠️ Compose page elements not found after {self.wait.timeout}s (Attempt {attempt + 1}/{max_nav_retries}). Refreshing...")
                    self.driver.refresh()  # Refresh and try again
                    time.sleep(random.uniform(5, 10))
                except Exception as e:
                    logging.error(
                        f"❌ Error navigating to compose page (Attempt {attempt + 1}/{max_nav_retries}): {e}. Retrying...")
                    self.driver.refresh()
                    time.sleep(random.uniform(5, 10))
            else:  # This block executes if the loop completes without a 'break' (i.e., all retries failed)
                logging.error(
                    "❌ Failed to load compose page after multiple retries. Cannot proceed with sending email.")
                self.failed_count += 1
                self.failed_emails_list.append({'email': recipient, 'error': 'Failed to load compose page',
                                                'timestamp': datetime.now().isoformat()})
                return False

            # --- Fill Recipient (To) Field ---
            to_field_found = False
            to_field = None
            # Prioritized selectors based on provided HTML snippet and successful previous run
            to_selectors = [
                # Top priority: The selector that successfully worked in the last run
                (By.CSS_SELECTOR, "#compose_to div.col-10 input[type='text']"),
                (By.XPATH, "//div[@id='compose_to']//input"),  # XPath from the container div you provided
                (By.ID, "_to"),
                # (Based on your HTML screenshot's 'for="_to" - was found but sometimes not interactable immediately)
                (By.CSS_SELECTOR, "input#_to"),  # CSS equivalent for the above ID
                (By.NAME, "_to"),  # Standard and very common name attribute
                (By.CSS_SELECTOR, "input[name='_to']"),  # CSS for the name attribute
                (By.ID, "rcmcompose-to"),  # Another common Roundcube compose field ID
                (By.CSS_SELECTOR, "input[id*='to']"),  # Generic: ID containing 'to'
                (By.XPATH, "//input[contains(@id, 'to') and contains(@name, '_to')]"),  # Both ID and Name
                (By.XPATH, "//label[contains(text(), 'To:')]/following-sibling::div//input"),
                # XPath based on the 'To:' label
                (By.XPATH, "//div[contains(@class, 'form-group') and .//label[contains(text(), 'To:')]]//input"),
                # XPath based on form group with 'To:' label
                (By.CSS_SELECTOR, "td.rcm_compose_input > input[type='text']")  # Common for older table-based layouts
            ]

            for selector_type, selector_value in to_selectors:
                try:
                    logging.info(f"🔄 Trying TO field selector: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    # First, ensure element is present, then check if it's clickable and interactable
                    element_present = EC.presence_of_element_located((selector_type, selector_value))
                    to_field = self.wait.until(element_present)

                    if to_field.is_displayed() and to_field.is_enabled():
                        to_field.clear()  # Clear any pre-filled text
                        to_field.send_keys(recipient)
                        logging.info(
                            f"✅ Found and filled TO field with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                        to_field_found = True
                        break  # Exit loop once field is found and filled
                    else:
                        logging.warning(
                            f"⚠️ TO field found but not interactable: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except TimeoutException:
                    logging.debug(
                        f"❌ TO field not found/clickable with: {str(selector_type).split('.')[-1]}, '{selector_value}' (Timeout)")
                except NoSuchElementException:
                    logging.debug(
                        f"❌ TO field not found with: {str(selector_type).split('.')[-1]}, '{selector_value}' (No Such Element)")
                except Exception as e:
                    logging.error(
                        f"❌ Unexpected error finding TO field with {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            if not to_field_found:
                logging.error("❌ Failed to find and fill TO field using any strategy. Cannot send email.")
                self.failed_count += 1
                self.failed_emails_list.append(
                    {'email': recipient, 'error': 'TO field not found', 'timestamp': datetime.now().isoformat()})
                return False

            time.sleep(random.uniform(0.5, 1.5))  # Small random delay after filling TO field

            # --- Fill Subject Field ---
            subject_field_found = False
            subject_field = None
            # Prioritize the successful selector from the previous run
            subject_selectors = [
                (By.NAME, "_subject"),  # Top priority: Successfully worked
                (By.ID, "_subject"),  # Often matches name
                (By.ID, "compose-subject"),  # Common compose subject ID
                (By.CSS_SELECTOR, "input[name='_subject']"),
                (By.CSS_SELECTOR, "input[id*='subject']"),  # ID containing 'subject'
                (By.XPATH, "//input[@type='text' and (contains(@name, '_subject') or contains(@id, 'subject'))]"),
                # Generic text input by name/id
                (By.XPATH, "//label[contains(text(), 'Subject')]/following-sibling::div//input")
                # XPath based on 'Subject:' label
            ]

            for selector_type, selector_value in subject_selectors:
                try:
                    logging.info(
                        f"🔄 Trying SUBJECT field selector: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    subject_field = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))
                    if subject_field.is_displayed() and subject_field.is_enabled():
                        subject_field.clear()
                        subject_field.send_keys(subject_to_send)
                        logging.info(
                            f"✅ Found and filled SUBJECT field with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                        subject_field_found = True
                        break
                    else:
                        logging.warning(
                            f"⚠️ SUBJECT field found but not interactable: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except (TimeoutException, NoSuchElementException):
                    logging.debug(
                        f"❌ SUBJECT field not found/clickable with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except Exception as e:
                    logging.error(
                        f"❌ Unexpected error finding SUBJECT field with {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            if not subject_field_found:
                logging.error("❌ Failed to find and fill SUBJECT field using any strategy. Cannot send email.")
                self.failed_count += 1
                self.failed_emails_list.append(
                    {'email': recipient, 'error': 'Subject field not found', 'timestamp': datetime.now().isoformat()})
                return False

            time.sleep(random.uniform(0.5, 1.5))  # Small random delay after filling Subject

            # --- Fill Email Body Field (Handles IFRAME Editors) ---
            body_field_found = False
            body_field = None

            # Selectors for potential iframes that might contain the body editor
            iframe_selectors = [
                (By.CSS_SELECTOR, "iframe[id*='composebody']"),  # Common Roundcube TinyMCE iframe ID pattern
                (By.CSS_SELECTOR, "iframe[title='Rich Text Editor, composebody']"),  # Title attribute
                (By.CSS_SELECTOR, "iframe[class*='cke_wysiwyg_frame']"),  # Common CKEditor iframe class
                (By.TAG_NAME, "iframe")  # Generic iframe (least specific, but as fallback)
            ]

            # Selectors for the actual body content element *within* the iframe OR a direct textarea
            body_content_selectors = [
                (By.NAME, "_message"),  # Top priority: Successfully worked (direct textarea)
                (By.ID, "composebody"),  # Direct textarea ID
                (By.CSS_SELECTOR, "textarea[name='_message']"),
                (By.CSS_SELECTOR, "textarea[id*='message']"),  # ID containing 'message'
                (By.XPATH, "//textarea[contains(@name, '_message') or contains(@id, 'message')]"),
                # Generic textarea XPath
                (By.TAG_NAME, "body"),  # Most common for content editable iframes
                (By.ID, "tinymce"),  # TinyMCE specific body ID within iframe
                (By.CSS_SELECTOR, ".mce-content-body")  # TinyMCE specific class
            ]

            iframe_switched = False
            # Attempt to find and switch to an iframe first if a rich text editor is used
            for selector_type, selector_value in iframe_selectors:
                try:
                    logging.info(
                        f"🔄 Trying iframe selector for BODY: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    iframe = self.wait.until(EC.presence_of_element_located((selector_type, selector_value)))
                    self.driver.switch_to.frame(iframe)  # Switch focus to the iframe
                    logging.info(f"✅ Switched to iframe using: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    iframe_switched = True
                    break  # Exit iframe search loop on success
                except (TimeoutException, NoSuchElementException):
                    logging.debug(f"Iframe not found with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except Exception as e:
                    logging.error(
                        f"❌ Error switching to iframe with {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            # Now, attempt to find and fill the body field (either inside the iframe or on the main page)
            for selector_type, selector_value in body_content_selectors:
                try:
                    context = "in iframe" if iframe_switched else "directly on main page"
                    logging.info(
                        f"🔄 Trying BODY field selector {context}: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    body_field = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))

                    if body_field.is_displayed() and body_field.is_enabled():
                        body_field.clear()
                        body_field.send_keys(body_to_send)
                        logging.info(
                            f"✅ Found and filled BODY field {context} with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                        body_field_found = True
                        break  # Exit body field search loop on success
                    else:
                        logging.warning(
                            f"⚠️ BODY field found {context} but not interactable: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except (TimeoutException, NoSuchElementException):
                    logging.debug(
                        f"BODY field not found/clickable {context} with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except Exception as e:
                    logging.error(
                        f"❌ Unexpected error finding BODY field {context} with {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            # Always switch back to the default content (main page) if an iframe was entered
            if iframe_switched:
                self.driver.switch_to.default_content()
                logging.info("✅ Switched back to default content from iframe.")

            if not body_field_found:
                logging.error(
                    "❌ Failed to find and fill BODY field using any strategy (including iframe attempts). Cannot send email.")
                self.failed_count += 1
                self.failed_emails_list.append(
                    {'email': recipient, 'error': 'Body field not found', 'timestamp': datetime.now().isoformat()})
                return False

            time.sleep(random.uniform(1, 3))  # Random delay after filling body

            # --- Send Email ---
            send_button_found = False
            send_btn = None
            # Prioritized selectors for the send button
            send_selectors = [
                (By.XPATH, "//button[contains(text(),'Send')]"),  # Top priority: Successfully worked
                (By.NAME, "_send"),  # Standard Roundcube send button name
                (By.ID, "rcmcompose-send"),  # Common Roundcube send button ID
                (By.CSS_SELECTOR, "input[type='submit'][name='_send']"),  # Specific CSS for submit button with name
                (By.CSS_SELECTOR, "button[type='submit'][name='_send']"),  # Specific CSS for button with name
                (By.XPATH, "//input[@value='Send']"),  # Input by visible value
                (By.CSS_SELECTOR, "a.button.send"),  # Often a link styled as a button
                (By.CSS_SELECTOR, "a[onclick*='send']"),  # Link that triggers send via JavaScript
                (By.ID, "rcmbtn108")  # Example of a common dynamic ID for send button (less reliable, but a fallback)
            ]

            for selector_type, selector_value in send_selectors:
                try:
                    logging.info(
                        f"🔄 Trying SEND button selector: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    send_btn = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))
                    # Scroll the button into view to ensure it's clickable
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", send_btn)
                    time.sleep(0.5)  # Short pause after scrolling
                    send_btn.click()
                    logging.info(f"✅ Clicked SEND button with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                    send_button_found = True
                    break  # Exit loop once button is found and clicked
                except (TimeoutException, NoSuchElementException):
                    logging.debug(
                        f"SEND button not found/clickable with: {str(selector_type).split('.')[-1]}, '{selector_value}'")
                except Exception as e:
                    logging.error(
                        f"❌ Unexpected error clicking SEND button with {str(selector_type).split('.')[-1]}, '{selector_value}': {e}")

            if not send_button_found:
                # Fallback: Try sending using keyboard shortcut (Ctrl+Enter is common)
                try:
                    logging.info("⚠️ No explicit send button found, attempting Ctrl+Enter keyboard shortcut...")
                    self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.CONTROL + Keys.RETURN)
                    logging.info("✅ Tried Ctrl+Enter shortcut.")
                    send_button_found = True  # Assume success if shortcut executed
                except Exception as e:
                    logging.error(f"❌ Failed to use Ctrl+Enter shortcut: {e}")

            if not send_button_found:
                logging.error("❌ Send failed - no send button found or shortcut worked. Cannot send email.")
                self.failed_count += 1
                self.failed_emails_list.append({'email': recipient, 'error': 'Send button not found or clicked',
                                                'timestamp': datetime.now().isoformat()})
                return False

            # --- Verify Email Sent ---
            time.sleep(5)  # Give the server/browser time to process the send operation and redirect/update

            current_url_after_send = self.driver.current_url.lower()
            page_source_after_send = self.driver.page_source.lower()

            # Define indicators of successful sending or redirection to inbox/sent folder
            success_indicators = [
                "message sent", "successfully sent", "email sent", "delivered",
                "inbox",  # URL contains 'inbox' if redirected
                "task=mail",  # URL indicates mail interface
                "sent"  # URL indicates sent folder
            ]

            # Check if any success indicator is present in the URL or page source
            if any(indicator in current_url_after_send for indicator in success_indicators) or \
                    any(indicator in page_source_after_send for indicator in success_indicators):
                self.sent_count += 1
                self.hourly_count += 1
                self.append_to_sent_log(recipient)  # NEW: Log the successfully sent email
                logging.info(f"✅ Email sent successfully to {recipient}! Total sent: {self.sent_count}")
                return True
            else:
                logging.error(
                    f"❌ Failed to confirm email sent to {recipient}. Page state unexpected after send attempt.")
                logging.debug(f"URL after send: {current_url_after_send}")
                logging.debug(f"Page source after send (first 1000 chars): {page_source_after_send[:1000]}...")
                self.failed_count += 1
                self.failed_emails_list.append({'email': recipient, 'error': 'Confirmation of send failed',
                                                'timestamp': datetime.now().isoformat()})

                # Attempt to navigate back to inbox to recover for next email
                try:
                    self.driver.get(ROUNDCUBE_URL + "?_task=mail")  # Direct navigation to inbox
                    time.sleep(3)
                except Exception as e_nav:
                    logging.warning(f"Could not navigate back to inbox after failed confirmation: {e_nav}")
                return False

        except Exception as e:
            # Catch any unexpected errors during the entire send_email process
            logging.critical(f"❌ CRITICAL ERROR during email sending to {recipient}: {str(e)}")
            self.failed_count += 1
            self.failed_emails_list.append({'email': recipient, 'error': f'Critical send error: {str(e)}',
                                            'timestamp': datetime.now().isoformat()})

            # Attempt to navigate back to inbox to try and recover
            try:
                self.driver.get(ROUNDCUBE_URL + "?_task=mail")
                time.sleep(3)
            except Exception as e_nav:
                logging.warning(f"Could not navigate back to inbox after critical error: {e_nav}")
            return False

    def debug_page(self):
        """
        Prints extensive debug information about the current page, including URL, title,
        HTML snapshot, and presence/attributes of common elements. Useful for diagnosing
        element not found errors.
        """
        try:
            logging.info(f"\n🔍 DEBUGGING SNAPSHOT - Current URL: {self.driver.current_url}")
            logging.info(f"🔍 Page Title: {self.driver.title}")

            logging.info("\n--- HTML Page Source Snapshot (first 2000 chars) ---")
            logging.info(self.driver.page_source[:2000])
            logging.info("------------------------------------------------------")

            # A list of common selectors to check for presence and attributes
            elements_to_check = [
                "input[name='_to']", "input[id='_to']", "input[id='rcmcompose-to']",  # To field variations
                "input[name='_subject']", "textarea[name='_message']",  # Subject & Body
                "iframe", "iframe[id*='composebody']",  # Iframe for body editor
                "input[name='_send']", "button[name='_send']", "input[value='Send']",  # Send button variations
                "a[href*='task=mail&_action=compose']",  # Compose link on sidebar
                "a[href*='task=mail']"  # General inbox link for login verification
            ]

            logging.info("\n--- Element Presence and Attributes Check ---")
            for selector in elements_to_check:
                try:
                    # Find all elements matching the selector
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if elements:
                        logging.info(f"✅ FOUND {len(elements)} elements for CSS: {selector}")
                        # Log attributes for the first few found elements to aid in debugging
                        for i, el in enumerate(elements[:2]):
                            logging.info(
                                f"   - [{i}] Tag: '{el.tag_name}', ID: '{el.get_attribute('id')}', Name: '{el.get_attribute('name')}', Class: '{el.get_attribute('class')}', Displayed: {el.is_displayed()}, Enabled: {el.is_enabled()}")
                    else:
                        logging.info(f"❌ NOT FOUND: {selector}")
                except Exception as e:
                    logging.warning(f"⚠️ Error checking CSS selector '{selector}': {e}")
            logging.info("---------------------------------------------")

            # Special check for iframe content if iframes are present
            try:
                iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
                if iframes:
                    logging.info(f"🔍 Found {len(iframes)} iframes. Attempting to inspect first iframe's body content.")
                    self.driver.switch_to.frame(iframes[0])  # Switch to the first iframe
                    body_in_iframe_text = self.driver.find_element(By.TAG_NAME, "body").text[
                                          :500]  # Get some text from its body
                    logging.info(f"Iframe body text (first 500 chars): {body_in_iframe_text}...")
                    self.driver.switch_to.default_content()  # Always switch back to default content
                else:
                    logging.info("No iframes found on the page for detailed inspection.")
            except Exception as e:
                logging.warning(f"Error inspecting iframe content: {e}")

        except Exception as e:
            logging.error(f"🔍 General debug function error: {e}")

    def run_campaign(self, max_emails=None):
        """
        Main function to orchestrate the email sending campaign.
        Handles data loading, driver setup, login, email sending, and reporting.
        """
        logging.info("🛡️ Starting Roundcube Email Automation Campaign...")
        logging.info("=" * 60)

        # NEW: Load the history of sent emails at the start of the campaign
        self.load_sent_emails_history()

        # 1. Load and prepare email data from Excel file
        try:
            df = pd.read_excel(EXCEL_FILE)
            # Dynamically find the email column (case-insensitive, common names)
            email_col = next((col for col in df.columns if 'email' in col.lower() or 'e-mail' in col.lower()), None)
            if not email_col:
                raise ValueError(
                    "No email column found in the Excel file. Expected 'email', 'e-mail', 'email address', etc.")

            df = df.dropna(subset=[email_col])  # Remove rows where email address is missing
            df[email_col] = df[email_col].astype(str).str.strip().str.lower()  # Clean and standardize email format
            df = df[df[email_col].str.contains('@', na=False)]  # Filter out entries that don't look like emails

            initial_count = len(df)
            df = df.drop_duplicates(subset=[email_col])  # Remove duplicate email addresses
            if len(df) < initial_count:
                logging.info(f"Removed {initial_count - len(df)} duplicate email addresses from the list.")

            # NEW: Filter out emails that have already been sent based on the loaded history
            emails_to_process = df[~df[email_col].isin(self.sent_emails_history)]

            already_sent_count = len(df) - len(emails_to_process)
            if already_sent_count > 0:
                logging.info(
                    f"Skipping {already_sent_count} emails that were previously sent (found in '{SENT_LOG_FILE}').")
            logging.info(f"📊 Loaded {len(df)} unique and valid email addresses from '{EXCEL_FILE}'.")
            logging.info(f"🎯 Will attempt to send to {len(emails_to_process)} new email addresses.")

        except FileNotFoundError:
            logging.critical(
                f"❌ Fatal Error: Excel file '{EXCEL_FILE}' not found. Please ensure the file exists and the path is correct.")
            return
        except ValueError as ve:
            logging.critical(f"❌ Fatal Error: Data loading issue: {ve}")
            return
        except Exception as e:
            logging.critical(f"❌ Fatal Error: An unexpected error occurred while loading or processing Excel data: {e}")
            return

        # 2. Setup Chrome WebDriver
        if not self.setup_driver():
            logging.critical("❌ Fatal Error: WebDriver setup failed. Exiting.")
            return

        # 3. Login to Roundcube
        if not self.login():
            logging.critical("❌ Fatal Error: Login to Roundcube failed. Exiting.")
            self.driver.quit()
            return

        # 4. Perform an initial debug on the compose page (very useful for UI issues)
        logging.info("\n🔍 PERFORMING INITIAL DEBUG ON COMPOSE PAGE (Please review the output below)...")
        try:
            # Navigate directly to the compose page for the debug snapshot
            self.driver.get(f"{ROUNDCUBE_URL}?_task=mail&_action=compose")
            time.sleep(5)  # Give it time to load
            self.debug_page()  # Call the debug function
        except Exception as e:
            logging.warning(f"❌ Initial debug process failed: {e}")

        # 5. Get user confirmation to proceed after debug review
        continue_campaign_input = input("\nReview the debug information above. Does it look correct? "
                                        "Continue with the email sending campaign? (y/N): ").lower().strip()
        if continue_campaign_input != 'y':
            logging.info("Campaign launch cancelled by user after debug review.")
            if self.driver:
                self.driver.quit()
            return

        # 6. Start sending emails
        # Apply the max_emails limit if provided for testing or partial runs
        # Use emails_to_process instead of the original df for sending
        emails_to_send_final = emails_to_process[email_col].head(
            max_emails if max_emails is not None else len(emails_to_process))
        logging.info(f"Initiating sending process for {len(emails_to_send_final)} emails.")

        for i, email_addr in enumerate(emails_to_send_final, 1):
            # NEW: Re-check limits. If check_limits tells us to wait, we'll loop until it says it's okay to proceed
            while not self.check_limits():
                logging.info("Waiting for hourly limit reset before proceeding...")
                time.sleep(10)  # Small wait before re-checking limits

            logging.info(f"\n--- Processing Email {i}/{len(emails_to_send_final)} (Recipient: {email_addr}) ---")

            success = self.send_email(email_addr)  # Attempt to send the email

            if success:
                # Apply anti-spam delays after a successful send
                delay = random.uniform(MIN_DELAY, MAX_DELAY)
                logging.info(f"⏳ Anti-spam delay: Waiting {delay:.0f} seconds before the next email.")
                time.sleep(delay)

                # Apply batch breaks after every BATCH_SIZE emails
                if i % BATCH_SIZE == 0:
                    logging.info(
                        f"🔄 BATCH BREAK: Pausing for {BATCH_BREAK // 60} minutes after sending {BATCH_SIZE} emails.")
                    time.sleep(BATCH_BREAK)
            else:
                logging.warning("⚠️ Email failed to send. Applying short delay before attempting the next email.")
                time.sleep(random.uniform(5, 15))  # Short delay for failed emails to allow recovery

                # Implement a circuit breaker: if too many initial failures, stop the campaign
                if self.failed_count >= 5 and self.sent_count == 0 and i <= 10:
                    logging.critical(
                        "❌ Critical: Too many consecutive failures at the start of the campaign without any successful sends. "
                        "This indicates a persistent issue. Stopping campaign.")
                    break  # Exit the sending loop

        # 7. Generate and display the final campaign report
        logging.info(f"\n{'=' * 60}")
        logging.info("📊 CAMPAIGN COMPLETE - FINAL REPORT")
        logging.info(f"✅ Emails Successfully Sent: {self.sent_count}")
        logging.info(f"❌ Emails Failed to Send: {self.failed_count}")

        total_processed = self.sent_count + self.failed_count
        if total_processed > 0:
            success_rate = (self.sent_count / total_processed * 100)
            logging.info(f"📈 Overall Success Rate: {success_rate:.1f}%")
        else:
            logging.info("No emails were attempted during this campaign run.")

        if self.failed_emails_list:
            logging.warning("\n--- Details of Failed Emails (showing first 10 entries) ---")
            for failed_entry in self.failed_emails_list[:10]:
                logging.warning(
                    f"- Email: {failed_entry['email']}, Error: {failed_entry['error']}, Time: {failed_entry['timestamp']}")
            if len(self.failed_emails_list) > 10:
                logging.warning(
                    f"... and {len(self.failed_emails_list) - 10} more failed emails. Check the log file for the complete list.")
        else:
            logging.info("No individual email failures recorded.")

        logging.info(f"Campaign Started: {self.session_start.strftime('%Y-%m-%d %H:%M:%S')}")
        logging.info(f"Campaign Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logging.info("=" * 60)

        # Keep browser open until user presses Enter, then close it.
        input("\nPress Enter to close the Chrome browser and exit the program...")
        if self.driver:
            self.driver.quit()


# --- MAIN EXECUTION BLOCK ---
if __name__ == "__main__":
    # Display initial instructions and warnings to the user
    logging.info("🛡️ Welcome to the Roundcube Anti-Spam Email Automation Tool!")
    logging.info("--------------------------------------------------------")
    logging.warning("⚠️ IMPORTANT: Please ensure you have updated your ROUNDCUBE_URL, EMAIL, and PASSWORD variables")
    logging.warning("⚠️            at the top of the script with your correct Roundcube login details.")
    logging.info(f"Configured Sending Limits: Daily: {DAILY_LIMIT}, Hourly: {HOURLY_LIMIT}")
    logging.info(
        f"Configured Delays: {MIN_DELAY}-{MAX_DELAY} seconds between emails, {BATCH_BREAK / 60:.0f} minute batch breaks.")
    logging.info("This tool will open a Chrome browser and automate sending emails via your Roundcube webmail.")

    # Create an instance of the bot
    bot = AntiSpamEmailBot()

    # Get user confirmation to start the campaign
    confirm_start = input("\nAre you ready to start the email sending campaign? (y/N): ").lower().strip()
    if confirm_start == 'y':
        # You can optionally pass `max_emails=N` here (e.g., `bot.run_campaign(max_emails=3)`)
        # to test with a small number of emails first without using up all your daily limits.
        bot.run_campaign()
    else:
        logging.info("Campaign launch cancelled by the user.")