# Uptime Monitoring Setup (UptimeRobot)

This guide documents how to monitor the production health endpoint in under 5 minutes.

## Recommended Service

- Service: [UptimeRobot](https://uptimerobot.com/) (free tier supports up to 50 monitors)
- Check frequency: every 5 minutes

## Monitor Configuration

Create a new monitor with the following settings:

- Monitor type: `HTTP(s)`
- Monitoring mode: `Keyword`
- URL: `https://<your-domain>/health`
- Method: `GET`
- Expected keyword: `"healthy"`
- Check interval: `5 minutes`
- Timeout: `30 seconds`

## Alert Contacts

- Add at least one alert contact (email recommended).
- Confirm the email verification from UptimeRobot.

## What Triggers an Alert

An incident alert should fire when any of the following occur:

- HTTP status code is not `200` (the app returns `503` when dependencies are degraded).
- Response body does not contain `"healthy"`.
- The request times out after `30 seconds`.

## Step-by-Step Setup

1. Sign up at [uptimerobot.com](https://uptimerobot.com/) (free tier).
2. Click **Add New Monitor**.
3. Select **HTTP(s)** monitor type and set monitor mode to **Keyword**.
4. Enter `https://<your-domain>/health` as the URL.
5. Set method to `GET`.
6. Set expected keyword to `"healthy"`.
7. Set interval to `5 minutes`.
8. Set timeout to `30 seconds`.
9. Add your email as an alert contact.
10. Save and verify monitor status becomes **Up**.
11. (Optional) Create a public status page for external visibility.

## Alternatives

If you prefer another provider, these have similar free tiers:

- [Better Uptime](https://betteruptime.com/)
- [Hetrix Tools](https://hetrixtools.com/)
