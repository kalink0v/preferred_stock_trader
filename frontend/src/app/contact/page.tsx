"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { apiPost } from "@/lib/apiClient";
import {
  PageShell,
  PageHeader,
  Card,
  FormField,
  Input,
  Select,
  Textarea,
  Button,
} from "@/components/ui";

type ContactFormData = {
  name: string;
  email: string;
  subject: string;
  message: string;
};

const SUBJECT_OPTIONS = [
  { value: "General Inquiry", label: "General Inquiry" },
  { value: "Technical Support", label: "Technical Support" },
  { value: "Billing & Subscriptions", label: "Billing & Subscriptions" },
  { value: "Feature Request", label: "Feature Request" },
  { value: "Data Issue", label: "Data / Market Data Issue" },
  { value: "Other", label: "Other" },
] as const;

export default function ContactPage() {
  const [formData, setFormData] = useState<ContactFormData>({
    name: "",
    email: "",
    subject: "",
    message: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleInputChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (error) setError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!formData.name.trim() || !formData.email.trim() || !formData.subject || !formData.message.trim()) {
      setError("Please fill in all fields.");
      return;
    }

    if (formData.message.trim().length < 10) {
      setError("Please provide a more detailed message (at least 10 characters).");
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      await apiPost<{ status: string; message: string }>(
        "/api/contact",
        formData
      );

      setSubmitted(true);
      // Reset form on success (though not shown)
      setFormData({ name: "", email: "", subject: "", message: "" });
    } catch (err: any) {
      console.error("Contact form error:", err);
      setError(
        err?.message ||
          "Failed to send your message. Please try again or email us directly at kalinko@preferredstocktrader.com."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const resetForm = () => {
    setSubmitted(false);
    setError(null);
    setFormData({ name: "", email: "", subject: "", message: "" });
  };

  if (submitted) {
    return (
      <PageShell variant="detail">
        <div className="mx-auto max-w-2xl">
          <PageHeader
            title="Message Received"
            subtitle="Thank you for reaching out"
          />

          <Card variant="elevated" className="p-10 text-center">
            <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-green-500/10">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="h-8 w-8 text-green-500"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 13l4 4L19 7"
                />
              </svg>
            </div>

            <h3 className="mb-3 text-2xl font-semibold text-[var(--ds-text-primary)]">
              We've received your message
            </h3>
            <p className="mb-8 text-[var(--ds-text-secondary)]">
              Thank you. Our team will review your inquiry and respond as soon as possible.
              You should hear back within 1-2 business days.
            </p>

            <div className="flex flex-col gap-3 sm:flex-row">
              <Button onClick={resetForm} variant="secondary" className="flex-1">
                Send Another Message
              </Button>
              <Link href="/" className="flex-1">
                <Button className="w-full">Return to Home</Button>
              </Link>
            </div>

            <p className="mt-8 text-xs text-[var(--ds-text-muted)]">
              Business email: kalinko@preferredstocktrader.com
            </p>
          </Card>
        </div>
      </PageShell>
    );
  }

  return (
    <PageShell variant="detail">
      <div className="mx-auto max-w-2xl">
        <PageHeader
          title="Contact Us"
          subtitle="We're here to help. Reach out with any questions or feedback."
        />

        <Card variant="elevated" className="p-8">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
              <FormField label="Your Name" required>
                <Input
                  name="name"
                  value={formData.name}
                  onChange={handleInputChange}
                  placeholder="John Doe"
                  required
                  disabled={submitting}
                />
              </FormField>

              <FormField label="Email Address" required>
                <Input
                  type="email"
                  name="email"
                  value={formData.email}
                  onChange={handleInputChange}
                  placeholder="you@example.com"
                  required
                  disabled={submitting}
                />
              </FormField>
            </div>

            <FormField label="Subject" required>
              <Select
                name="subject"
                value={formData.subject}
                onChange={handleInputChange}
                required
                disabled={submitting}
              >
                <option value="">Select a topic...</option>
                {SUBJECT_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </FormField>

            <FormField label="Message" required>
              <Textarea
                name="message"
                value={formData.message}
                onChange={handleInputChange}
                placeholder="Please describe your inquiry in detail..."
                rows={6}
                required
                disabled={submitting}
              />
            </FormField>

            {error && (
              <div className="rounded-lg border border-red-500/30 bg-red-950/50 p-4 text-sm text-red-400">
                {error}
              </div>
            )}

            <div className="flex flex-col gap-3 pt-4 sm:flex-row">
              <Button
                type="submit"
                disabled={submitting}
                className="flex-1"
                size="lg"
              >
                {submitting ? "Sending Message..." : "Send Message"}
              </Button>

              <Link href="/" className="flex-1 sm:hidden">
                <Button variant="secondary" className="w-full" type="button">
                  Cancel
                </Button>
              </Link>
            </div>

            <p className="text-center text-xs text-[var(--ds-text-muted)]">
              Or email us directly at{" "}
              <a
                href="mailto:kalinko@preferredstocktrader.com"
                className="text-[var(--ds-text-primary)] hover:underline"
              >
                kalinko@preferredstocktrader.com
              </a>
            </p>
          </form>
        </Card>

        <div className="mt-8 text-center text-sm text-[var(--ds-text-secondary)]">
          <p>
            We typically respond within 1-2 business days. For urgent matters,
            please use the direct email above.
          </p>
        </div>
      </div>
    </PageShell>
  );
}
