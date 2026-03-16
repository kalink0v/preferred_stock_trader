import * as Sentry from "@sentry/nextjs";

Sentry.init({
  dsn: process.env.SENTRY_DSN || "",
  environment: process.env.SENTRY_ENVIRONMENT || "production",
  release: process.env.APP_VERSION || "0.1.0",
  tracesSampleRate: 0.1,
  enabled: !!process.env.SENTRY_DSN,
});
