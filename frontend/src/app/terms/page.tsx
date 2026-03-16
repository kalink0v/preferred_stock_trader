import { PageShell, PageHeader, Card } from "@/components/ui";

export const metadata = {
  title: "Terms of Service — Preferred Stock Trader",
};

export default function TermsPage() {
  return (
    <PageShell variant="detail">
      <div className="mx-auto max-w-3xl">
        <PageHeader
          title="Terms of Service"
          subtitle="Last updated: March 2026"
        />

        <Card variant="elevated" className="mb-8 px-4 py-3 border border-amber-500/40 bg-amber-950/20">
          <p className="text-sm text-amber-300 font-medium">
            Draft — for review. This document is a placeholder template. The project owner must review and customize this text before public launch.
          </p>
        </Card>

        <div className="prose prose-invert max-w-none space-y-8 text-sm text-[var(--ds-text-secondary)] leading-relaxed">

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">1. Acceptance of Terms</h2>
            <p>By accessing or using the Preferred Stock Trader platform ("Service"), you agree to be bound by these Terms of Service ("Terms"). If you do not agree to these Terms, do not use the Service. These Terms apply to all visitors, users, and others who access the Service.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">2. Use License</h2>
            <p>Permission is granted to use the Service for personal, non-commercial research purposes. You may not: (a) modify or copy the materials; (b) use the materials for any commercial purpose; (c) attempt to reverse engineer any software contained on the platform; (d) remove any copyright or proprietary notations; (e) transfer the materials to another person or "mirror" the materials on any other server.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">3. Disclaimer</h2>
            <p>The materials on the Service are provided on an "as is" basis. Preferred Stock Trader makes no warranties, expressed or implied, and hereby disclaims and negates all other warranties including, without limitation, implied warranties or conditions of merchantability, fitness for a particular purpose, or non-infringement of intellectual property or other violation of rights.</p>
            <p className="mt-2">The Service provides financial data and analysis tools for informational purposes only. Nothing on the Service constitutes financial, investment, or trading advice. You are solely responsible for your investment decisions.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">4. Limitations</h2>
            <p>In no event shall Preferred Stock Trader or its suppliers be liable for any damages (including, without limitation, damages for loss of data or profit, or due to business interruption) arising out of the use or inability to use the materials on the Service, even if Preferred Stock Trader or an authorized representative has been notified orally or in writing of the possibility of such damage.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">5. Accuracy of Materials</h2>
            <p>The materials appearing on the Service could include technical, typographical, or photographic errors. Preferred Stock Trader does not warrant that any of the materials on the Service are accurate, complete, or current. Preferred Stock Trader may make changes to the materials contained on the Service at any time without notice.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">6. Governing Law</h2>
            <p>These Terms shall be governed and construed in accordance with the laws of the United States, without regard to its conflict of law provisions. Your use of the Service may also be subject to other local, state, national, or international laws.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">7. Changes</h2>
            <p>Preferred Stock Trader reserves the right to revise these Terms at any time without notice. By using the Service, you agree to be bound by the current version of these Terms of Service.</p>
          </section>

          <section>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">8. Contact</h2>
            <p>If you have any questions about these Terms, please contact us through the platform.</p>
          </section>

        </div>
      </div>
    </PageShell>
  );
}
