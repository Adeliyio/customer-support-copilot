# Technical Troubleshooting

## Generic Triage Checklist
Before escalating any technical report, confirm:
1. **Browser & version** — ask for screenshot of `about:` page if possible.
2. **Device type** — desktop, mobile, OS.
3. **Exact error message / screenshot**.
4. **Time of occurrence** so the SRE team can cross-reference logs.
5. **Reproduction steps**.

## Login Issues
- Clear cookies for our domain and retry.
- If the login spinner hangs, check the browser console for 401 responses — these indicate a password or 2FA mismatch.
- For "Too many requests" (HTTP 429), wait 10 minutes before retrying.

## Checkout Failures
If the checkout page shows "Payment processor unavailable", confirm whether the customer's card type is supported (Visa, Mastercard, Amex, Discover). PayPal issues are usually transient — retry after 5 minutes.

## App Crashes (Mobile)
Collect the app version, OS version, and the last 3 actions taken. Attach the device crash logs from the customer's settings. Mobile crash reports must be forwarded to the mobile team if they recur more than twice per session.

## Outages
If multiple unrelated customers are reporting the same issue within 15 minutes, suspect an outage and escalate immediately. Do not confirm an outage to customers unless the public status page has been updated.
