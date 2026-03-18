import test from "node:test";
import assert from "node:assert/strict";

import { shouldFetchProData } from "../lib/proFetchGuard.ts";

test("does not fetch issuer preview while access token is missing", () => {
  assert.equal(
    shouldFetchProData({ isPro: true, accessToken: undefined }),
    false,
  );
});

test("fetches issuer preview when pro user has access token", () => {
  assert.equal(
    shouldFetchProData({ isPro: true, accessToken: "token" }),
    true,
  );
});

test("does not fetch issuer preview for non-pro users", () => {
  assert.equal(
    shouldFetchProData({ isPro: false, accessToken: "token" }),
    false,
  );
});
