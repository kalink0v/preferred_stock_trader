import { PageShell, PageHeader, Card } from "@/components/ui";

export const metadata = {
  title: "Privacy Policy — Preferred Stock Trader",
};

export default function PrivacyPage() {
  return (
    <PageShell variant="detail">
      <div className="mx-auto max-w-3xl">
        <PageHeader
          title="Privacy Policy"
          subtitle="Last updated: March 2026"
        />

        <Card variant="elevated" className="mb-8 px-4 py-3 border border-amber-500/40 bg-amber-950/20">
          <p className="text-sm text-amber-300 font-medium">
            Draft — for review. This document is a placeholder template. The project owner must review and customize this text before public launch.
          </p>
        </Card>

        <div className="prose prose-invert max-w-none space-y-8 text-sm text-[var(--ds-text-secondary)] leading-relaxed">

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">1. Information We Collect</h2>
            <p>We collect information you provide directly: email address and password (hashed, never stored in plaintext) when you create an account; display name if provided; portfolio data and positions you enter. We also collect usage data automatically: pages visited, search queries, error events (via Sentry), and browser/device information.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">2. How We Use Your Information</h2>
            <p>We use the information we collect to: operate and maintain the Service; authenticate your account and secure your session; store and retrieve your portfolio and screener preferences; diagnose technical errors and improve the Service; and communicate service-related updates. We do not sell your personal data to third parties.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">3. Cookies and Local Storage</h2>
            <p>We use session cookies and JWTs to maintain your authenticated session. We use browser localStorage to store UI preferences (theme, dismissed notices) and your account session. We do not use third-party tracking cookies or advertising cookies.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">4. Third-Party Services</h2>
            <p>We use the following third-party services: Sentry (error monitoring — may receive error events including page URLs and stack traces); financial data providers (FMP, FRED) for market data; AI providers for news classification (article text sent for classification, not linked to your account). None of these services receive your email address or personal information unless explicitly stated.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">5. Data Retention</h2>
            <p>Your account data is retained as long as your account is active. Portfolio and screener data is retained indefinitely unless you delete it. You may request account deletion by contacting us through the platform.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">6. Security</h2>
            <p>We implement reasonable technical measures to protect your data: bcrypt password hashing, HTTPS-only transport, JWT-based authentication. No system is completely secure; use a strong, unique password for your account.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">7. Your Rights</h2>
            <p>You may access, update, or delete your account information through the Profile page. If you wish to request full data deletion, contact us through the platform.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">8. Changes to This Policy</h2>
            <p>We may update this Privacy Policy from time to time. We will notify you of significant changes by updating the "Last updated" date above. Continued use of the Service after changes constitutes acceptance of the updated policy.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">9. Contact</h2>
            <p>If you have questions about this Privacy Policy, please contact us through the platform.</p>
          </section>

        </div>
      </div>
    </PageShell>
  );
}
