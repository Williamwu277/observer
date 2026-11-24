from urllib.parse import urljoin

from strategies.simple_scrape import SimpleScrapeConfig, simple_scrape


config = SimpleScrapeConfig(
    company_name="shopify",
    # The microsite's application buttons use abbreviated titles (SWE/MLE).
    # The careers board provides full titles for the shared internship filters.
    base_url="https://www.shopify.com/careers",
    jobs_selector="#find-your-quest a[data-component-name='job-row']",
    url_selector=":scope",
    title_selector="h3",
    more_jobs_selector="#find-your-quest button:has-text('Load more')",
    link_augmentation=lambda url: urljoin("https://www.shopify.com", url),
)

strategy = simple_scrape
