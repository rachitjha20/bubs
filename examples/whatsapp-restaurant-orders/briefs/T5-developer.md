[role card: roles/developer.md body, verbatim]
ROLE: developer  TASK: T5
GOAL: Working MVP slice: WhatsApp order -> confirm button -> timeout + risk rule -> one IVR call -> final status.
INPUT: architecture.md ("MVP slice", "API list", "Rules"), app/db/001_init.sql, app/db/seed.sql. Python 3.13 stdlib only.
DO: package app/thaliconfirm (db, providers with fake WhatsApp/voice clients, order engine, http server with the 5 endpoints); verify Meta webhook signature when WA_APP_SECRET is set and the IVR token when IVR_WEBHOOK_TOKEN is set; tests in app/tests; run them once.
DON'T: real Meta/telephony HTTP calls, payments, UI beyond JSON, multi-outlet.
RETURN: DONE / CHECKED / OPEN lines.
