# Atelier — Smart Wardrobe & AI Outfit Stylist

A privacy-first, responsive (Mobile + PC) web application for cataloging your wardrobe with AI photo scanning, picking outfits using color theory, weather, trends, and occasion context, and saving your favorite looks.

## Zero-Server-Storage Privacy Architecture
**No user data, photos, accounts, or saved outfits are ever stored on the website server.**
Users choose where their closet lives:
1. **Local Browser Storage (`IndexedDB`)**: Stored privately on the user's device (including Guest mode).
2. **Personal Google Drive (`drive.file` scope)**: Synced directly from the user's browser into an `Atelier Wardrobe` folder in their own Google Drive (`atelier-wardrobe.json`) so they can access their wardrobe on any phone or PC worldwide.

## Deploy for Free on Cloudflare Pages (Recommended for Scale)
Cloudflare Pages serves static assets (`static/`) with **unlimited free bandwidth**, **zero cold starts**, and **100,000 free Pages Function requests/day** via `functions/api/[[path]].js`.

1. Sign in to [Cloudflare Dashboard](https://dash.cloudflare.com/) → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**.
2. Select **`kelvinwong623/atelier-wardrobe`**.
3. Set build configuration:
   - **Framework preset**: `None`
   - **Build command**: *(leave blank)*
   - **Build output directory**: `static`
4. Click **Save and Deploy**. Every future `git push` to `main` auto-deploys!

### Optional Environment Variables (Cloudflare Pages → Settings → Environment variables)
- `GOOGLE_CLIENT_ID`: Default Google OAuth 2.0 Web Client ID for one-click Google Drive sync (add your `*.pages.dev` URL under Authorized JavaScript origins in Google Cloud Console).
- `ATELIER_WHITELIST_EMAILS`: Comma-separated allowlisted emails (defaults to `kelvinwong623@gmail.com,plateskpl@gmail.com,test@atelier.dev`).
- `ATELIER_DEVELOPER_EMAILS`: Comma-separated developer emails with all features enabled (defaults to `kelvinwong623@gmail.com,test@atelier.dev`).
- `GEMINI_API_KEY`: Optional server fallback Gemini key (if omitted, users enter their own Gemini API key in **Settings** using their own quota, or use Local Color & Smart Scan).

## Run Locally (Python)
```bash
python server.py
```
Then open `http://localhost:8080` in your browser.
