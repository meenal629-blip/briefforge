"""Deterministic, category-specific completeness rubrics (the 'gap checklists')."""
import re
from dataclasses import dataclass

DIM_WEIGHTS = {"Scope": 30, "Users": 20, "Tech": 20, "Timeline": 15, "Budget": 15}
PRIORITY_WEIGHT = {"High": 3, "Medium": 2, "Low": 1}
CATEGORIES = ["Web App", "Mobile App", "Internal Tool"]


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
         r"(\d[\d,]*\s*\+?\s*(users|customers|students|employees|orders|visitors|requests|people|members|clients)\b|"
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
         r"\bbudget (is|of|around|up to|under|max|range|cap)\b)",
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
         r"\b(app store|play store|developer account|publish\w*|testflight)\b",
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

PRIORITY_OVERRIDES = {
    "Internal Tool": {"design": "Low", "volume": "Low", "languages": "Low", "support": "Medium"},
    "Mobile App": {"hosting": "Low"},
    "Web App": {},
}


def items_for(project_type: str) -> list[Item]:
    extras = {"Web App": WEB_EXTRA, "Mobile App": MOBILE_EXTRA, "Internal Tool": INTERNAL_EXTRA}.get(
        project_type, WEB_EXTRA
    )
    overrides = PRIORITY_OVERRIDES.get(project_type, {})
    items = []
    for it in COMMON + extras:
        if it.id in overrides:
            it = Item(it.id, it.dimension, it.label, overrides[it.id], it.pattern, it.question, it.why)
        items.append(it)
    return items


def detect_type(text: str) -> str:
    t = text.lower()
    scores = {
        "Mobile App": 2 * len(re.findall(r"\b(mobile app|android|ios|iphone|play store|app store|apk)\b", t))
        + len(re.findall(r"\b(app)\b", t)),
        "Internal Tool": 2 * len(re.findall(r"\b(internal|back[- ]office|inventory|crm|erp|payroll|our (team|staff|employees)|"
                                            r"excel|spreadsheets?|admin panel)\b", t)),
        "Web App": 2 * len(re.findall(r"\b(website|web ?app|landing page|portal|web)\b", t))
        + len(re.findall(r"\b(online|site|browser)\b", t)),
    }
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "Web App"
