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

export function evaluateAccess(email, env = {}) {
  const clean = String(email || "").trim().toLowerCase();

  if (clean === GUEST_EMAIL) {
    return {
      allowed: true,
      email: GUEST_EMAIL,
      is_guest: true,
      is_developer: false,
      role: "guest",
      max_wardrobe_items: 200,
      features: {
        all_features: false,
        developer_tools: false,
        cloud_storage: false,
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
      features: { all_features: false, developer_tools: false, cloud_storage: false },
      error: "A valid allowlisted email address is required.",
    };
  }

  const whitelist = parseEmailSet(env.WHITELIST_EMAILS || env.ATELIER_WHITELIST_EMAILS, DEFAULT_WHITELIST);
  const developers = parseEmailSet(env.DEVELOPER_EMAILS || env.ATELIER_DEVELOPER_EMAILS, DEFAULT_DEVELOPERS);
  const allowed = whitelist.has(clean) || developers.has(clean);
  const isDev = allowed && developers.has(clean);

  if (!allowed) {
    return {
      allowed: false,
      email: clean,
      is_guest: false,
      is_developer: false,
      role: "blocked",
      features: { all_features: false, developer_tools: false, cloud_storage: false },
      error: `'${clean}' is not on the Atelier Wardrobe allowlist.`,
    };
  }

  return {
    allowed: true,
    email: clean,
    is_guest: false,
    is_developer: isDev,
    role: isDev ? "developer" : "member",
    max_wardrobe_items: isDev ? null : 400,
    features: {
      all_features: isDev,
      developer_tools: isDev,
      cloud_storage: true,
    },
  };
}
