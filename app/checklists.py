"""Deterministic, category-specific completeness rubrics (the 'gap checklists')."""
import re
from dataclasses import dataclass

DIM_WEIGHTS = {"Scope": 30, "Users": 20, "Tech": 20, "Timeline": 15, "Budget": 15}
PRIORITY_WEIGHT = {"High": 3, "Medium": 2, "Low": 1}
CATEGORIES = ["Web App", "Mobile App", "E-Commerce", "Internal Tool"]


@dataclass(frozen=True)
class Item:
    id: str
    dimension: str
    label: str
    priority: str
    pattern: str
    question: str
    why: str

    def matches(self, text: str) -> bool:
        return re.search(self.pattern, text, re.I) is not None


_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december"

COMMON = [
    Item("goal", "Scope", "Business goal / problem to solve", "High",
         r"\b(so (that|we|our)|in order to|goal|objective|purpose|problem|help(s|ing)? (us|my|our|the|them)|"
         r"to (sell|manage|track|book|automate|streamline|reduce|increase|allow|let|grow|reach|replace))\b",
         "What is the main problem this should solve for your business, and how will you know it has worked?",
         "Without a clear goal the team cannot judge which features matter most."),
    Item("features", "Scope", "Core features (must-haves)", "High",
         r"\b(feature|should be able to|able to|allow(s)?|let(s)? (users|customers|students|staff|admin|them)|"
         r"can (view|add|create|book|order|upload|search|pay|track|see|download|manage)|dashboard|catalog|"
         r"booking|checkout|chat|report|search|notification|profile|upload|payment|login|cart|invoice|schedule)\b",
         "Which 3–5 things absolutely must work on day one for you to call this a success?",
         "The must-have list defines the scope that will be priced and built."),
    Item("out_of_scope", "Scope", "What is NOT in the first version", "Low",
         r"\b(out of scope|phase (2|two|1|one)|later|not (needed|required|included)|won'?t|mvp|first version|v1|"
         r"nice to have|for now)\b",
         "Is there anything you would like to leave for a later phase so the first version stays focused?",
         "Prevents scope creep by agreeing early on what is left out."),
    Item("design", "Scope", "Design direction & brand assets", "Medium",
         r"\b(logo|brand(ing)?|figma|mock-?ups?|wireframes?|colou?rs?|style guide|reference (site|app)|"
         r"design (is|will be|provided)|we (have|will provide) (the )?(design|content|images))\b",
         "Do you have a logo, brand colours, or a few websites/apps whose look you like?",
         "Design taste is the most common cause of rework."),
    Item("roles", "Users", "Who will use it (user types & permissions)", "High",
         r"\b(admins?|administrators?|customers?|user roles?|staff|managers?|students?|teachers?|parents?|vendors?|"
         r"sellers?|buyers?|employees?|drivers?|patients?|doctors?|clients?|members?|role|roles|permissions?|"
         r"team members?|visitors?)\b",
         "Who will use this (for example customers, staff, admins), and should each group see or do different things?",
         "User types decide screens, permissions and the amount of work."),
    Item("volume", "Users", "Expected number of users", "Medium",
         r"(\d[\d,]*\s*\+?\s*(users|customers|students|employees|orders|visitors|requests|people|members|clients|sellers|"
         r"buyers|vendors|drivers|riders|patients|staff|agents|merchants|artisans|shoppers|subscribers|learners|"
         r"faculty|doctors)\b|"
         r"\b(concurrent|scale|traffic|per (day|month|week)|thousands?|millions?)\b)",
         "Roughly how many people do you expect to use it in the first year?",
         "Scale affects hosting, architecture and cost."),
    Item("auth", "Users", "Sign-up / login method", "Medium",
         r"\b(login|log in|sign ?up|sign ?in|otp|password|sso|single sign|authentication|register|registration|"
         r"no login|without (an )?account)\b",
         "How should people sign in: email and password, a phone OTP, Google, or no login at all?",
         "Login method changes security work and user experience."),
    Item("integrations", "Tech", "Third-party tools to connect (payments, email, maps…)", "High",
         r"\b(integrat\w*|api|payments?|pay (online|by|with|via|using)|razorpay|stripe|paypal|upi|whatsapp|sms|e-?mail|maps?|google|crm|erp|"
         r"tally|zoho|sap|slack|payu|paytm|twilio|sendgrid|calendar|zoom)\b",
         "Does it need to connect with any other tools, such as online payments, WhatsApp/SMS, email or maps?",
         "Integrations are a major source of hidden effort and cost."),
    Item("hosting", "Tech", "Hosting, domain & existing systems", "Medium",
         r"\b(host\w*|domain|aws|azure|gcp|vercel|server|cloud|on-?prem\w*|"
         r"existing (system|website|app|database|software)|migrat\w+|already have a (site|website|app))\b",
         "Do you already have a domain name, hosting, or an existing website/system this must work with?",
         "Existing systems constrain technical choices."),
    Item("deadline", "Timeline", "Target launch date", "High",
         rf"\b(deadline|launch(ing)? (on|by|date|in)|go live|by (the )?(end of |next |this |early |mid |late )?({_MONTHS}|week|month|quarter|year|monday|tuesday|wednesday|thursday|friday)|"
         rf"within \d+|next (week|month|quarter|year)|in \d+\s*(days?|weeks?|months?)|\d+\s*(days?|weeks?|months?)|q[1-4]|\b({_MONTHS})\b\s*\d{{0,4}})\b",
         "By what date do you need this live, and is that date fixed (for an event or campaign) or flexible?",
         "A real date decides team size and what fits in the first release."),
    Item("milestones", "Timeline", "Phases / milestones", "Low",
         r"\b(phase|milestone|sprint|mvp|stage|beta|pilot|in parts|step by step)\b",
         "Would you prefer to receive it in phases (a small first release, then more) or all at once?",
         "Phasing reduces risk and allows early feedback."),
    Item("feedback", "Timeline", "Who approves work & how fast", "Medium",
         r"\b(feedback|review|approv\w+|sign[- ]off|weekly (call|meeting|update)|stakeholders?|decision maker)\b",
         "Who on your side will review and approve the work, and how quickly can they give feedback?",
         "Slow approvals are a top cause of project delays."),
    Item("budget", "Budget", "Budget range", "High",
         r"(₹\s?\d|\$\s?\d|€\s?\d|£\s?\d|\brs\.?\s?\d|\binr\s?\d|\busd\s?\d|"
         r"\d[\d,\.]*\s?(lakhs?|lacs?|crores?|k|inr|usd|rupees|dollars)\b|"
         r"\bbudget\b[^.!?\n\d]{0,25}\d[\d,\.]{3,})",
         "What budget range have you set aside for this project?",
         "Budget decides what is realistic and how the work is phased."),
    Item("support", "Budget", "Post-launch support & payment terms", "Medium",
         r"\b(advance|milestone payment|invoice|retainer|fixed[- ]price|hourly|ownership|source code|ip rights|"
         r"maintenance|support (after|for)|warranty|amc|post[- ]launch)\b",
         "After launch, do you want us to keep looking after it (fixes and updates), and for how long?",
         "Unclear support expectations lead to disputes after delivery."),
]

WEB_EXTRA = [
    Item("platform_web", "Tech", "Devices & browsers", "Medium",
         r"\b(responsive|mobile( side| version| view)?|mobile[- ]friendly|desktop|browsers?|chrome|safari|tablet|all devices|phones?)\b",
         "Should it work well on phones as well as computers, and are there browsers you must support?",
         "Device coverage drives design and testing effort."),
    Item("languages", "Tech", "Languages & search visibility", "Low",
         r"\b(seo|multi-?lingual|languages?|hindi|english|arabic|localis\w+|localiz\w+|google search)\b",
         "Do you need it in more than one language, or to show up well in Google search?",
         "Multi-language and SEO need to be planned from the start."),
]

MOBILE_EXTRA = [
    Item("platform_mobile", "Tech", "iOS, Android or both", "High",
         r"\b(ios|android|iphone|ipad|both platforms|cross[- ]platform|flutter|react native)\b",
         "Should the app be for iPhone, Android, or both?",
         "Platform choice changes the build approach and cost."),
    Item("push", "Tech", "Notifications", "Medium",
         r"\b(push|notifications?|alerts?|reminders?)\b",
         "Should the app send notifications to phones (for example reminders or offers)?",
         "Notifications need extra setup and message planning."),
    Item("offline", "Tech", "Offline use", "Low",
         r"\b(offline|without (the )?internet|no internet|low connectivity)\b",
         "Does the app need to work without an internet connection?",
         "Offline support is a significant technical decision."),
    Item("store", "Tech", "App store accounts & publishing", "Medium",
         r"\b(app store|play store|developer accounts?|publish\w*|testflight)\b",
         "Do you already have Apple/Google developer accounts, or should we help set them up?",
         "Store publishing has lead times and account requirements."),
]

INTERNAL_EXTRA = [
    Item("data", "Tech", "Where the data lives today", "High",
         r"\b(excel|spreadsheets?|csv|database|google sheets?|erp|crm|import|export|data source|tally|sap)\b",
         "Where does the information you work with live today: spreadsheets, a database, or other software?",
         "Data migration and sources are often the hardest part of internal tools."),
    Item("reports", "Tech", "Reports & numbers needed", "Medium",
         r"\b(reports?|dashboards?|analytics|export|kpis?|summary|summaries|charts?)\b",
         "Which reports or numbers do you need to see regularly?",
         "Reports define the data model and views."),
    Item("security", "Tech", "Security & compliance rules", "Medium",
         r"\b(gdpr|hipaa|pci|compliance|encrypt\w*|security|privacy|data protection|audit|confidential|sensitive)\b",
         "Is the information sensitive, and are there company or legal rules about who can see it or where it is stored?",
         "Compliance can change hosting and architecture."),
]

ECOM_EXTRA = [
    Item("catalog", "Scope", "Product catalogue size & variants", "High",
         r"(\d[\d,]*\s*\+?\s*(products?|skus?|items?|listings?)\b|\b(catalou?g(ue)?|skus?|variants?|sizes?|"
         r"categories|bulk upload|csv upload|product pages?)\b)",
         "About how many products will you list at launch, and do they come in sizes, colours or other options?",
         "Catalogue size and variants decide the admin tools and data model."),
    Item("payments_ec", "Tech", "Payment methods", "High",
         r"\b(payments?|pay(s|ing)?|razorpay|stripe|paypal|upi|cod|cash on delivery|cards?|net ?banking|wallets?|emi|"
         r"payu|paytm|cashfree)\b",
         "How should customers pay: UPI, cards, net banking, wallets, or cash on delivery?",
         "Payment methods drive gateway choice, fees and checkout design."),
    Item("shipping", "Tech", "Shipping & delivery", "High",
         r"\b(shipping|deliver(y|ies|ed)?|courier|delhivery|shiprocket|bluedart|dtdc|pin ?codes?|dispatch|"
         r"pick ?up|logistics)\b",
         "Where will you deliver (one city, all of India, abroad), and do you use a courier service already?",
         "Shipping rules and courier integrations change checkout and order handling."),
    Item("tax", "Scope", "Tax / GST invoices", "Medium",
         r"\b(gst|vat|tax(es)?|invoices?|hsn)\b",
         "Do you need GST invoices generated automatically for each order?",
         "Tax handling affects pricing display and invoicing."),
    Item("returns", "Scope", "Returns & refunds policy", "Medium",
         r"\b(returns?|refunds?|exchanges?|cancell?ations?|replacements?)\b",
         "What is your policy on returns, exchanges and refunds, and should customers be able to request them online?",
         "Returns flows need their own screens and admin handling."),
    Item("stock", "Tech", "Stock / inventory tracking", "Medium",
         r"\b(stock|inventory|out of stock|low stock|quantity|quantities)\b",
         "Should the website track how many items are in stock and hide or flag items that sell out?",
         "Stock tracking affects the data model and daily operations."),
    Item("promos", "Scope", "Discounts, coupons & offers", "Low",
         r"\b(coupons?|discounts?|offers?|promo(code)?s?|vouchers?|loyalty|referral|sale|bundles?)\b",
         "Do you plan to run discounts, coupon codes or sales?",
         "Promotions add pricing rules that are easier to plan early."),
]

PRIORITY_OVERRIDES = {
    "Internal Tool": {"design": "Low", "volume": "Low", "languages": "Low", "support": "Medium"},
    "Mobile App": {"hosting": "Low"},
    "E-Commerce": {"volume": "Medium", "design": "High", "support": "Medium"},
    "Web App": {},
}


def custom_item(c) -> Item:
    """Build a checklist Item from a user-defined entry (keywords match the START of words)."""
    get = (lambda k: c.get(k)) if isinstance(c, dict) else (lambda k: getattr(c, k))
    kws = [k.strip() for k in str(get("keywords") or "").split(",") if k.strip()]
    pattern = r"\b(" + "|".join(re.escape(k) for k in kws) + r")" if kws else r"(?!x)x"
    label = str(get("label")).strip()
    return Item(str(get("id")), get("dimension"), label, get("priority"), pattern,
                (get("question") or "").strip() or f"Can you tell us about: {label}?",
                "Custom checklist item added for this project.")


def base_items(project_type: str) -> list[Item]:
    extras = {"Web App": WEB_EXTRA, "Mobile App": MOBILE_EXTRA, "E-Commerce": WEB_EXTRA[:1] + ECOM_EXTRA,
              "Internal Tool": INTERNAL_EXTRA}.get(project_type, WEB_EXTRA)
    overrides = PRIORITY_OVERRIDES.get(project_type, {})
    items = []
    for it in COMMON + extras:
        if it.id in overrides:
            it = Item(it.id, it.dimension, it.label, overrides[it.id], it.pattern, it.question, it.why)
        items.append(it)
    return items


def items_for(project_type: str, disabled=None, custom=None) -> list[Item]:
    off = set(disabled or [])
    items = [it for it in base_items(project_type) if it.id not in off]
    items += [custom_item(c) for c in (custom or [])]
    return items


def detect_type(text: str) -> str:
    t = text.lower()

    def n(p):
        return len(re.findall(p, t))

    scores = {
        "Mobile App": 2 * n(r"\b(mobile app|android|ios|iphone|play store|app store|apk)\b") + n(r"\b(app)\b"),
        "Internal Tool": 2 * n(r"\b(internal|back[- ]office|inventory|crm|erp|payroll|our (team|staff|employees)|"
                               r"excel|spreadsheets?|admin panel|employees|dashboard)\b"),
        "Web App": 2 * n(r"\b(website|web ?app|landing page|portal|web)\b") + n(r"\b(online|site|browser)\b"),
        "E-Commerce": 3 * n(r"\b(e-?commerce|online (store|shop)|web ?shop|storefront|shopify|woocommerce|marketplace|"
                            r"dropship\w*)\b")
        + n(r"\b(cart|checkout|catalou?g(ue)?|add to cart|sell(ing)? (our |my )?(products|items|online))\b"),
    }
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "Web App"
