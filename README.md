# Amazon Product Scraper

A powerful, configurable Amazon product scraper built with Playwright. Supports filtering by delivery date, price, size availability, and product categorization.

## Features

- **Search Scraping**: Scrape products from Amazon search results
- **Delivery Filtering**: Filter products by delivery date
- **Size Checking**: Check available sizes on product pages
- **Product Categorization**: Categorize products by keywords
- **Multi-page Support**: Scrape multiple pages of results
- **Export**: Save results to JSON

## Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/amazon-scraper.git
cd amazon-scraper

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install firefox
```

## Requirements

- Python 3.8+
- Playwright
- Rich (for pretty console output)

## Usage

### Command Line Interface

```bash
# Basic search
python amazon_scraper.py --url "https://amazon.es/s?k=laptop"

# Filter by delivery date
python amazon_scraper.py --url "https://amazon.es/s?k=shoes" --delivery-before 2025-01-15

# Check for specific size
python amazon_scraper.py --url "https://amazon.es/s?k=boots" --size 42 --size-patterns "42" "UK 8" "US 9"

# Categorize products
python amazon_scraper.py --url "https://amazon.es/s?k=snowboard" \
  --categories '{"boots": ["boot", "bota"], "bindings": ["binding", "fixation"]}'

# Scrape multiple pages
python amazon_scraper.py --url "https://amazon.es/s?k=laptop" --max-pages 3

# Run with visible browser (for debugging)
python amazon_scraper.py --url "..." --no-headless
```

### CLI Arguments

| Argument | Short | Description |
|----------|-------|-------------|
| `--url` | `-u` | Amazon search URL (required) |
| `--delivery-before` | `-d` | Filter by delivery date (YYYY-MM-DD) |
| `--size` | `-s` | Target size to filter by |
| `--size-patterns` | | Regex patterns to match size |
| `--categories` | `-c` | JSON dict of categories and keywords |
| `--max-pages` | `-p` | Maximum pages to scrape (default: 1) |
| `--output` | `-o` | Output JSON file (default: results.json) |
| `--headless` | | Run in headless mode (default) |
| `--no-headless` | | Run with visible browser |

### Python API

```python
import asyncio
from amazon_scraper import AmazonScraper, categorize_products, display_products

async def main():
    # Initialize scraper with target delivery date
    from datetime import datetime
    target_date = datetime(2025, 1, 15)
    
    async with AmazonScraper(
        headless=True,
        target_delivery_date=target_date
    ) as scraper:
        # Scrape products
        products = await scraper.scrape_search_page(
            "https://amazon.es/s?k=snowboard+boots",
            max_pages=2
        )
        
        # Filter by delivery date
        deliverable = [p for p in products if p.can_deliver_before_target]
        
        # Categorize products
        categories = {
            'boots': ['boot', 'bota', 'stiefel'],
            'bindings': ['binding', 'fixation', 'bindung']
        }
        categorized = categorize_products(deliverable, categories)
        
        # Check size availability
        boots = categorized['boots']
        size_42_boots = await scraper.check_size_availability(
            boots,
            target_size="42",
            size_patterns=[r'\b42\b', r'\bUK\s*8\b', r'\bUS\s*9\b']
        )
        
        # Display results
        display_products(size_42_boots, "Boots in Size 42")

asyncio.run(main())
```

## Output Format

Results are saved as JSON with the following structure:

```json
[
  {
    "title": "Product Name",
    "price": "€199.99",
    "price_value": 199.99,
    "rating": "4.5",
    "delivery_info": "Delivery by 5 Jan",
    "delivery_date": "2025-01-05",
    "url": "https://amazon.es/dp/B0XXXXXXXX",
    "asin": "B0XXXXXXXX",
    "can_deliver_before_target": true,
    "category": "boots",
    "size": "42",
    "available_sizes": ["40", "41", "42", "43", "44"]
  }
]
```

## Examples

### Example 1: Find Burton Step On Boots in Size 42

```bash
python amazon_scraper.py \
  --url "https://amazon.es/s?k=Burton+Step+On" \
  --delivery-before 2025-01-12 \
  --categories '{"boots": ["boot", "bota"], "bindings": ["binding"]}' \
  --size 42 \
  --size-patterns "42" "UK 8" "US 9" "Mondo 27" \
  --output burton_results.json
```

### Example 2: Find Laptops Under Delivery Deadline

```bash
python amazon_scraper.py \
  --url "https://amazon.es/s?k=laptop+gaming" \
  --delivery-before 2025-01-20 \
  --max-pages 2 \
  --output laptops.json
```

## Notes

- Amazon may block or rate-limit requests. The scraper uses Firefox by default for better compatibility.
- For best results, use the `--no-headless` flag to debug issues.
- Respect Amazon's Terms of Service and robots.txt.
- This tool is for personal/educational use only.

## License

MIT License - See [LICENSE](LICENSE) for details.
