"""Browser click-through of every feature. Needs: pip install playwright && playwright install chromium
Start the app first (a fresh database is best):  DB_PATH=/tmp/e2e.db uvicorn app.main:app --port 8777
Run:  python tests/e2e_browser.py            (BASE_URL and OUT_DIR can be overridden with env vars)"""
import os, sys, tempfile
from playwright.sync_api import sync_playwright

SP = os.environ.get("OUT_DIR") or tempfile.mkdtemp(prefix="briefforge-e2e-")
BASE = os.environ.get("BASE_URL", "http://localhost:8777")
from reportlab.pdfgen import canvas
_c = canvas.Canvas(SP + "/rfp.pdf")
for _i, _ln in enumerate(["Request for a customer portal", "We want a website where our dealers can place orders online and pay by UPI.",
                          "Admins must approve new dealers. We expect 300 dealers in the first year.",
                          "Something modern and easy to use, like Amazon.", "Budget is around Rs 4 lakh. Go live by 30 April."]):
    _c.drawString(60, 800 - 18 * _i, _ln)
_c.save()
errors, steps = [], []


def ok(name, cond, extra=""):
    steps.append((name, bool(cond), extra))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1400, "height": 1000}, device_scale_factor=1)
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("PAGEERROR " + str(e)))
    page.goto(BASE)
    page.wait_for_selector("#sample option:nth-child(5)", state="attached")

    # categories include E-Commerce
    opts = page.eval_on_selector_all("#ptype option", "els => els.map(e => e.textContent)")
    ok("project types include E-Commerce", any("E-Commerce" in o for o in opts), str(opts))

    # --- PDF upload
    page.set_input_files("#file", SP + "/rfp.pdf")
    page.wait_for_function("document.querySelector('#raw').value.includes('dealers')")
    ok("PDF text lands in the box", "300 dealers" in page.input_value("#raw"))
    ok("upload status shows pages", "1 page" in page.inner_text("#upload-status"), page.inner_text("#upload-status"))
    page.click("#analyze")
    page.wait_for_selector("#result:not([hidden])")
    page.wait_for_function("document.querySelector('#save-status').textContent.startsWith('Saved')")
    ok("analysis from PDF shows a requirement", "dealers" in page.inner_text("#col-req"))
    ok("autosaved after analyze", "Saved" in page.inner_text("#save-status"))
    ok("history has v1", page.locator("#hist-list .ver-row").count() == 1)
    page.screenshot(path=SP + "/s1_workspace.png", full_page=True)

    # --- answer a question -> score changes -> autosave (no new version)
    s0 = page.inner_text("#score-num")
    page.fill('#col-q input[data-input="qans"] >> nth=0', "Phone OTP")
    page.dispatch_event('#col-q input[data-input="qans"] >> nth=0', "change")
    page.wait_for_function(f"document.querySelector('#score-num').textContent !== '{s0}'")
    ok("score updates after answering", page.inner_text("#score-num") != s0, f"{s0} -> {page.inner_text('#score-num')}")
    page.wait_for_function("document.querySelector('#save-status').textContent.startsWith('Saved')", timeout=8000)

    # --- merge a reply -> new version + diff
    page.fill("#reply", "Our budget is Rs 4 lakh. We need it live by 30 April. Deliveries go via Delhivery. About 300 users.")
    page.click("#merge")
    page.wait_for_function("document.querySelectorAll('#hist-list .ver-row').length === 2", timeout=10000)
    ok("merge created version 2", True)
    page.wait_for_selector("#hist-diff .diff-head .delta")
    ok("diff shown automatically", "→" in page.inner_text("#hist-diff"), page.inner_text("#hist-diff .diff-head")[:60])
    page.screenshot(path=SP + "/s2_history.png", full_page=True)

    # --- save a labelled version, restore v1
    page.fill("#proj-title", "Dealer portal brief")
    page.fill('#col-req .add input', "Dealers can download invoices")
    page.click('#col-req button[data-act="add-req"]')
    page.wait_for_function("document.querySelector('#col-req').innerText.includes('download invoices')")
    page.wait_for_function("document.querySelector('#save-status').textContent.startsWith('Saved')", timeout=8000)
    page.fill("#ver-label", "Before sending to client")
    page.click('#history-card button[data-act="save-version"]')
    page.wait_for_function("document.querySelectorAll('#hist-list .ver-row').length === 3", timeout=8000)
    ok("manual labelled version saved", "Before sending to client" in page.inner_text("#hist-list"))
    page.click('#hist-list .ver-row:last-child button[data-act="restore"]')  # oldest row is last (list is newest-first)
    page.wait_for_function("document.querySelectorAll('#hist-list .ver-row').length === 4", timeout=8000)
    ok("restore adds a version, keeps history", "Restored from v1" in page.inner_text("#hist-list"))

    # --- checklist customisation
    page.click("#chk-edit summary")
    page.wait_for_selector('#chk-body input[data-input="chk-toggle"]')
    gap_label = page.inner_text("#col-unclear .item.m b >> nth=0")
    n_missing_before = page.locator("#col-unclear .item.m").count()
    row = page.locator("#chk-body label.chk-row", has_text=gap_label).first
    row.locator("input").uncheck()
    page.wait_for_function(f"document.querySelectorAll('#col-unclear .item.m').length === {n_missing_before - 1}")
    ok("switching off an item removes its gap", gap_label not in page.inner_text("#col-unclear"), gap_label)
    page.fill("#cu-label", "Accessibility (WCAG)")
    page.fill("#cu-kw", "wcag, accessib")
    page.select_option("#cu-pri", "High")
    page.click('button[data-act="add-custom"]')
    page.wait_for_function("document.querySelector('#col-unclear').innerText.includes('Accessibility')")
    ok("custom checklist item shows as a gap", True)
    ok("custom question appears", "Can you tell us about: Accessibility" in page.inner_text("#col-q"))
    page.screenshot(path=SP + "/s3_checklist.png", full_page=True)

    # --- share link
    page.click('button[data-act="share"]')
    page.wait_for_selector("#share-box:not([hidden])")
    url = page.input_value("#share-url")
    ok("share link generated", "/s/" in url, url)

    # --- My briefs drawer
    page.click('button[data-act="open-drawer"]')
    page.wait_for_selector("#drawer-list .proj-card")
    ok("My briefs lists the project", page.locator("#drawer-list .proj-card").count() == 1 and "shared" in page.inner_text("#drawer-list"))
    page.screenshot(path=SP + "/s4_drawer.png")
    page.keyboard.press("Escape")

    # --- reload restores everything
    page.reload()
    page.wait_for_selector("#result:not([hidden])")
    page.wait_for_function("document.querySelectorAll('#hist-list .ver-row').length === 4", timeout=8000)
    ok("reload restores brief + history from server", True)

    # --- read-only share view in a brand-new browser context (no owner key)
    ctx2 = br.new_context(viewport={"width": 1400, "height": 1000})
    pg2 = ctx2.new_page()
    errs2 = []
    pg2.on("pageerror", lambda e: errs2.append(str(e)))
    pg2.on("console", lambda m: errs2.append(m.text) if m.type == "error" else None)
    pg2.goto(url)
    pg2.wait_for_selector("#result:not([hidden])")
    pg2.wait_for_selector("#hist-diff .diff-head")
    ok("shared page shows read-only banner", "Read-only" in pg2.inner_text("#ro-banner"))
    ok("shared page hides editing UI", not pg2.locator("#input-card").is_visible() and not pg2.locator("#reply-card").is_visible()
       and not pg2.locator('button[data-act="share"]').is_visible() and pg2.locator("#col-req button.x:visible").count() == 0)
    ok("shared page cannot edit text", pg2.get_attribute("#goal", "contenteditable") == "false")
    ok("shared page shows history", pg2.locator("#hist-list .ver-row").count() == 4)
    ok("shared page has no JS errors", not errs2, str(errs2[:3]))
    pg2.screenshot(path=SP + "/s5_shared.png", full_page=True)
    # bad token
    pg2.goto(BASE + "/s/doesnotexist123")
    pg2.wait_for_selector("#ro-banner:not([hidden])")
    ok("dead share link explains itself", "not active" in pg2.inner_text("#ro-banner"))
    ctx2.close()

    # --- stop sharing
    page.click('button[data-act="share"]')
    page.click('button[data-act="unshare"]')
    page.wait_for_function("document.querySelector('#share-box').hidden")
    ctx3 = br.new_context(); pg3 = ctx3.new_page(); pg3.goto(url); pg3.wait_for_selector("#ro-banner:not([hidden])")
    ok("link stops working after unshare", "not active" in pg3.inner_text("#ro-banner")); ctx3.close()

    # --- benchmark view
    page.click('button[data-act="view-bench"]')
    page.wait_for_selector("#bench-table tr")
    ok("benchmark lists 16 cases", page.locator("#bench-table tr").count() == 17)
    ok("AI button disabled without a key", page.is_disabled("#bench-gemini"))
    page.click('button[data-act="bench-rules"]')
    page.wait_for_function("document.querySelectorAll('#bench-summary .tile').length > 0 && document.querySelector('#bench-prog').hidden", timeout=20000)
    ok("benchmark summary renders", "Requirements captured" in page.inner_text("#bench-summary"))
    page.screenshot(path=SP + "/s6_benchmark.png", full_page=True)
    page.click('button[data-act="gemini-check"]')
    page.wait_for_function("document.querySelector('#gemini-status').textContent.includes('not configured')")
    ok("gemini check explains missing key", True)

    # --- e-commerce sample end to end
    page.click('button[data-act="view-work"]')
    page.click('button[data-act="reset"]')
    page.select_option("#sample", label="Jewellery online store (email)")
    page.click("#analyze")
    page.wait_for_function("document.querySelector('#type-edit') && document.querySelector('#type-edit').value === 'E-Commerce'")
    ok("jewellery sample detected as E-Commerce", True)
    ok("e-commerce gaps shown", "Returns" in page.inner_text("#col-unclear"))
    page.screenshot(path=SP + "/s7_ecommerce.png", full_page=True)

    # --- mobile width
    page.set_viewport_size({"width": 390, "height": 800})
    w = page.evaluate("document.documentElement.scrollWidth")
    ok("no horizontal scroll on phone width", w <= 392, f"scrollWidth={w}")
    page.screenshot(path=SP + "/s8_mobile.png")
    br.close()

print("\nconsole/page errors:", errors[:5])
fails = [s for s in steps if not s[1]]
print(f"{len(steps)-len(fails)}/{len(steps)} checks passed")
sys.exit(1 if fails or errors else 0)
