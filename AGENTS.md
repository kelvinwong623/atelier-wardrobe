# Project Guidelines — Atelier Wardrobe

## Git & Repository Workflow
- Whenever a major feature, refactor, bug fix, or logical milestone is completed and verified, stage the changes, create a clear descriptive Git commit, and push it to `origin/main` (`https://github.com/kelvinwong623/atelier-wardrobe.git`).
- Run `python -m unittest discover -s tests -v` before committing backend or stylist logic changes to ensure tests pass.
- Never commit secrets, API keys, `.env` files, or user wardrobe data.

## Privacy & Storage Architecture
- **Zero Server Storage**: Never store user accounts, wardrobe items, uploaded photos, saved outfits, or user API keys on the server disk or in a server database.
- All user data must remain client-owned in Browser `IndexedDB` (`LocalBrowserStore`) or the user's personal Google Drive (`GoogleDriveStore`).
