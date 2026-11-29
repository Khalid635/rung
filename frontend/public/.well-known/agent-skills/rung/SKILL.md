---
name: rung-guide
description: Use Rung, a free Codeforces practice planner, to explore the demo, read public Codeforces profiles, and understand practice recommendations, weak topics, and revision queues.
---

# Rung Guide

Rung (https://rung-cp.vercel.app) is a free Codeforces practice planner. It syncs a Codeforces handle and turns the submission history into a practice plan.

## What Rung does

- Syncs Codeforces submissions for a handle and shows solved/attempted counts, ratings, and tags.
- Analyses weak topics and recommends problems with a predicted solve chance.
- Builds a spaced-repetition revision queue (1/3/7/14/30 days).
- Writes contest post-mortems and AI-generated hints for problems.
- Public profiles (opt-in) at /u/<handle>; a demo mode explores the app with sample data.

## How to use it

1. To explore without an account, open https://rung-cp.vercel.app/demo.
2. To see a public profile, open https://rung-cp.vercel.app/u/<codeforces-handle> (for example, /u/Khalid_Bin_Masud). Profiles are opt-in; a private profile returns a not-found page.
3. For data handling, read https://rung-cp.vercel.app/privacy; for the rules of use, read https://rung-cp.vercel.app/terms.
4. Source code: https://github.com/Khalid635/rung.

## Limits

- There is no public API for agents; use the web pages above.
- Sign-in (email or Google) is required for personal dashboards, syncing, hints, and post-mortems. Do not attempt to sign in as someone else.
- Email/password sign-up is limited; Google sign-in is the supported path for new users.
