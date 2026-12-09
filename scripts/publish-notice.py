#!/usr/bin/env python3
"""Create, sync, and Ed25519-sign SuperInt's channels/notices-v1.json feed.

Supports two workflows (combining manual broadcast + secondary public aggregation):
  1. Manual one-click broadcast (`add`):
     python3 scripts/publish-notice.py add \\
       --provider codex --kind reset \\
       --title "Codex 额度已重置" \\
       --summary "OpenAI 官方发放新一轮限时额度重置" \\
       --url "https://x.com/thsottiaux/status/..." \\
       --hours 72 \\
       --key /abs/path/to/preview-private.key \\
       --out /path/to/superint-releases/channels/notices-v1.json

  2. Secondary aggregation from public open feeds (`sync-public`):
     python3 scripts/publish-notice.py sync-public \\
       --key-env SUPERINT_SIGNING_KEY_B64 \\
       --out /path/to/superint-releases/channels/notices-v1.json

Works both inside the private `superint` repo (using `cmd/update-feed`) and
completely standalone inside the public `superint-releases` GitHub Actions
workflow (using Go stdlib `crypto/ed25519` with zero external dependencies).
"""

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PUBKEY_FILE = ROOT / "release" / "preview-public.key"
EMBEDDED_PUBLIC_KEY = "bchRN7Nb2v6zlqS5+Xew75NB9VsSisWdqpEJLlYMMi4="
DEFAULT_DIDCODEXRESET_URL = "https://didcodexreset.com/openapi/v1/records/latest"
FEED_RENEW_MARGIN_DAYS = 7

ALLOWED_LINK_HOSTS = (
    "x.com",
    "twitter.com",
    "openai.com",
    "chatgpt.com",
    "anthropic.com",
    "claude.ai",
    "claude.com",
    "ai.google.dev",
    "deepmind.google",
    "blog.google",
    "status.cloud.google.com",
    "codebuddy.cn",
    "workbuddy.ai",
    "github.com",
    "didcodexreset.com",
    "tokenresets.com",
    "superint.cc",
)

STANDALONE_SIGNER_GO = r'''package main

import (
	"bytes"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"
)

type envelope struct {
	Payload   string `json:"payload"`
	Signature string `json:"signature"`
}

type noticeItem struct {
	ID          string    `json:"id"`
	Kind        string    `json:"kind"`
	Provider    string    `json:"provider,omitempty"`
	Title       string    `json:"title"`
	Summary     string    `json:"summary,omitempty"`
	URL         string    `json:"url,omitempty"`
	SourceLabel string    `json:"sourceLabel,omitempty"`
	StartsAt    time.Time `json:"startsAt,omitzero"`
	ExpiresAt   time.Time `json:"expiresAt"`
	Priority    int       `json:"priority,omitempty"`
}

type noticeFeed struct {
	Schema      int          `json:"schema"`
	Product     string       `json:"product"`
	PublishedAt time.Time    `json:"publishedAt"`
	ExpiresAt   time.Time    `json:"expiresAt"`
	Items       []noticeItem `json:"items"`
}

func main() {
	input := flag.String("input", "", "")
	keyPath := flag.String("key", "", "")
	keyEnv := flag.String("key-env", "", "")
	expectedPub := flag.String("public-key", "", "")
	outPath := flag.String("out", "", "")
	flag.Parse()

	raw, err := os.ReadFile(*input)
	if err != nil {
		fatal(err)
	}
	var feed noticeFeed
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&feed); err != nil || dec.Decode(new(any)) != io.EOF {
		fatal(fmt.Errorf("invalid unsigned notices feed: %v", err))
	}
	payload, err := json.Marshal(feed)
	if err != nil {
		fatal(err)
	}

	var keyBytes []byte
	if *keyPath != "" {
		b, err := os.ReadFile(*keyPath)
		if err != nil {
			fatal(err)
		}
		keyBytes = b
	} else {
		b, err := base64.StdEncoding.DecodeString(strings.TrimSpace(os.Getenv(*keyEnv)))
		if err != nil {
			fatal(fmt.Errorf("invalid base64 key in %s", *keyEnv))
		}
		keyBytes = b
	}
	if len(keyBytes) != ed25519.PrivateKeySize {
		fatal(fmt.Errorf("expected %d-byte Ed25519 private key, got %d", ed25519.PrivateKeySize, len(keyBytes)))
	}
	priv := ed25519.PrivateKey(keyBytes)
	derived := ed25519.NewKeyFromSeed(priv[:ed25519.SeedSize])
	if !bytes.Equal(priv, derived) {
		fatal(fmt.Errorf("corrupt Ed25519 private key"))
	}
	pub := priv.Public().(ed25519.PublicKey)
	pubB64 := base64.StdEncoding.EncodeToString(pub)
	if *expectedPub != "" && strings.TrimSpace(*expectedPub) != pubB64 {
		fatal(fmt.Errorf("signing key public mismatch"))
	}

	sig := ed25519.Sign(priv, payload)
	if !ed25519.Verify(pub, payload, sig) {
		fatal(fmt.Errorf("signature self-check failed"))
	}
	env := envelope{
		Payload:   base64.StdEncoding.EncodeToString(payload),
		Signature: base64.StdEncoding.EncodeToString(sig),
	}
	outBytes, err := json.MarshalIndent(env, "", "  ")
	if err != nil {
		fatal(err)
	}
	outBytes = append(outBytes, '\n')
	if err := os.MkdirAll(filepath.Dir(*outPath), 0o755); err != nil {
		fatal(err)
	}
	tmp, err := os.CreateTemp(filepath.Dir(*outPath), ".notices-sign-*")
	if err != nil {
		fatal(err)
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName)
	if _, err := tmp.Write(outBytes); err != nil {
		tmp.Close()
		fatal(err)
	}
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		fatal(err)
	}
	if err := tmp.Close(); err != nil {
		fatal(err)
	}
	if err := os.Chmod(tmpName, 0o644); err != nil {
		fatal(err)
	}
	if err := os.Rename(tmpName, *outPath); err != nil {
		fatal(err)
	}
	_ = json.NewEncoder(os.Stdout).Encode(map[string]any{
		"status":    "signed",
		"output":    *outPath,
		"publicKey": pubB64,
	})
}

func fatal(err error) {
	fmt.Fprintln(os.Stderr, err)
	os.Exit(1)
}
'''


def fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(raw):
    if raw is None or raw == "":
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s.isdigit():
        iv = int(s)
        if iv > 1_000_000_000_000:
            return datetime.fromtimestamp(iv / 1000.0, tz=timezone.utc)
        if iv > 1_000_000_000:
            return datetime.fromtimestamp(iv, tz=timezone.utc)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def is_safe_url(raw: str) -> bool:
    if not raw:
        return True
    u = urllib.parse.urlparse(raw.strip())
    if u.scheme != "https" or not u.hostname:
        return False
    host = u.hostname.lower()
    return any(host == a or host.endswith("." + a) for a in ALLOWED_LINK_HOSTS)


def load_existing_feed(out_path: Path, now: datetime) -> tuple[list[dict], datetime | None]:
    if not out_path.exists():
        return [], None
    try:
        raw = json.loads(out_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "payload" in raw:
            payload = json.loads(base64.b64decode(raw["payload"]).decode("utf-8"))
        else:
            payload = raw
        items = payload.get("items", []) if isinstance(payload, dict) else []
        feed_exp = parse_utc(payload.get("expiresAt", "")) if isinstance(payload, dict) else None
    except Exception:
        return [], None
    kept = []
    for it in items:
        exp = parse_utc(it.get("expiresAt", ""))
        if exp and exp > now:
            kept.append(it)
    return kept, feed_exp


def make_safe_id(prefix: str, seed: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", seed).strip("-")[:32]
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8]
    raw = f"{prefix}-{slug}-{digest}" if slug else f"{prefix}-{digest}"
    return raw[:64]


def fetch_didcodexreset(url: str, now: datetime, max_age_hours: int) -> list[dict]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "SuperInt-NoticeAggregator/1"},
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        data = json.loads(res.read(256 * 1024).decode("utf-8"))

    records = []
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        if data.get("ok") is False:
            return []
        for key in ("records", "data", "items", "list"):
            val = data.get(key)
            if isinstance(val, list):
                records = val
                break
            if isinstance(val, dict):
                records = [val]
                break
        if not records and any(
            k in data for k in ("id", "signalId", "title", "url", "announcedAt", "resetAt", "createdAt")
        ):
            records = [data]

    out = []
    cutoff = now - timedelta(hours=max_age_hours)
    for rec in records[:10]:
        if not isinstance(rec, dict):
            continue
        conf = rec.get("confidence")
        if isinstance(conf, (int, float)) and conf < 0.7:
            continue

        # Parse authoritative event timestamp; never fabricate `now` for undated records.
        ts = None
        for k in (
            "completedAt",
            "effectiveAt",
            "announcedAt",
            "publishedAt",
            "published_at",
            "resetAt",
            "reset_at",
            "createdAt",
            "created_at",
            "timestamp",
            "date",
        ):
            ts = parse_utc(rec.get(k))
            if ts:
                break
        if ts is None or ts < cutoff:
            continue

        expires = ts + timedelta(hours=max_age_hours)
        if expires <= now:
            continue

        link = ""
        src_obj = rec.get("source") if isinstance(rec.get("source"), dict) else {}
        for cand in (
            src_obj.get("url"),
            rec.get("sourceUrl"),
            rec.get("source_url"),
            rec.get("tweetUrl"),
            rec.get("tweet_url"),
            rec.get("url"),
            rec.get("link"),
        ):
            s = str(cand or "").strip()
            if s and is_safe_url(s):
                link = s
                break
        if not link:
            author_obj = rec.get("author") if isinstance(rec.get("author"), dict) else {}
            handle = str(src_obj.get("handle") or author_obj.get("handle") or "").strip().lstrip("@")
            post_id = str(src_obj.get("postId") or rec.get("id") or "").strip()
            if handle and post_id.isdigit():
                cand = f"https://x.com/{handle}/status/{post_id}"
                if is_safe_url(cand):
                    link = cand
        if not link:
            link = "https://didcodexreset.com/"

        rec_kind = str(rec.get("kind") or "").lower().strip()
        default_title = (
            "Codex 即将迎来官方额度重置"
            if "schedul" in rec_kind or "upcoming" in rec_kind
            else "Codex 额度已重置"
        )
        title = str(rec.get("title") or rec.get("headline") or default_title).strip()[:78]

        raw_text = str(
            rec.get("summary")
            or rec.get("description")
            or rec.get("text")
            or rec.get("content")
            or ""
        ).strip()
        author_obj = rec.get("author") if isinstance(rec.get("author"), dict) else {}
        handle = str(author_obj.get("handle") or src_obj.get("handle") or "").strip().lstrip("@")
        if raw_text:
            summary = f"@{handle}: {raw_text}" if handle and not raw_text.startswith("@") else raw_text
        else:
            summary = "检测到 OpenAI Codex 官方重置公告，可刷新额度查看最新余量。"
        summary = re.sub(r"\s+", " ", summary).strip()[:220]

        rec_id = str(rec.get("signalId") or rec.get("id") or f"{fmt_utc(ts)}-{title}")
        out.append(
            {
                "id": make_safe_id("codex-reset", rec_id),
                "kind": "reset",
                "provider": "codex",
                "title": title,
                "summary": summary,
                "url": link,
                "sourceLabel": "X / DidCodexReset",
                "startsAt": fmt_utc(ts),
                "expiresAt": fmt_utc(expires),
                "priority": 10,
            }
        )
    return out


def normalize_items(items: list[dict], now: datetime) -> list[dict]:
    by_id: dict[str, dict] = {}
    for it in items:
        exp = parse_utc(it.get("expiresAt", ""))
        if exp and exp > now:
            by_id[it["id"]] = it
    return list(by_id.values())[:24]


def canonical_items_digest(items: list[dict]) -> str:
    stable = sorted(items, key=lambda x: str(x.get("id", "")))
    return hashlib.sha256(
        json.dumps(stable, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def sign_and_write(
    items: list[dict],
    out_path: Path,
    key_path: str,
    key_env: str,
    public_key: str,
    go_bin: str,
    standalone: bool,
) -> None:
    now = datetime.now(timezone.utc)
    merged = normalize_items(items, now)

    feed = {
        "schema": 1,
        "product": "superint",
        "publishedAt": fmt_utc(now),
        "expiresAt": fmt_utc(now + timedelta(days=30)),
        "items": merged,
    }
    use_update_feed = (not standalone) and (ROOT / "cmd" / "update-feed" / "main.go").is_file()
    with tempfile.TemporaryDirectory(prefix="superint-notices-") as tmpdir:
        unsigned = Path(tmpdir) / "notices-unsigned.json"
        unsigned.write_text(json.dumps(feed, ensure_ascii=False, indent=2), encoding="utf-8")
        if use_update_feed:
            cmd = [
                go_bin,
                "run",
                "./cmd/update-feed",
                "sign-notices",
                "--input",
                str(unsigned),
                "--out",
                str(out_path.resolve()),
            ]
            cwd = ROOT
        else:
            signer = Path(tmpdir) / "sign_notices.go"
            signer.write_text(STANDALONE_SIGNER_GO, encoding="utf-8")
            cmd = [
                go_bin,
                "run",
                str(signer),
                "--input",
                str(unsigned),
                "--out",
                str(out_path.resolve()),
            ]
            cwd = Path(tmpdir)
        if key_path:
            cmd += ["--key", str(Path(key_path).resolve())]
        else:
            cmd += ["--key-env", key_env]
        if public_key:
            cmd += ["--public-key", public_key]
        subprocess.run(cmd, cwd=cwd, check=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp):
        sp.add_argument("--out", type=Path, required=True, help="Target signed notices-v1.json path")
        sp.add_argument("--key", default="", help="Absolute path to Ed25519 private signing key file")
        sp.add_argument(
            "--key-env",
            default="",
            help="Env var name holding base64 64-byte Ed25519 private key (for GitHub Actions)",
        )
        sp.add_argument(
            "--public-key",
            default="",
            help="Expected base64 Ed25519 public key (defaults to release/preview-public.key or embedded key)",
        )
        sp.add_argument("--go", default=os.environ.get("GO_BIN", "go"), help="Go binary path")
        sp.add_argument(
            "--standalone",
            action="store_true",
            help="Force standalone stdlib Go Ed25519 signer (no superint repo checkout required)",
        )
        sp.add_argument(
            "--dry-run",
            action="store_true",
            help="Print resulting active items without signing or writing output file",
        )

    p_add = sub.add_parser("add", help="Manually publish or pin one announcement")
    add_common(p_add)
    p_add.add_argument("--id", default="", help="Optional custom notice ID")
    p_add.add_argument(
        "--provider",
        default="all",
        choices=("all", "codex", "claude", "antigravity", "workbuddy", "gemini"),
    )
    p_add.add_argument("--kind", default="reset", choices=("reset", "promo", "incident", "info"))
    p_add.add_argument("--title", required=True, help="Short headline (<= 80 chars)")
    p_add.add_argument("--summary", default="", help="1-line summary (<= 240 chars)")
    p_add.add_argument(
        "--url",
        default="",
        help="Optional official source URL (must be HTTPS on allowlisted domain)",
    )
    p_add.add_argument("--source-label", default="官方公告", help="Button text for URL")
    p_add.add_argument("--hours", type=int, default=72, help="Validity window in hours (default 72)")
    p_add.add_argument("--priority", type=int, default=20, help="Higher shows first (manual default 20)")

    p_sync = sub.add_parser("sync-public", help="Aggregate recent resets from public open APIs and re-sign")
    add_common(p_sync)
    p_sync.add_argument("--didcodexreset-url", default=DEFAULT_DIDCODEXRESET_URL)
    p_sync.add_argument("--hours", type=int, default=72, help="Keep reset announcements from the last N hours")
    p_sync.add_argument(
        "--force",
        action="store_true",
        help="Always re-sign even if active items are unchanged and signature has >7 days left",
    )

    p_clean = sub.add_parser("prune", help="Drop expired notices and refresh feed signature")
    add_common(p_clean)
    p_clean.add_argument(
        "--force",
        action="store_true",
        help="Always re-sign even if no items expired and signature has >7 days left",
    )

    args = p.parse_args()
    if not args.dry_run and not args.key and not args.key_env:
        p.error("provide either --key or --key-env (or --dry-run)")

    pub = args.public_key.strip()
    if not pub and DEFAULT_PUBKEY_FILE.exists():
        pub = DEFAULT_PUBKEY_FILE.read_text(encoding="utf-8").strip()
    if not pub:
        pub = EMBEDDED_PUBLIC_KEY

    now = datetime.now(timezone.utc)
    existing_items, existing_feed_exp = load_existing_feed(args.out, now)
    items = list(existing_items)

    if args.cmd == "add":
        if args.url and not is_safe_url(args.url):
            raise SystemExit(f"URL domain not in trusted allowlist: {args.url}")
        notice_id = args.id.strip() or make_safe_id(
            f"{args.provider}-{args.kind}", f"{now.strftime('%Y%m%d%H')}-{args.title}"
        )
        item = {
            "id": notice_id,
            "kind": args.kind,
            "provider": args.provider,
            "title": args.title.strip(),
            "summary": args.summary.strip(),
            "startsAt": fmt_utc(now),
            "expiresAt": fmt_utc(now + timedelta(hours=max(1, args.hours))),
            "priority": args.priority,
        }
        if args.url.strip():
            item["url"] = args.url.strip()
            item["sourceLabel"] = args.source_label.strip() or "查看原文"
        items.append(item)
    elif args.cmd == "sync-public":
        fetched = fetch_didcodexreset(args.didcodexreset_url, now, args.hours)
        items.extend(fetched)

    merged = normalize_items(items, now)

    if args.dry_run:
        json.dump(
            {"status": "dry_run", "activeCount": len(merged), "items": merged},
            sys.stdout,
            ensure_ascii=False,
            indent=2,
        )
        sys.stdout.write("\n")
        return

    # Avoid empty commit spam on 30-minute cron runs when active notices did not change
    # and the existing signed feed still has >= 7 days of validity left.
    if args.cmd in ("sync-public", "prune") and not getattr(args, "force", False):
        still_fresh = (
            existing_feed_exp is not None
            and (existing_feed_exp - now) >= timedelta(days=FEED_RENEW_MARGIN_DAYS)
        )
        if still_fresh and canonical_items_digest(existing_items) == canonical_items_digest(merged):
            print(json.dumps({"status": "unchanged", "activeCount": len(merged)}))
            return

    sign_and_write(merged, args.out, args.key, args.key_env, pub, args.go, args.standalone)


if __name__ == "__main__":
    main()
