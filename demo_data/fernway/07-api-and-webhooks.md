# API and webhooks

The Fernway REST API lets you read and create bookings, manage availability and list booking pages. It is available on the **Team** and **Enterprise** plans.

## Authentication

Create an API key under **Settings → Developer → API keys**. Send it in the `Authorization: Bearer <key>` header. API keys inherit the permissions of the user who created them. Keys never expire, but you can revoke them at any time.

Base URL: `https://api.fernway.example/v2`

## Rate limits

The API allows **120 requests per minute** per API key on Team and **600 requests per minute** on Enterprise. When you exceed the limit, the API returns HTTP 429 with a `Retry-After` header.

## Common endpoints

- `GET /bookings` lists bookings, newest first, 50 per page. Filter with `start_after`, `start_before` and `status`.
- `POST /bookings` creates a booking on behalf of a client.
- `PATCH /bookings/{id}` reschedules or cancels a booking.
- `GET /booking-pages` lists your booking pages.

## Webhooks

Register webhook URLs under **Settings → Developer → Webhooks**. Fernway sends a POST request with a JSON body for these events: `booking.created`, `booking.rescheduled`, `booking.cancelled` and `booking.no_show`.

Every webhook request includes a `Fernway-Signature` header: an HMAC-SHA256 of the raw body using your webhook signing secret. Verify it before trusting the payload. Failed deliveries (any non-2xx response) are retried with exponential backoff for up to **24 hours**.
