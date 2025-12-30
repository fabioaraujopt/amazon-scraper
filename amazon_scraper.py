"""
Amazon Product Scraper
======================
A powerful, configurable Amazon scraper using Playwright.
Supports filtering by delivery date, price, and size availability.

Usage:
    python amazon_scraper.py --url "https://amazon.es/s?k=..." --delivery-before 2025-01-12
    python amazon_scraper.py --url "..." --size 42 --category boots
"""

import asyncio
import argparse
import json
import re
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from playwright.async_api import async_playwright, Page, BrowserContext
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box

console = Console()


@dataclass
class Product:
    """Represents a scraped product."""
    title: str
    price: str
    price_value: Optional[float]
    rating: str
    delivery_info: str
    delivery_date: Optional[str]
    url: str
    asin: str
    can_deliver_before_target: bool
    category: Optional[str] = None
    size: Optional[str] = None
    available_sizes: Optional[List[str]] = None


class AmazonScraper:
    """
    A configurable Amazon product scraper.
    
    Args:
        headless: Run browser in headless mode (default: True)
        locale: Browser locale (default: 'en-ES')
        target_delivery_date: Filter products by delivery date
        browser_type: 'firefox', 'chromium', or 'webkit' (default: 'firefox')
    """
    
    def __init__(
        self,
        headless: bool = True,
        locale: str = 'en-ES',
        target_delivery_date: Optional[datetime] = None,
        browser_type: str = 'firefox'
    ):
        self.headless = headless
        self.locale = locale
        self.target_delivery_date = target_delivery_date.date() if target_delivery_date else None
        self.browser_type = browser_type
        self.browser = None
        self.context: Optional[BrowserContext] = None
        self._playwright = None
    
    async def __aenter__(self):
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def initialize(self):
        """Initialize the browser."""
        console.log("🔧 Initializing browser...")
        self._playwright = await async_playwright().start()
        
        browser_launcher = getattr(self._playwright, self.browser_type)
        self.browser = await browser_launcher.launch(headless=self.headless)
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
            locale=self.locale,
        )
        console.log(f"✓ Browser initialized ({self.browser_type})")
    
    async def close(self):
        """Close the browser."""
        if self.browser:
            await self.browser.close()
        if self._playwright:
            await self._playwright.stop()
        console.log("✗ Browser closed")
    
    async def _accept_cookies(self, page: Page):
        """Accept cookie consent dialog if present."""
        try:
            accept_btn = page.locator('#sp-cc-accept')
            if await accept_btn.count() > 0:
                await accept_btn.click()
                await page.wait_for_timeout(500)
                console.log("  Accepted cookie consent")
        except Exception:
            pass
    
    def _extract_asin(self, url: str) -> str:
        """Extract ASIN from Amazon URL."""
        match = re.search(r'/dp/([A-Z0-9]{10})', url)
        return match.group(1) if match else ""
    
    def _parse_price(self, price_text: str) -> Optional[float]:
        """Parse price string to float."""
        if not price_text or price_text == "Price not listed":
            return None
        # Remove currency symbols and convert
        cleaned = re.sub(r'[€$£\s]', '', price_text)
        cleaned = cleaned.replace('.', '').replace(',', '.')
        try:
            return float(cleaned)
        except ValueError:
            return None
    
    def _parse_delivery_date(self, delivery_info: str) -> Optional[datetime]:
        """Parse delivery date from delivery info text."""
        if not delivery_info:
            return None
        
        # Common date patterns
        patterns = [
            r'(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:\s+(\d{4}))?',
            r'(\d{1,2})\s+(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)(?:\s+(\d{4}))?',
            r'(\d{1,2})/(\d{1,2})(?:/(\d{4}))?',
        ]
        
        month_map = {
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
            'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'ago': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dic': 12,
        }
        
        for pattern in patterns:
            match = re.search(pattern, delivery_info, re.IGNORECASE)
            if match:
                groups = match.groups()
                try:
                    if len(groups) >= 2:
                        day = int(groups[0])
                        month = month_map.get(groups[1].lower(), int(groups[1]) if groups[1].isdigit() else None)
                        year = int(groups[2]) if groups[2] else datetime.now().year
                        if month:
                            return datetime(year, month, day)
                except (ValueError, TypeError):
                    continue
        
        return None
    
    async def scrape_search_page(
        self,
        url: str,
        max_pages: int = 1,
        apply_filters: Optional[Dict[str, str]] = None
    ) -> List[Product]:
        """
        Scrape products from an Amazon search results page.
        
        Args:
            url: Amazon search URL
            max_pages: Maximum number of pages to scrape (default: 1)
            apply_filters: Optional dict of filter names to apply (e.g., {'brand': 'Burton'})
        
        Returns:
            List of Product objects
        """
        all_products = []
        page = await self.context.new_page()
        
        try:
            console.log(f"🌐 Navigating to search page...")
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(2000)
            await self._accept_cookies(page)
            
            # Apply filters if specified
            if apply_filters:
                for filter_name, filter_value in apply_filters.items():
                    await self._apply_filter(page, filter_name, filter_value)
            
            for page_num in range(max_pages):
                if page_num > 0:
                    # Navigate to next page
                    next_btn = page.locator('a.s-pagination-next')
                    if await next_btn.count() > 0:
                        await next_btn.click()
                        await page.wait_for_load_state("domcontentloaded")
                        await page.wait_for_timeout(2000)
                    else:
                        break
                
                console.log(f"📦 Scraping page {page_num + 1}...")
                
                # Wait for product grid
                await page.wait_for_selector('div[data-component-type="s-search-result"]', timeout=10000)
                
                # Extract products
                products = await self._extract_products_from_page(page)
                all_products.extend(products)
                console.log(f"  Found {len(products)} products on page {page_num + 1}")
        
        except Exception as e:
            console.error(f"Error scraping search page: {e}")
        finally:
            await page.close()
        
        return all_products
    
    async def _apply_filter(self, page: Page, filter_name: str, filter_value: str):
        """Apply a filter on the search results page."""
        try:
            # Look for filter link containing the value
            filter_link = page.locator(f'a:has-text("{filter_value}")').first
            if await filter_link.count() > 0:
                await filter_link.click()
                await page.wait_for_load_state("networkidle")
                console.log(f"  Applied filter: {filter_name}={filter_value}")
        except Exception as e:
            console.log(f"  Could not apply filter {filter_name}: {e}")
    
    async def _extract_products_from_page(self, page: Page) -> List[Product]:
        """Extract all products from the current search results page."""
        products = []
        
        product_elements = await page.query_selector_all('div[data-component-type="s-search-result"]')
        
        for element in product_elements:
            try:
                # Extract basic info
                title_el = await element.query_selector('h2 a span, h2 span.a-text-normal')
                price_el = await element.query_selector('span.a-price span.a-offscreen, span.a-price-whole')
                rating_el = await element.query_selector('span.a-icon-alt')
                url_el = await element.query_selector('h2 a.a-link-normal')
                delivery_el = await element.query_selector('span.a-text-bold, span[aria-label*="delivery"]')
                
                title = await title_el.text_content() if title_el else "N/A"
                title = title.strip()
                
                price_text = await price_el.text_content() if price_el else "Price not listed"
                price_text = price_text.strip()
                
                rating = await rating_el.text_content() if rating_el else "N/A"
                rating = rating.split(" ")[0] if rating != "N/A" else "N/A"
                
                product_url = await url_el.get_attribute('href') if url_el else ""
                if product_url and not product_url.startswith("http"):
                    product_url = f"https://www.amazon.es{product_url}"
                
                delivery_info = await delivery_el.text_content() if delivery_el else "Unknown"
                delivery_info = delivery_info.strip()
                
                # Parse values
                asin = self._extract_asin(product_url)
                if asin:
                    product_url = f"https://www.amazon.es/dp/{asin}"
                
                price_value = self._parse_price(price_text)
                delivery_date = self._parse_delivery_date(delivery_info)
                
                # Check delivery date against target
                can_deliver = False
                if self.target_delivery_date and delivery_date:
                    can_deliver = delivery_date.date() <= self.target_delivery_date
                elif not self.target_delivery_date:
                    can_deliver = True
                
                products.append(Product(
                    title=title,
                    price=price_text,
                    price_value=price_value,
                    rating=rating,
                    delivery_info=delivery_info,
                    delivery_date=delivery_date.isoformat() if delivery_date else None,
                    url=product_url,
                    asin=asin,
                    can_deliver_before_target=can_deliver,
                ))
            
            except Exception as e:
                console.log(f"  Error extracting product: {e}")
                continue
        
        return products
    
    async def get_product_sizes(self, url: str) -> List[str]:
        """
        Get all available sizes for a product.
        
        Args:
            url: Product URL
        
        Returns:
            List of available sizes
        """
        page = await self.context.new_page()
        sizes = []
        
        try:
            await page.goto(url, wait_until="load", timeout=30000)
            await page.wait_for_timeout(2000)
            await self._accept_cookies(page)
            
            # Extract sizes from various sources
            sizes = await page.evaluate("""
                () => {
                    const sizes = new Set();
                    
                    // Dropdown options
                    const dropdown = document.querySelector('#native_dropdown_selected_size_name');
                    if (dropdown) {
                        dropdown.querySelectorAll('option').forEach(opt => {
                            const text = opt.textContent.trim();
                            if (text && !text.includes('Select')) sizes.add(text);
                        });
                    }
                    
                    // Size buttons in twister
                    const sizeSection = document.querySelector('#variation_size_name');
                    if (sizeSection) {
                        sizeSection.querySelectorAll('li span.a-size-base').forEach(el => {
                            const text = el.textContent.trim();
                            if (text) sizes.add(text);
                        });
                    }
                    
                    // Currently selected size
                    const selected = document.querySelector('.selection');
                    if (selected) sizes.add(selected.textContent.trim());
                    
                    return Array.from(sizes).filter(s => s.length < 20);
                }
            """)
        
        except Exception as e:
            console.log(f"Error getting sizes: {e}")
        finally:
            await page.close()
        
        return sizes
    
    async def check_size_availability(
        self,
        products: List[Product],
        target_size: str,
        size_patterns: Optional[List[str]] = None
    ) -> List[Product]:
        """
        Check which products have a specific size available.
        
        Args:
            products: List of products to check
            target_size: Target size to look for (e.g., "42", "M", "Large")
            size_patterns: Additional regex patterns to match the size
        
        Returns:
            List of products with the target size available
        """
        if size_patterns is None:
            size_patterns = [rf'\b{re.escape(target_size)}\b']
        
        matching_products = []
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task(f"Checking sizes...", total=len(products))
            
            for product in products:
                progress.update(task, description=f"Checking: {product.title[:40]}...")
                
                # Check title first
                title_match = any(re.search(p, product.title, re.IGNORECASE) for p in size_patterns)
                
                if title_match:
                    product.size = target_size
                    product.available_sizes = [target_size]
                    matching_products.append(product)
                else:
                    # Check product page
                    available_sizes = await self.get_product_sizes(product.url)
                    product.available_sizes = available_sizes
                    
                    size_match = any(
                        any(re.search(p, size, re.IGNORECASE) for p in size_patterns)
                        for size in available_sizes
                    )
                    
                    if size_match:
                        product.size = target_size
                        matching_products.append(product)
                
                progress.advance(task)
        
        return matching_products


def categorize_products(products: List[Product], categories: Dict[str, List[str]]) -> Dict[str, List[Product]]:
    """
    Categorize products based on keywords in their titles.
    
    Args:
        products: List of products to categorize
        categories: Dict mapping category name to list of keywords
                   e.g., {'boots': ['boot', 'bota'], 'bindings': ['binding', 'fixation']}
    
    Returns:
        Dict mapping category name to list of products
    """
    categorized = {cat: [] for cat in categories}
    categorized['other'] = []
    
    for product in products:
        title_lower = product.title.lower()
        matched = False
        
        for category, keywords in categories.items():
            if any(kw in title_lower for kw in keywords):
                product.category = category
                categorized[category].append(product)
                matched = True
                break
        
        if not matched:
            product.category = 'other'
            categorized['other'].append(product)
    
    return categorized


def display_products(products: List[Product], title: str = "Products"):
    """Display products in a formatted table."""
    if not products:
        console.print(f"[yellow]No products found for: {title}[/yellow]")
        return
    
    table = Table(title=title, box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("#", style="dim", width=3)
    table.add_column("Product", style="white", width=45)
    table.add_column("Price", style="green", width=12)
    table.add_column("Delivery", style="yellow", width=12)
    table.add_column("Size", width=12)
    
    for i, p in enumerate(products, 1):
        delivery = p.delivery_date[:10] if p.delivery_date else "Unknown"
        size = p.size or "N/A"
        table.add_row(str(i), p.title[:45], p.price, delivery, size)
    
    console.print(table)
    
    # Print URLs
    console.print("\n[dim]Links:[/dim]")
    for i, p in enumerate(products, 1):
        console.print(f"[dim]{i}. {p.url}[/dim]")


def save_results(products: List[Product], filename: str):
    """Save products to a JSON file."""
    data = [asdict(p) for p in products]
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    console.print(f"\n[dim]Results saved to {filename}[/dim]")


async def main():
    parser = argparse.ArgumentParser(
        description="Amazon Product Scraper - Scrape and filter Amazon products",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic search
  python amazon_scraper.py --url "https://amazon.es/s?k=laptop"
  
  # Filter by delivery date
  python amazon_scraper.py --url "..." --delivery-before 2025-01-15
  
  # Check for specific size
  python amazon_scraper.py --url "..." --size 42 --size-patterns "42" "UK 8" "US 9"
  
  # Categorize products
  python amazon_scraper.py --url "..." --categories '{"boots": ["boot"], "bindings": ["binding"]}'
        """
    )
    
    parser.add_argument('--url', '-u', required=True, help='Amazon search URL')
    parser.add_argument('--delivery-before', '-d', help='Filter by delivery date (YYYY-MM-DD)')
    parser.add_argument('--size', '-s', help='Target size to filter by')
    parser.add_argument('--size-patterns', nargs='+', help='Regex patterns to match size')
    parser.add_argument('--categories', '-c', help='JSON dict of categories and keywords')
    parser.add_argument('--max-pages', '-p', type=int, default=1, help='Maximum pages to scrape')
    parser.add_argument('--output', '-o', default='results.json', help='Output JSON file')
    parser.add_argument('--headless', action='store_true', default=True, help='Run in headless mode')
    parser.add_argument('--no-headless', action='store_false', dest='headless', help='Run with visible browser')
    
    args = parser.parse_args()
    
    # Parse delivery date
    target_date = None
    if args.delivery_before:
        target_date = datetime.strptime(args.delivery_before, '%Y-%m-%d')
    
    # Parse categories
    categories = None
    if args.categories:
        categories = json.loads(args.categories)
    
    console.print(Panel(
        f"[bold cyan]Amazon Product Scraper[/bold cyan]\n"
        f"[dim]URL: {args.url[:60]}...[/dim]\n"
        f"[dim]Delivery before: {args.delivery_before or 'Any'}[/dim]\n"
        f"[dim]Size filter: {args.size or 'None'}[/dim]",
        box=box.DOUBLE
    ))
    
    async with AmazonScraper(
        headless=args.headless,
        target_delivery_date=target_date
    ) as scraper:
        # Scrape products
        products = await scraper.scrape_search_page(args.url, max_pages=args.max_pages)
        console.print(f"\n✓ Found {len(products)} products total")
        
        # Filter by delivery date
        if target_date:
            products = [p for p in products if p.can_deliver_before_target]
            console.print(f"✓ {len(products)} can be delivered before {args.delivery_before}")
        
        # Categorize if specified
        if categories:
            categorized = categorize_products(products, categories)
            for cat, cat_products in categorized.items():
                if cat_products:
                    display_products(cat_products, f"{cat.upper()} ({len(cat_products)})")
        
        # Check size availability if specified
        if args.size:
            patterns = args.size_patterns or [rf'\b{re.escape(args.size)}\b']
            products = await scraper.check_size_availability(products, args.size, patterns)
            console.print(f"✓ {len(products)} have size {args.size} available")
        
        # Display and save results
        if not categories:
            display_products(products, f"Results ({len(products)})")
        
        save_results(products, args.output)
        
        console.print(Panel(
            f"[bold green]✓ Scraping complete![/bold green]\n"
            f"Total products: {len(products)}\n"
            f"Results saved to: {args.output}",
            box=box.ROUNDED
        ))


if __name__ == "__main__":
    asyncio.run(main())
