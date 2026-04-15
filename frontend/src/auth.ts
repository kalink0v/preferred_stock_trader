import type { NextAuthOptions } from "next-auth";
import Credentials from "next-auth/providers/credentials";

type BackendLoginResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: {
    id: number;
    email: string;
    display_name: string | null;
    subscription_tier: string;
    subscription_valid_until: string | null;
    is_admin: boolean;
  };
};

type BackendRefreshResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  subscription_tier: string;
  subscription_valid_until: string | null;
};

const getBackendBaseUrl = (): string =>
  (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const getUserLabel = (user: BackendLoginResponse["user"]): string =>
  user.display_name?.trim() || user.email.split("@", 1)[0] || user.email;

async function refreshBackendTokens(refreshToken: string): Promise<BackendRefreshResponse | null> {
  const res = await fetch(`${getBackendBaseUrl()}/api/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) {
    return null;
  }
  return (await res.json()) as BackendRefreshResponse;
}

export const authOptions: NextAuthOptions = {
  secret: (() => {
    const s = process.env.NEXTAUTH_SECRET;
    if (!s) {
      throw new Error(
        "NEXTAUTH_SECRET environment variable is required. " +
          "Set it in your .env.local file or environment.",
      );
    }
    return s;
  })(),
  session: { strategy: "jwt" },
  pages: { signIn: "/login" },
  providers: [
    Credentials({
      name: "Email and Password",
      credentials: {
        email: { label: "Email", type: "email" },
        password: { label: "Password", type: "password" },
      },
      async authorize(credentials) {
        const email =
          typeof credentials?.email === "string" ? credentials.email.trim().toLowerCase() : "";
        const password =
          typeof credentials?.password === "string" ? credentials.password : "";

        if (!email || !password) {
          return null;
        }

        const response = await fetch(`${getBackendBaseUrl()}/api/auth/login`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          cache: "no-store",
          body: JSON.stringify({ email, password }),
        });

        if (!response.ok) {
          return null;
        }

        const data = (await response.json()) as BackendLoginResponse;

        return {
          id: String(data.user.id),
          email: data.user.email,
          name: getUserLabel(data.user),
          displayName: data.user.display_name,
          subscriptionTier: data.user.subscription_tier,
          subscriptionValidUntil: data.user.subscription_valid_until ?? null,
          isAdmin: data.user.is_admin,
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          accessTokenExpires: Math.floor(Date.now() / 1000) + data.expires_in,
        };
      },
    }),
  ],
  callbacks: {
    async jwt({ token, user, trigger, session }) {
      if (user) {
        token.sub = user.id;
        token.email = user.email ?? token.email;
        token.name = user.name ?? token.name;
        token.displayName = user.displayName ?? null;
        token.subscriptionTier = user.subscriptionTier ?? "free";
        token.subscriptionValidUntil = user.subscriptionValidUntil ?? null;
        token.isAdmin = Boolean(user.isAdmin);
        token.accessToken = user.accessToken;
        token.refreshToken = user.refreshToken;
        token.accessTokenExpires = user.accessTokenExpires;
        token.refreshError = undefined;
        token.refreshFailures = 0;
      }

      if (trigger === "update" && session) {
        const s = session as {
          subscriptionTier?: string;
          subscriptionValidUntil?: string | null;
          accessToken?: string;
          refreshToken?: string;
          accessTokenExpires?: number;
        };
        if (typeof s.subscriptionTier === "string") {
          token.subscriptionTier = s.subscriptionTier;
        }
        if ("subscriptionValidUntil" in s) {
          token.subscriptionValidUntil = s.subscriptionValidUntil ?? null;
        }
        if (typeof s.accessToken === "string" && s.accessToken.length > 0) {
          token.accessToken = s.accessToken;
          token.refreshError = undefined;
          token.refreshFailures = 0;
        }
        if (typeof s.refreshToken === "string" && s.refreshToken.length > 0) {
          token.refreshToken = s.refreshToken;
        }
        if (typeof s.accessTokenExpires === "number") {
          token.accessTokenExpires = s.accessTokenExpires;
        }
      }

      const now = Math.floor(Date.now() / 1000);
      const refreshSkewSeconds = 120;
      const refreshToken =
        typeof token.refreshToken === "string" ? token.refreshToken : "";
      const expiresAt =
        typeof token.accessTokenExpires === "number" ? token.accessTokenExpires : 0;
      // Allow up to 3 consecutive refresh failures before permanently marking
      // the session as expired. This prevents a single transient network error
      // or a one-off race condition from permanently locking the user out.
      const MAX_REFRESH_FAILURES = 3;
      const refreshFailures =
        typeof token.refreshFailures === "number" ? token.refreshFailures : 0;

      if (
        refreshToken.length > 0 &&
        expiresAt > 0 &&
        now >= expiresAt - refreshSkewSeconds &&
        refreshFailures < MAX_REFRESH_FAILURES
      ) {
        const refreshed = await refreshBackendTokens(refreshToken);
        if (refreshed) {
          token.accessToken = refreshed.access_token;
          token.refreshToken = refreshed.refresh_token;
          token.accessTokenExpires = now + refreshed.expires_in;
          // Sync subscription status from DB on every token rotation so tier
          // changes (upgrades / cancellations) propagate without a re-login.
          token.subscriptionTier = refreshed.subscription_tier ?? token.subscriptionTier;
          token.subscriptionValidUntil = refreshed.subscription_valid_until ?? null;
          token.refreshError = undefined;
          token.refreshFailures = 0;
        } else {
          const newFailures = refreshFailures + 1;
          token.refreshFailures = newFailures;
          if (newFailures >= MAX_REFRESH_FAILURES) {
            token.refreshError = true;
          }
        }
      }

      return token;
    },
    async session({ session, token }) {
      session.user = {
        ...session.user,
        id: token.sub ?? "",
        email: token.email ?? session.user?.email ?? "",
        name: token.name ?? session.user?.name ?? token.email ?? "",
        displayName: token.displayName ?? null,
        subscriptionTier: token.subscriptionTier ?? "free",
        subscriptionValidUntil: token.subscriptionValidUntil ?? null,
        isAdmin: Boolean(token.isAdmin),
      };
      session.accessToken = token.accessToken;
      session.refreshToken = token.refreshToken;
      session.accessTokenExpires = token.accessTokenExpires;
      session.error = token.refreshError ? "RefreshAccessTokenError" : undefined;
      return session;
    },
  },
};
