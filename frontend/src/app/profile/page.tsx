import RequireAuth from "@/components/RequireAuth";
import ProfilePageClient from "./ProfilePageClient";
import { parseProfileTab } from "./parseProfileTab";

type ProfileSearchParams = { tab?: string | string[] };

export default async function ProfilePage({
  searchParams,
}: {
  searchParams: Promise<ProfileSearchParams>;
}) {
  const sp = await searchParams;
  const raw = sp.tab;
  const tabStr = Array.isArray(raw) ? raw[0] ?? null : raw ?? null;
  const initialTab = parseProfileTab(tabStr);

  return (
    <RequireAuth
      redirectPath="/profile"
      title="Profile"
      description="Log in to manage your profile and notification preferences."
    >
      <ProfilePageClient initialTab={initialTab} />
    </RequireAuth>
  );
}
