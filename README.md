# Atelier — Smart Wardrobe & AI Outfit Stylist

A privacy-first, responsive (Mobile + PC) web application for cataloging your wardrobe with AI photo scanning, picking outfits using color theory, weather, trends, and occasion context, and saving your favorite looks.

## Zero-Server-Storage Privacy Architecture
**No user data, photos, accounts, or saved outfits are ever stored on the website server.**
Users choose where their closet lives:
1. **Local Browser Storage (`IndexedDB`)**: Stored privately on the user's device.
2. **Personal Google Drive (`drive.file` scope)**: Synced directly from the user's browser into an `Atelier Wardrobe` folder in their own Google Drive (`atelier-wardrobe.json`) so they can access their wardrobe on any phone or PC worldwide.

## Features
- **AI Photo Cataloging & Manual Overrides**: Upload one or multiple clothing photos; Gemini Vision (when a personal or server Gemini API key is configured) or the built-in Local Color & Smart Scan categorizes category, color, fabric, pattern, fit, seasonality, temperature range, and style tags. Every field can be edited manually.
- **Fashion & Color Science Outfit Stylist**: Matches outfits using 60-30-10 balance, neutral anchoring, complementary/analogous/tonal harmony, the Sandwich Method, silhouette proportion balance, live weather/temperature (Open-Meteo), current 2026 trends, and your occasion. Includes interactive piece swapping.
- **Saved Looks**: Save favorite outfits, track wear counts, and export/import JSON backups anytime.

## Run Locally
```bash
python server.py
```
Then open `http://localhost:8080` in your browser.

## Optional Environment Variables
- `PORT`: Listening port (defaults to `8080`).
- `GOOGLE_CLIENT_ID`: Default Google OAuth 2.0 Web Client ID for one-click Google Drive sync (users can also enter their own Client ID in the UI).
- `GEMINI_API_KEY`: Optional default Gemini Vision API key (users can also enter their own Gemini API key in **Storage & AI**, stored only in their own browser/Google Drive).
