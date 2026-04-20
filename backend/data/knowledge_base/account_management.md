# Account Management and Security

## Password Reset
Customers can reset their password via the **Forgot password** link on the sign-in page. A reset email is delivered within 2 minutes; if missing, ask the customer to check spam folders and confirm the email on file.

Support agents must **never** ask for the customer's password. Never send passwords in email. Password reset links expire after **60 minutes**.

## Account Lockouts
Accounts are locked after **5 failed login attempts** in 15 minutes. Locks automatically clear after 30 minutes. If the customer is still locked out after 30 minutes, verify identity using two of: order number, last 4 digits of payment method, or security question, then manually unlock in the admin console.

## Two-Factor Authentication (2FA)
2FA is optional but strongly recommended. Customers can enable TOTP via an authenticator app or SMS. Recovery codes are shown **only once** at setup. If lost, 2FA must be reset by Tier 2 support after identity verification.

## Suspected Account Compromise
Any report of unauthorised access must be **escalated immediately**: lock the account, revoke all active sessions, and open an incident ticket for the security team. Do not discuss password or hash details with the customer.
