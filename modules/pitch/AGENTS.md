# modules/pitch — Pitch Focus

## Purpose

Minimal-pair pitch practice — **and it is hidden.** The room exists, declares what it needs, and
shows an honest banner explaining why it is not open.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | 50 familiar+ words **plus `"gate": "audit_v4"`** — the room's own declaration that it needs a passing audit, not a word count. |
| `router.py` | The page, which reads the audit result and the banner copy. |
| `templates/pitch.html` | The banner, and the room behind it. |

## Local Contracts

- **The gate is DATA, not a word count.** V-4 measured 60% two-model agreement against a 95% bar,
  so the room stays shut until a re-audit passes — a code change must never open it.
- **`DEV_UNLOCK_ALL` does not bypass it.** Verified in Step 4 and deliberate: the bypass skips
  *grinding*, and a failing audit is a truth about the feature. If Aaron wants to preview the room
  anyway, that is a conversation, not a flag.
- **No pitch data is stored anywhere**, and the popover has no contour row. Unverified pitch is
  worse than no pitch: a learner who trusts a wrong accent has to unlearn it.
- **Aaron has never tested this room** (2026-08-02) — its gate is *unexamined, not settled*. Leave
  it alone; it gets decided when its rooms are ironed out.

## Verification

```bash
pytest
```

The room renders its banner; there is nothing else to play until the audit passes.

## Child DOX Index

No children.
