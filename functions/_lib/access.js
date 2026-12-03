/** Allowlist, site password gate, guest mode, and developer-role access control. */

export const DEFAULT_SITE_PASSWORD = "kelvinwong";
export const GUEST_EMAIL = "guest@local.browser";

export function verifySitePassword(password, env = {}) {
  const expected = String(env.SITE_PASSWORD || env.ATELIER_SITE_PASSWORD || DEFAULT_SITE_PASSWORD);
  return String(password || "") === expected;
}

export const DEFAULT_WHITELIST = new Set([
  "kelvinwong623@gmail.com",
  "plateskpl@gmail.com",
  "test@atelier.dev",
]);

export const DEFAULT_DEVELOPERS = new Set([
  "kelvinwong623@gmail.com",
  "test@atelier.dev",
]);

export const DEFAULT_TIER2 = new Set([]);

function parseEmailSet(raw, fallbackSet) {
  const clean = String(raw || "").trim();
  if (!clean) return new Set(fallbackSet);
  return new Set(
    clean
      .split(",")
      .map((e) => e.trim().toLowerCase())
      .filter(Boolean)
  );
}

export function evaluateAccess(email, env = {}, devTierOverride = null) {
  const clean = String(email || "").trim().toLowerCase();

  if (clean === GUEST_EMAIL) {
    return {
      allowed: true,
      email: GUEST_EMAIL,
      is_guest: true,
      is_developer: false,
      role: "guest",
      tier: 0,
      tier_label: "Guest (Local Only)",
      max_wardrobe_items: 200,
      features: {
        all_features: false,
        developer_tools: false,
        cloud_storage: false,
        trip_planner: false,
      },
    };
  }

  if (!clean || !clean.includes("@")) {
    return {
      allowed: false,
      email: clean,
      is_guest: false,
      is_developer: false,
      role: "blocked",
      tier: 0,
      features: { all_features: false, developer_tools: false, cloud_storage: false, trip_planner: false },
      error: "A valid allowlisted email address is required.",
    };
  }

  const whitelist = parseEmailSet(env.WHITELIST_EMAILS || env.ATELIER_WHITELIST_EMAILS, DEFAULT_WHITELIST);
  const developers = parseEmailSet(env.DEVELOPER_EMAILS || env.ATELIER_DEVELOPER_EMAILS, DEFAULT_DEVELOPERS);
  const tier2 = parseEmailSet(env.TIER2_EMAILS || env.ATELIER_TIER2_EMAILS, DEFAULT_TIER2);
  const isDev = developers.has(clean);
  const isTier2 = isDev || tier2.has(clean);
  const allowed = whitelist.has(clean) || isTier2;

  if (!allowed) {
    return {
      allowed: false,
      email: clean,
      is_guest: false,
      is_developer: false,
      role: "blocked",
      tier: 0,
      features: { all_features: false, developer_tools: false, cloud_storage: false, trip_planner: false },
      error: `'${clean}' is not on the Tanuki Wardrobe allowlist.`,
    };
  }

  const isPreviewTier1 = isDev && Number(devTierOverride) === 1;
  const tier = isPreviewTier1 ? 1 : isTier2 ? 2 : 1;
  return {
    allowed: true,
    email: clean,
    is_guest: false,
    is_developer: isDev,
    role: isDev ? "developer" : isTier2 ? "tier2" : "member",
    tier,
    tier_label: isPreviewTier1 ? "Developer (Previewing Tier 1)" : isDev ? "Developer (Tier 2)" : tier === 2 ? "Tier 2 · Plus" : "Tier 1 · Standard",
    max_wardrobe_items: isDev ? null : 400,
    features: {
      all_features: isDev && !isPreviewTier1,
      developer_tools: isDev,
      cloud_storage: true,
      trip_planner: isTier2 && !isPreviewTier1,
    },
  };
}
