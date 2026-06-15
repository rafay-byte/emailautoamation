from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import pandas as pd
import time
import random
import logging
from urllib.parse import quote
import os
import requests
import zipfile
import platform

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def get_chrome_version():
    """Get installed Chrome version"""
    try:
        if platform.system() == "Windows":
            import winreg
            reg_path = r"SOFTWARE\Google\Chrome\BLBeacon"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                version, _ = winreg.QueryValueEx(key, "version")
                return version
        else:
            # For Mac/Linux
            import subprocess
            result = subprocess.run(['google-chrome', '--version'], capture_output=True, text=True)
            return result.stdout.split()[-1]
    except:
        return None


def download_chromedriver(version):
    """Download compatible ChromeDriver"""
    try:
        # Get major version
        major_version = version.split('.')[0]

        # ChromeDriver download URL
        url = f"https://chromedriver.storage.googleapis.com/LATEST_RELEASE_{major_version}"
        response = requests.get(url)

        if response.status_code == 200:
            driver_version = response.text.strip()

            # Download ChromeDriver
            system = platform.system().lower()
            if system == "windows":
                driver_url = f"https://chromedriver.storage.googleapis.com/{driver_version}/chromedriver_win32.zip"
            elif system == "darwin":
                driver_url = f"https://chromedriver.storage.googleapis.com/{driver_version}/chromedriver_mac64.zip"
            else:
                driver_url = f"https://chromedriver.storage.googleapis.com/{driver_version}/chromedriver_linux64.zip"

            # Download and extract
            driver_zip = requests.get(driver_url)
            with open("chromedriver.zip", "wb") as f:
                f.write(driver_zip.content)

            with zipfile.ZipFile("chromedriver.zip", 'r') as zip_ref:
                zip_ref.extractall(".")

            os.remove("chromedriver.zip")

            # Make executable on Unix systems
            if system != "windows":
                os.chmod("chromedriver", 0o755)

            logger.info(f"Downloaded ChromeDriver version {driver_version}")
            return True

    except Exception as e:
        logger.error(f"Failed to download ChromeDriver: {str(e)}")
        return False


class GoogleMapsBusinessScraper:
    def __init__(self, headless=False):
        self.setup_driver(headless)
        self.results = []

    def setup_driver(self, headless):
        """Setup Chrome driver with optimized options and auto-update"""
        # Check Chrome version and download compatible driver if needed
        chrome_version = get_chrome_version()
        if chrome_version:
            logger.info(f"Detected Chrome version: {chrome_version}")

        options = webdriver.ChromeOptions()
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-plugins")
        options.add_argument("--disable-images")  # Speed up loading

        if headless:
            options.add_argument("--headless")

        try:
            # Try to use local ChromeDriver first
            if os.path.exists("chromedriver.exe") or os.path.exists("chromedriver"):
                driver_path = "chromedriver.exe" if os.path.exists("chromedriver.exe") else "chromedriver"
                from selenium.webdriver.chrome.service import Service
                service = Service(driver_path)
                self.driver = webdriver.Chrome(service=service, options=options)
            else:
                self.driver = webdriver.Chrome(options=options)

        except Exception as e:
            logger.error(f"ChromeDriver setup failed: {str(e)}")
            # Try to download compatible driver
            if chrome_version and download_chromedriver(chrome_version):
                try:
                    driver_path = "chromedriver.exe" if platform.system() == "Windows" else "chromedriver"
                    from selenium.webdriver.chrome.service import Service
                    service = Service(driver_path)
                    self.driver = webdriver.Chrome(service=service, options=options)
                except:
                    raise Exception("Failed to setup ChromeDriver even after download")
            else:
                raise Exception("Could not setup ChromeDriver")

        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        self.wait = WebDriverWait(self.driver, 15)

    def search_business(self, query, max_results=50):
        """Search for businesses with improved scrolling and data extraction"""
        try:
            # Encode query for URL
            encoded_query = quote(query)
            url = f"https://www.google.com/maps/search/{encoded_query}"

            logger.info(f"Searching for: {query}")
            self.driver.get(url)

            # Wait for results to load
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[role='feed']")))
            time.sleep(5)

            # Get all business listing URLs with improved scrolling
            listing_urls = self._scroll_and_collect_listings(max_results)

            logger.info(f"Found {len(listing_urls)} business listings")

            # Extract data from each listing using direct URLs
            for i, listing_url in enumerate(listing_urls):
                if i >= max_results:
                    break

                try:
                    business_data = self._extract_business_data_from_url(listing_url, i + 1)
                    if business_data and business_data['name']:
                        self.results.append(business_data)
                        logger.info(f"Extracted data for: {business_data['name']}")

                    # Random delay to avoid detection
                    time.sleep(random.uniform(2, 4))

                except Exception as e:
                    logger.error(f"Error extracting data from listing {i + 1}: {str(e)}")
                    continue

        except Exception as e:
            logger.error(f"Error during search: {str(e)}")

        return self.results

    def _scroll_and_collect_listings(self, max_results):
        """Improved scrolling to load more results with better element handling"""
        listing_urls = []
        last_count = 0
        no_change_count = 0

        while len(listing_urls) < max_results and no_change_count < 5:
            # Scroll down in the feed
            try:
                feed = self.driver.find_element(By.CSS_SELECTOR, "div[role='feed']")
                self.driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", feed)
                time.sleep(3)

                # Get current listings and extract their URLs to avoid stale elements
                current_listings = self.driver.find_elements(By.CSS_SELECTOR, "div[role='feed'] a[href*='place/']")
                current_urls = []

                for listing in current_listings:
                    try:
                        url = listing.get_attribute('href')
                        if url and url not in listing_urls:
                            current_urls.append(url)
                    except:
                        continue

                if len(current_urls) == last_count:
                    no_change_count += 1
                else:
                    no_change_count = 0
                    listing_urls.extend([url for url in current_urls if url not in listing_urls])
                    last_count = len(listing_urls)

                logger.info(f"Collected {len(listing_urls)} unique listings so far...")

            except Exception as e:
                logger.error(f"Error during scrolling: {str(e)}")
                break

        return listing_urls[:max_results]

    def _extract_business_data_from_url(self, business_url, index):
        """Extract comprehensive business data from direct URL"""
        try:
            # Navigate directly to business page
            self.driver.get(business_url)
            time.sleep(4)

            # Wait for business details to load
            try:
                self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "h1")))
            except TimeoutException:
                logger.warning(f"Timeout waiting for business page to load: {business_url}")
                return None

            business_data = {
                'name': self._safe_extract_text('h1'),
                'rating': self._extract_rating(),
                'review_count': self._extract_review_count(),
                'category': self._extract_category(),
                'phone': self._extract_phone(),
                'website': self._extract_website(),
                'address': self._extract_address(),
                'hours': self._extract_hours(),
                'price_range': self._extract_price_range(),
                'description': self._extract_description(),
                'image_url': self._extract_image_url(),
                'google_maps_url': business_url
            }

            return business_data

        except Exception as e:
            logger.error(f"Error extracting business data from URL {business_url}: {str(e)}")
            return None

    def _safe_extract_text(self, selector, timeout=3):
        """Safely extract text from element"""
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selector))
            )
            return element.text.strip()
        except:
            return ""

    def _extract_rating(self):
        """Extract business rating"""
        selectors = [
            "span.ceNzKf",
            "div.F7nice > span",
            "span[aria-label*='stars']",
            "div[jscontroller] span:first-child"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                text = element.get_attribute("aria-label") or element.text
                # Extract numeric rating
                import re
                rating_match = re.search(r'(\d+\.?\d*)', text)
                if rating_match:
                    return rating_match.group(1)
            except:
                continue
        return ""

    def _extract_review_count(self):
        """Extract number of reviews"""
        selectors = [
            "span.RDApEe",
            "button[jsaction*='reviews'] span",
            "a[data-value='Reviews'] span",
            "span:contains('reviews')"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                text = element.text
                # Extract numbers and remove parentheses
                import re
                review_match = re.search(r'(\d+)', text.replace('(', '').replace(')', ''))
                if review_match:
                    return review_match.group(1)
            except:
                continue
        return ""

    def _extract_category(self):
        """Extract business category"""
        selectors = [
            "button[jsaction*='category']",
            "span.DkEaL",
            "div.fontBodyMedium button",
            "button[data-value='Category']"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                return element.text.strip()
            except:
                continue
        return ""

    def _extract_phone(self):
        """Extract phone number"""
        selectors = [
            "button[data-item-id*='phone']",
            "button[aria-label*='Phone']",
            "a[href^='tel:']",
            "span[data-phone]"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                aria_label = element.get_attribute("aria-label")
                href = element.get_attribute("href")

                if aria_label and "Phone:" in aria_label:
                    return aria_label.replace("Phone: ", "").strip()
                elif href and href.startswith("tel:"):
                    return href.replace("tel:", "").strip()
                else:
                    return element.text.strip()
            except:
                continue
        return ""

    def _extract_website(self):
        """Extract website URL"""
        selectors = [
            "a[data-item-id='authority']",
            "a[aria-label*='Website']",
            "button[data-item-id*='authority'] + div a",
            "a[href^='http']:not([href*='google']):not([href*='maps'])"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                href = element.get_attribute("href")
                if href and not any(x in href for x in ['google', 'maps', 'facebook']):
                    return href
            except:
                continue
        return ""

    def _extract_address(self):
        """Extract full address"""
        selectors = [
            "button[data-item-id='address']",
            "button[aria-label*='Address']",
            "div[data-item-id='address']",
            "span[data-item-id='address']"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                aria_label = element.get_attribute("aria-label")
                if aria_label and "Address:" in aria_label:
                    return aria_label.replace("Address: ", "").strip()
                else:
                    return element.text.strip()
            except:
                continue
        return ""

    def _extract_hours(self):
        """Extract business hours"""
        selectors = [
            "div.OqCZI",
            "table.eK4R0e tr td",
            "div[data-item-id='oh'] div",
            "div.t39EBf"
        ]

        for selector in selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    hours_text = []
                    for elem in elements[:7]:  # Max 7 days
                        text = elem.text.strip()
                        if text and len(text) > 2:
                            hours_text.append(text)
                    return "; ".join(hours_text) if hours_text else ""
            except:
                continue
        return ""

    def _extract_description(self):
        """Extract business description"""
        selectors = [
            "div[data-value='Description']",
            "div.WeS02d",
            "div.PYvSYb",
            "span.fontBodyMedium"
        ]

        for selector in selectors:
            try:
                element = self.driver.find_element(By.CSS_SELECTOR, selector)
                text = element.text.strip()
                if len(text) > 20:  # Only meaningful descriptions
                    return text
            except:
                continue
        return ""

    def _extract_price_range(self):
        """Extract price range"""
        try:
            price_element = self.driver.find_element(By.CSS_SELECTOR, "span.mgr77e")
            return price_element.text.strip()
        except:
            return ""

    def _extract_image_url(self):
        """Extract main business image URL"""
        try:
            img_element = self.driver.find_element(By.CSS_SELECTOR, "img[decoding='async']")
            return img_element.get_attribute("src")
        except:
            return ""

    def save_to_excel(self, filename='business_data.xlsx'):
        """Save results to Excel with formatting"""
        if not self.results:
            logger.warning("No data to save")
            return

        df = pd.DataFrame(self.results)

        # Clean and format data
        df = df.fillna('')
        df = df.replace('', 'N/A')

        # Reorder columns
        column_order = ['name', 'rating', 'review_count', 'category', 'phone',
                        'website', 'address', 'hours', 'price_range', 'description',
                        'image_url', 'google_maps_url']
        df = df.reindex(columns=column_order)

        # Save to Excel
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Businesses', index=False)

            # Auto-adjust column widths
            worksheet = writer.sheets['Businesses']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter

                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass

                adjusted_width = min(max_length + 2, 50)  # Cap at 50 characters
                worksheet.column_dimensions[column_letter].width = adjusted_width

        logger.info(f"✅ Data saved to {filename} - {len(self.results)} businesses extracted")

    def close(self):
        """Close the browser"""
        if hasattr(self, 'driver'):
            self.driver.quit()


# === TRENDING BUSINESS CATEGORIES ===
TRENDING_SEARCHES = [
    # Home Services (High demand)
    "solar panel installers",
    "home security systems",
    "smart home installation",
    "HVAC contractors",
    "roofing contractors",
    "plumbers",
    "electricians",

    # Health & Wellness (Growing market)
    "medical marijuana dispensaries",
    "mental health counselors",
    "physical therapy clinics",
    "urgent care centers",
    "dental implant specialists",
    "IV therapy clinics",

    # Tech Services (High value)
    "computer repair shops",
    "web design agencies",
    "digital marketing agencies",
    "cybersecurity consultants",
    "app development companies",

    # Food & Beverage (Always popular)
    "food trucks",
    "craft breweries",
    "bubble tea shops",
    "ghost kitchens",
    "specialty coffee roasters",

    # Fitness & Beauty (Evergreen)
    "fitness studios",
    "nail salons",
    "barbershops",
    "massage therapy",
    "yoga studios",

    # Professional Services (B2B)
    "business consultants",
    "accounting firms",
    "law firms",
    "real estate agents",
    "insurance agencies"
]


def main():
    """Main function to run the scraper"""
    scraper = GoogleMapsBusinessScraper()

    try:
        # You can modify these parameters
        city = "New York"  # Change to your target city
        service = "solar panel installers"  # Choose from TRENDING_SEARCHES or use custom
        query = f"{service} in {city}"
        max_results = 30  # Adjust based on your needs

        # Run the search
        results = scraper.search_business(query, max_results)

        # Save results
        filename = f"{service.replace(' ', '_')}_{city.replace(' ', '_')}.xlsx"
        scraper.save_to_excel(filename)

        # Print summary
        print(f"\n📊 SCRAPING SUMMARY")
        print(f"Query: {query}")
        print(f"Results found: {len(results)}")
        print(f"File saved: {filename}")

        if results:
            print(f"\n🏢 SAMPLE RESULTS:")
            for i, business in enumerate(results[:3]):  # Show first 3
                print(f"{i + 1}. {business['name']} - {business['rating']} stars - {business['phone']}")

    except Exception as e:
        logger.error(f"Error in main execution: {str(e)}")

    finally:
        scraper.close()


if __name__ == "__main__":
    main()