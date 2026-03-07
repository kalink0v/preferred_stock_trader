import type { DefaultSession } from "next-auth";

declare module "next-auth" {
  interface Session {
    accessToken?: string;
    user: {
      id: string;
      displayName?: string | null;
      subscriptionTier?: string;
      isAdmin?: boolean;
    } & DefaultSession["user"];
  }

  interface User {
    accessToken?: string;
    displayName?: string | null;
    subscriptionTier?: string;
    isAdmin?: boolean;
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    accessToken?: string;
    displayName?: string | null;
    subscriptionTier?: string;
    isAdmin?: boolean;
  }
}
