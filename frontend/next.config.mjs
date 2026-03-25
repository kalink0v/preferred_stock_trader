import { withSentryConfig } from "@sentry/nextjs";

/** @type {import('next').NextConfig} */
const nextConfig = {};

const isDevelopment = process.env.NODE_ENV === "development";

export default isDevelopment
  ? nextConfig
  : withSentryConfig(nextConfig, {
      silent: true,
    });
