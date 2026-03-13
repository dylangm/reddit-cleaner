#!/usr/bin/env python3
"""
Reddit Comment Cleaner
Fetches your Reddit comments, uses Claude AI to flag non-PC ones,
shows a preview, and deletes only after your confirmation.

Requirements:
    pip install praw anthropic

Setup:
    1. Create a Reddit "script" app at https://www.reddit.com/prefs/apps
    2. Get your Anthropic API key at https://console.anthropic.com
    3. Fill in the CONFIG section below
"""

import time
import praw
import anthropic

# ─────────────────────────────────────────
#  CONFIG — fill these in before running
# ─────────────────────────────────────────
REDDIT_CLIENT_ID     = "YOUR_CLIENT_ID"
REDDIT_CLIENT_SECRET = "YOUR_CLIENT_SECRET"
REDDIT_USERNAME      = "YOUR_REDDIT_USERNAME"
REDDIT_PASSWORD      = "YOUR_REDDIT_PASSWORD"
REDDIT_USER_AGENT    = "reddit_cleaner/1.0 by YOUR_REDDIT_USERNAME"

ANTHROPIC_API_KEY    = "YOUR_ANTHROPIC_API_KEY"

# How many recent comments to scan (None = all, can be slow for old accounts)
COMMENT_LIMIT        = 500

# Pause between Claude API calls to avoid rate limits (seconds)
API_DELAY            = 0.5
# ─────────────────────────────────────────


def is_non_pc(comment_body: str, client: anthropic.Anthropic) -> tuple[bool, str]:
    """Ask Claude whether a comment is non-PC. Returns (flagged, reason)."""
    prompt = f"""You are a content moderation assistant. Your job is to decide whether a Reddit comment would be considered offensive, hateful, politically incorrect, or inappropriate by today's mainstream social standards.

Comment to evaluate:
\"\"\"
{comment_body}
\"\"\"

Reply with ONLY a JSON object in this exact format (no markdown, no explanation):
{{"flagged": true, "reason": "one-sentence reason"}}
or
{{"flagged": false, "reason": ""}}"""

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=150,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()

    # Parse the JSON response
    import json
    try:
        result = json.loads(raw)
        return bool(result.get("flagged", False)), result.get("reason", "")
    except json.JSONDecodeError:
        # Fallback: check for "true" in response
        flagged = '"flagged": true' in raw.lower()
        return flagged, "Unable to parse reason"


def truncate(text: str, max_len: int = 120) -> str:
    return text[:max_len].replace("\n", " ") + ("…" if len(text) > max_len else "")


def main():
    print("=" * 60)
    print("  Reddit Comment Cleaner (powered by Claude AI)")
    print("=" * 60)

    # ── Connect to Reddit ──────────────────────────────────────
    print("\n[1/4] Connecting to Reddit...")
    reddit = praw.Reddit(
        client_id=REDDIT_CLIENT_ID,
        client_secret=REDDIT_CLIENT_SECRET,
        username=REDDIT_USERNAME,
        password=REDDIT_PASSWORD,
        user_agent=REDDIT_USER_AGENT,
    )
    me = reddit.user.me()
    print(f"      Logged in as: u/{me.name}")

    # ── Connect to Anthropic ───────────────────────────────────
    print("[2/4] Connecting to Anthropic Claude API...")
    anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    print("      Connected.")

    # ── Fetch comments ─────────────────────────────────────────
    print(f"\n[3/4] Fetching up to {COMMENT_LIMIT or 'all'} comments...")
    comments = list(me.comments.new(limit=COMMENT_LIMIT))
    total = len(comments)
    print(f"      Found {total} comment(s). Scanning with Claude...\n")

    flagged_comments = []

    for i, comment in enumerate(comments, 1):
        body = comment.body
        # Skip already-deleted comments
        if body in ("[deleted]", "[removed]", ""):
            print(f"  [{i:>{len(str(total))}}/{total}] SKIP  (already deleted)")
            continue

        print(f"  [{i:>{len(str(total))}}/{total}] Checking: \"{truncate(body, 60)}\"", end="", flush=True)
        flagged, reason = is_non_pc(body, anthropic_client)

        if flagged:
            flagged_comments.append((comment, reason))
            print(f" → ⚠️  FLAGGED")
        else:
            print(f" → ✅ OK")

        time.sleep(API_DELAY)

    # ── Preview & confirm ──────────────────────────────────────
    print("\n" + "=" * 60)
    print(f"[4/4] Scan complete. {len(flagged_comments)} comment(s) flagged.\n")

    if not flagged_comments:
        print("Nothing to delete. Your comment history looks clean! 🎉")
        return

    print("─── FLAGGED COMMENTS PREVIEW ───────────────────────────────\n")
    for idx, (comment, reason) in enumerate(flagged_comments, 1):
        permalink = f"https://reddit.com{comment.permalink}"
        print(f"  #{idx}")
        print(f"  Subreddit : r/{comment.subreddit.display_name}")
        print(f"  Date      : {time.strftime('%Y-%m-%d', time.localtime(comment.created_utc))}")
        print(f"  Reason    : {reason}")
        print(f"  Link      : {permalink}")
        print(f"  Content   : \"{truncate(comment.body, 200)}\"")
        print()

    print(f"─── {len(flagged_comments)} comment(s) will be deleted ───────────────────────────")
    confirm = input("\nType  YES  to delete all flagged comments, or anything else to cancel: ").strip()

    if confirm != "YES":
        print("\nCancelled. No comments were deleted.")
        return

    # ── Delete ─────────────────────────────────────────────────
    print()
    deleted = 0
    for comment, reason in flagged_comments:
        try:
            comment.delete()
            deleted += 1
            print(f"  ✓ Deleted comment #{deleted}: \"{truncate(comment.body, 60)}\"")
            time.sleep(0.3)  # be polite to Reddit's API
        except Exception as e:
            print(f"  ✗ Failed to delete a comment: {e}")

    print(f"\n✅ Done! {deleted}/{len(flagged_comments)} comment(s) deleted.")


if __name__ == "__main__":
    main()
