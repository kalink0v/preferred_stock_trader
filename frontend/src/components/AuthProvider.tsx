"use client";

import type { ReactNode } from "react";
import { SessionProvider } from "next-auth/react";

type AuthProviderProps = {
  children: ReactNode;
};

export default function AuthProvider({ children }: AuthProviderProps) {
  // refetchInterval: proactively re-run the JWT callback every 5 minutes so
  // backend access tokens are renewed silently before they expire, preventing
  // API calls from ever seeing a 401 due to token expiry.
  // refetchOnWindowFocus: also refresh when the user returns to the tab after
  // a period of inactivity.
  return (
    <SessionProvider refetchInterval={300} refetchOnWindowFocus={true}>
      {children}
    </SessionProvider>
  );
}
