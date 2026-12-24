"""Read-only Tableau adapter. No Sheets, posting or OAuth code."""
import json

PREFIX = "https://usergroups.tableau.com/events/details/"

def feed(max_pages):
    from selenium import webdriver
    from selenium.webdriver.support.ui import WebDriverWait
    opts = webdriver.ChromeOptions()
    opts.add_argument("--headless")
    opts.page_load_strategy = "eager"
    with webdriver.Chrome(options=opts) as driver:
        driver.set_page_load_timeout(35)
        driver.get("https://usergroups.tableau.com/events/#/list")
        urls = WebDriverWait(driver, 40).until(lambda b: b.execute_script("""
          return Array.from(new Set(Array.from(document.querySelectorAll("a[href*='/events/details/']"),
            a=>a.href.split('?')[0].split('#')[0])));
        """))
        for url in urls[:max_pages]:
            if not url.startswith(PREFIX):
                continue
            driver.get(url)
            if driver.current_url.rstrip("/") != url.rstrip("/"):
                continue
            scripts = driver.execute_script("""
              return Array.from(document.querySelectorAll('script[type="application/ld+json"]'),s=>s.textContent)
            """)
            for script in scripts:
                try:
                    obj = json.loads(script)
                except ValueError:
                    continue
                for event in obj if isinstance(obj,list) else [obj]:
                    if isinstance(event,dict) and event.get("startDate") and event.get("name"):
                        yield url,event
