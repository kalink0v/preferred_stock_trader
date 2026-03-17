import type { DefaultSession } from "next-auth";

declare module "next-auth" {
  interface Session {
    accessToken?: string;
    user: {
      id: string;
      displayName?: string | null;
      subscriptionTier?: string;
      subscriptionValidUntil?: string | null;
      isAdmin?: boolean;
    } & DefaultSession["user"];
  }

  interface User {
    accessToken?: string;
    displayName?: string | null;
    subscriptionTier?: string;
    subscriptionValidUntil?: string | null;
    isAdmin?: boolean;
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    accessToken?: string;
    displayName?: string | null;
    subscriptionTier?: string;
    subscriptionValidUntil?: string | null;
    isAdmin?: boolean;
  }
}
