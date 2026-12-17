# Integrations

## Calendar integrations

Fernway checks your connected calendars for conflicts so clients can only book times when you are free, and adds new appointments to the calendar you choose.

Supported calendars: **Google Calendar, Microsoft Outlook / Office 365, and iCloud Calendar**. The Free plan supports 1 connected calendar, Pro up to 6, and Team up to 6 per user.

### Connect Google Calendar

1. Go to **Settings → Calendars** and click **Connect calendar**.
2. Choose **Google** and sign in with the Google account that owns the calendar.
3. Allow Fernway to "see and edit events on all your calendars". Fernway only reads busy/free times from calendars you select for conflict checking.
4. Pick which calendar new appointments should be added to.

Changes sync both ways in under 1 minute. If you delete an appointment in Google Calendar, Fernway cancels it and notifies the client (you can turn this off).

### Connect iCloud Calendar

iCloud requires an **app-specific password**. Create one at appleid.apple.com under Sign-In and Security → App-Specific Passwords, then paste it into Fernway together with your Apple ID email. Your normal Apple ID password will not work.

## Video conferencing

Fernway can create a unique meeting link for each appointment with **Zoom, Google Meet or Microsoft Teams**. Connect them under **Settings → Integrations**. The link is added to the confirmation email and the calendar event.

## Payments

On Pro and above, connect **Stripe or PayPal** to collect payment or a deposit when clients book. Fernway does not charge any extra fee on top of Stripe's or PayPal's own processing fees. Payouts follow your Stripe or PayPal payout schedule.

## Zapier and webhooks

Fernway has a Zapier app with triggers for *new booking*, *rescheduled booking* and *cancelled booking*. Webhooks are available on the Team and Enterprise plans (see the API guide).
