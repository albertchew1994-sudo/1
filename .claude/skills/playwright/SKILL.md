---
name: playwright
description: Browser automation with Playwright — open pages, click, fill forms, log in, scrape rendered (JavaScript) content, take full-page or element screenshots, record PDFs, and test web flows. Use when the user asks to "open this site", "take a screenshot", "check my landing page on mobile", "fill this form", "scrape a page that needs JavaScript", or "test this web flow".
---

# Playwright

Drive a real Chromium browser by writing a short Playwright script, running it, and reading
the output (text, JSON, screenshots).

## Setup (once)

```bash
pip install playwright && python3 -m playwright install chromium     # Python
# or
npm i -D playwright && npx playwright install chromium               # Node
```

In a Claude Code cloud session Chromium and Playwright are already installed: do not reinstall.

Optional: the official Playwright MCP server gives Claude point-and-click browser tools
without writing scripts. Add it yourself with:

```bash
claude mcp add playwright -- npx -y @playwright/mcp@latest
```

## Workflow

1. Write the script to a scratch file (not into the user's project), e.g. `/tmp/pw_task.py`.
2. Run it headless. Print results as JSON; save screenshots as PNG and look at them.
3. Report what you found; send screenshots the user should see.

## Template (Python)

```python
import asyncio, json, sys
from playwright.async_api import async_playwright

URL = sys.argv[1]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1366, "height": 900}, device_scale_factor=2)
        await page.goto(URL, wait_until="networkidle", timeout=60_000)
        data = {
            "title": await page.title(),
            "h1": await page.locator("h1").all_inner_texts(),
            "ctas": await page.locator("a, button").filter(has_text="").all_inner_texts(),
        }
        await page.screenshot(path="/tmp/desktop.png", full_page=True)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        await browser.close()

asyncio.run(main())
```

## Recipes

| Task | How |
|---|---|
| Mobile view | `ctx = await browser.new_context(**p.devices["iPhone 14"])` then `ctx.new_page()` |
| Click / type | `await page.get_by_role("button", name="Sign up").click()`, `await page.get_by_label("Email").fill("a@b.com")` |
| Wait for content | `await page.wait_for_selector(".results")` or `await expect(locator).to_be_visible()` |
| Element screenshot | `await page.locator("#pricing").screenshot(path="pricing.png")` |
| PDF | `await page.pdf(path="page.pdf", format="A4")` |
| Infinite scroll | loop `await page.mouse.wheel(0, 4000); await page.wait_for_timeout(1000)` until count stops growing |
| Network data | `page.on("response", handler)` and read `await resp.json()` for XHR APIs (often cleaner than parsing HTML) |
| Logged-in pages | `await ctx.storage_state(path="state.json")` once, then `browser.new_context(storage_state="state.json")` |

## Rules

- Prefer role/label/text locators over brittle CSS paths.
- Respect robots.txt, site terms and rate limits; add small delays when crawling many pages.
- Never type the user's passwords into scripts or commit `state.json` / cookies to git.
- If a site blocks automation or shows a CAPTCHA, stop and tell the user instead of evading it.
- Pairs well with `open-seo`, `cro` and `competitors`: screenshot pages before auditing them.
