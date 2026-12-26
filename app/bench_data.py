"""Benchmark: realistic vague client requests with expected results written by the team.

Each case says:
  type     expected project category (None = genuinely ambiguous, not scored)
  capture  phrases a good brief must contain among its CONFIRMED requirements
  vague    phrases a good brief must FLAG as unclear wording
  covered  checklist items the client clearly already answered (must NOT be reported missing)
  missing  checklist items the client clearly did not answer (must be reported missing)

These labels are our own judgement on a small set (16 cases), so treat the scores as a regression
and comparison tool, not as an independent accuracy claim."""

CASES = [
    {"name": "Coaching institute website (email)", "type": "Web App",
     "text": ("Hi,\n\nWe run a small coaching institute and we want a website where students can book classes and pay online. "
              "Something modern and simple, like Udemy. Parents should also be able to see their child's progress etc. "
              "We need it soon because admissions start next month.\n\nOur admin staff should be able to upload study "
              "material. Not sure about the mobile side yet.\n\nThanks,\nRohit"),
     "capture": ["book classes", "child's progress", "study material"],
     "vague": ["simple", "modern", "like udemy", "soon", "etc"],
     "covered": ["features", "roles"], "missing": ["budget", "volume", "auth", "hosting"]},

    {"name": "Gym members app (email)", "type": "Mobile App",
     "text": ("Hi, I run a small gym and I want an app for my members. They should be able to book classes and see their "
              "workout plans. Something modern and easy to use, like Cult.fit. I need it soon, budget is not very high. "
              "Maybe we can add payments later."),
     "capture": ["book classes", "workout plans"],
     "vague": ["easy", "modern", "soon", "like cult.fit", "not very high", "maybe"],
     "covered": ["features", "roles"], "missing": ["budget", "platform_mobile", "auth", "push"]},

    {"name": "Cloud kitchen app (WhatsApp)", "type": "Mobile App",
     "text": ("12/03/24, 10:32 - Neha: Hey! I want an app for my cloud kitchen like Swiggy but cheaper\n"
              "12/03/24, 10:33 - Neha: customers should be able to order from their phone and pay by UPI\n"
              "12/03/24, 10:35 - Neha: I will have around 200 orders a day\n"
              "12/03/24, 10:36 - Neha: Needs to be premium and fast, with push notifications when the order is ready\n"
              "12/03/24, 10:40 - Neha: Budget is tight but quality matters"),
     "capture": ["order from their phone", "upi", "200 orders", "push notifications"],
     "vague": ["like swiggy", "cheaper", "premium", "fast", "budget is tight"],
     "covered": ["volume", "push", "integrations"], "missing": ["budget", "deadline", "platform_mobile", "auth"]},

    {"name": "Warehouse inventory tool (call notes)", "type": "Internal Tool",
     "text": ("Notes from call with ops manager\n- Replace the Excel sheets we use for inventory tracking\n"
              "- Staff must be able to log stock in and out from the warehouse floor\n"
              "- Manager wants daily reports, maybe weekly too\n- Only managers can edit prices\n"
              "- Should integrate with Tally somehow\n- Budget around ₹3 lakh, want it live by end of March\n"),
     "capture": ["log stock in and out", "daily reports", "only managers can edit prices", "tally", "3 lakh"],
     "vague": ["maybe", "somehow"],
     "covered": ["data", "reports", "budget", "deadline", "integrations"], "missing": ["security", "hosting", "auth"]},

    {"name": "Salon booking (short message)", "type": "Web App",
     "text": "Need a booking website for my salon. Customers pick a service and a time slot. Budget 40k, by 15 Feb.",
     "capture": ["booking website", "time slot", "40k"], "vague": [],
     "covered": ["features", "budget", "deadline", "roles"], "missing": ["integrations", "auth", "hosting"]},

    {"name": "Jewellery online store (email)", "type": "E-Commerce",
     "text": ("Hello,\n\nWe sell handmade silver jewellery and want an online store. We have about 150 products, some with "
              "sizes. Customers should pay with UPI and cards, and we ship across India with Delhivery. We need GST "
              "invoices. We are looking for something elegant. Maybe we can add discount codes later.\n\nBudget is "
              "around Rs 1.2 lakh and we would like to launch by 1 March.\n\nRegards,\nAnita"),
     "capture": ["150 products", "upi and cards", "delhivery", "gst invoices", "1.2 lakh"],
     "vague": ["elegant", "maybe"],
     "covered": ["catalog", "payments_ec", "shipping", "tax", "budget", "deadline"], "missing": ["returns", "auth", "stock"]},

    {"name": "Clinic booking (rambling email)", "type": None,
     "text": ("My clinic has 3 doctors and I want something so patients don't have to call. Maybe an app, maybe website, "
              "not sure. It should be easy for old people. Please make it secure because we handle medical data. "
              "I don't have much money."),
     "capture": ["3 doctors", "medical data"], "vague": ["maybe", "easy", "much money"],
     "covered": ["roles"], "missing": ["budget", "deadline", "auth"]},

    {"name": "Kirana shop website (Hinglish chat)", "type": None,
     "text": ("bhai mujhe ek website chahiye apni kirana shop ke liye, customers online order kar sake. payment UPI se "
              "hoga. 50 hazaar tak budget hai. jaldi chahiye"),
     "capture": ["website chahiye", "upi", "50 hazaar"], "vague": ["jaldi"],
     "covered": ["integrations", "budget"], "missing": ["deadline", "auth"]},

    {"name": "University LMS (formal brief)", "type": "Web App",
     "text": ("The university requires a learning management system for 5,000 students and 200 faculty. Faculty upload "
              "lectures, students submit assignments and view grades. Single sign-on with the university's Microsoft "
              "accounts is mandatory. The system will be hosted on Azure. Budget: ₹18,00,000. Go-live by 1 August 2027 "
              "with a pilot in two departments in April. Must support Hindi and English."),
     "capture": ["5,000 students", "single sign-on", "azure", "18,00,000", "hindi and english"], "vague": [],
     "covered": ["volume", "auth", "hosting", "budget", "deadline", "milestones", "languages", "roles"],
     "missing": ["design", "support"]},

    {"name": "HR leave tracker (call notes)", "type": "Internal Tool",
     "text": ("Call with HR head. Replace the WhatsApp leave requests. Employees apply for leave and managers approve "
              "it. Sync with the payroll Excel sheet every month. About 120 employees will use it. We must follow our "
              "data policy. No budget discussed. Timeline?"),
     "capture": ["employees apply for leave", "managers approve", "payroll excel", "120 employees"], "vague": [],
     "covered": ["roles", "volume", "data"], "missing": ["budget", "deadline", "hosting"]},

    {"name": "Cab service app (detailed)", "type": "Mobile App",
     "text": ("Build an Android and iOS app for our cab service. Riders book rides, drivers accept trips, with live "
              "tracking on a map. Fares are paid by card or UPI. Send push notifications for ride status. Login with "
              "phone OTP. Budget is ₹8 lakh and we have 4 months. We already have Apple and Google developer accounts. "
              "We expect 2,000 drivers."),
     "capture": ["live tracking", "card or upi", "phone otp", "8 lakh", "developer accounts", "2,000 drivers"],
     "vague": [], "covered": ["platform_mobile", "push", "auth", "budget", "deadline", "store", "volume"],
     "missing": ["offline", "feedback"]},

    {"name": "Uber for tutors (two lines)", "type": "Mobile App",
     "text": "I want an app like Uber but for tutors. Make it good.",
     "capture": ["app like uber"], "vague": ["like uber"],
     "covered": [], "missing": ["budget", "deadline", "platform_mobile", "auth", "integrations", "push"]},

    {"name": "Premium but cheap (contradictory)", "type": None,
     "text": ("We need a premium enterprise-grade platform for millions of users with every feature our competitors "
              "have. Our budget is cheap, maybe ₹30,000, and we need it within 2 weeks."),
     "capture": ["30,000", "within 2 weeks"], "vague": ["premium", "cheap", "maybe"],
     "covered": ["budget", "deadline"], "missing": ["auth", "hosting"]},

    {"name": "Artisan marketplace (email)", "type": "E-Commerce",
     "text": ("We want a marketplace for local artisans. Sellers list their products and buyers pay through the "
              "platform, and we take a 10% commission. Sellers receive payouts every week. Delivery is handled by the "
              "sellers themselves. An admin must approve new sellers. We expect 500 sellers in the first year. Launch "
              "in 3 months with a budget of around ₹6 lakh."),
     "capture": ["10% commission", "payouts every week", "approve new sellers", "500 sellers"], "vague": [],
     "covered": ["roles", "volume", "budget", "deadline", "shipping", "payments_ec"],
     "missing": ["returns", "tax", "auth"]},

    {"name": "Bakery website (lowercase chat)", "type": None,
     "text": ("hey need website for my bakery, order cakes online and pick up from store. like zomato but only for me "
              "lol. budget ₹25000. before valentines day"),
     "capture": ["order cakes online", "25000"], "vague": ["like zomato"],
     "covered": ["budget"], "missing": ["integrations", "auth"]},

    {"name": "Sales dashboard (call notes)", "type": "Internal Tool",
     "text": ("We want a dashboard for the sales team showing the pipeline from Salesforce. Reports should be "
              "exportable to Excel. Only sales managers can see all regions, and reps see their own. Around 40 users. "
              "Sign in with Google SSO. Go live by the end of Q2. No idea about budget yet."),
     "capture": ["dashboard", "exportable to excel", "see all regions", "40 users", "google sso"],
     "vague": ["no idea"],
     "covered": ["reports", "data", "roles", "volume", "auth", "deadline"], "missing": ["budget", "security"]},
]
