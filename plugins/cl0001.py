from datetime import datetime
from zoneinfo import ZoneInfo

from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait


def scrape():
    today = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y/%m/%d")
    opts = webdriver.ChromeOptions()
    opts.add_argument("--headless")
    opts.page_load_strategy = "eager"
    with webdriver.Chrome(options=opts) as browser:
        browser.set_page_load_timeout(45)
        browser.get("https://usergroups.tableau.com/events/#/list")
        data = WebDriverWait(browser, 45).until(lambda driver: driver.execute_script("""
          return Array.from(document.querySelectorAll("a[href*='/events/details/']")).map(a=>{
            const panel=a.closest(".panel-picture-content") || a.closest("article") || a.parentElement;
            const title=panel.querySelector('.general-body--color,h2,h3,h4')?.innerText ||
              a.querySelector('h2,h3,h4')?.innerText || a.innerText;
            return [a.href.split('?')[0].split('#')[0], (title||'').trim(),
                    panel.querySelector('.date,time')?.innerText || ''];
          }).filter(row=>row[1].length>0);
        """) or False)
    events = {}
    for url, title, date in data:
        if title.lower() in ('view details', 'learn more', 'details'):
            continue
        events.setdefault(url, dict(URL=url, コメントjp=" ".join(title.split()), 日付=today, date=date))
    if not events:
        raise ValueError("No event titles extracted")
    return list(events.values())[:5]
