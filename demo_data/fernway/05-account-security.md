# Account and security

## Two-factor authentication (2FA)

We strongly recommend turning on two-factor authentication.

1. Go to **Settings → Security** and click **Enable two-factor authentication**.
2. Scan the QR code with an authenticator app such as Google Authenticator, 1Password or Authy.
3. Enter the 6-digit code from the app to confirm.
4. Save your **10 backup codes** somewhere safe. Each backup code can be used once if you lose your phone.

Team admins can require 2FA for all members under **Team → Security policies**. SMS-based 2FA is not supported, because SMS codes are easier to intercept.

## Resetting your password

Click **Forgot password** on the sign-in page and enter your email. The reset link is valid for **1 hour**. Passwords must be at least 10 characters long.

If you signed up with Google, you don't have a Fernway password: use **Continue with Google** instead.

## Single sign-on (SSO)

SAML SSO with Okta, Microsoft Entra ID, Google Workspace and OneLogin is available on the **Enterprise** plan only. Once SSO is enforced, members can no longer sign in with a password.

## Data security

- All data is encrypted in transit with TLS 1.2+ and at rest with AES-256.
- Fernway is hosted in AWS data centers in the United States (us-east-1) and, for EU customers on Enterprise, in Frankfurt (eu-central-1).
- Fernway is SOC 2 Type II audited and GDPR compliant. A Data Processing Agreement (DPA) can be signed from **Settings → Legal**.

## Deleting your account

The account owner can delete the account under **Settings → Account → Delete account**. Deletion is permanent after a **30-day grace period**, during which you can contact support to restore the account. Exports of your appointments (CSV) are available before deletion under **Settings → Export data**.
