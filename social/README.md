# Daily Instagram automation – Laureate Construction

Every day a GitHub Action runs `daily_post.py`:
1. Picks the content pillar (rotates through `brand.json`).
2. Uses the next unused real photo from `social/photos/` (Claude looks at it and writes a matching caption). If no photos are left, it renders a branded graphic card.
3. Claude writes caption, hashtags, alt text. Output goes to `social/out/`, log in `social/history.json`.
4. Publishes via the Instagram Graph API.

## One-time setup
1. Instagram account must be **Business/Creator**, linked to a Facebook Page. Create a Meta developer app with `instagram_content_publish` permission; get a long-lived token and the Instagram user ID.
2. Repo **Settings → Secrets and variables → Actions**:
   - Secrets: `ANTHROPIC_API_KEY`, `IG_USER_ID`, `IG_ACCESS_TOKEN`
   - Variable `PUBLIC_BASE_URL` (optional): Instagram must fetch the image from a public URL. Default is raw.githubusercontent.com, which works only if the repo is **public**; for a private repo point this at your website/CDN that serves the repo files.
   - Variable `REQUIRE_APPROVAL=1` (optional): posts wait until you set `"approved": true` in `history.json`.
3. Run the workflow manually with `dry_run=true` first. Long-lived tokens expire in ~60 days: refresh them.

Edit `brand.json` to change voice, hashtags, pillars and CTA. Drop project photos into `social/photos/`.
