# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Trump304 is an electronic implementation of the **304 card game** (popular in Sri Lanka) designed for 2-4 online players. The project is currently in the **rules specification phase** — no application code has been written yet. The game rules are fully documented in `game_rules.txt`.

## Repository Structure

- `game_rules.txt` — Complete game rules specification (the authoritative reference for all game logic)

## Key Game Concepts (for implementation)

- **Deck:** 32 cards (7-A in all suits, no 2-6), totaling 304 points (hence the name)
- **Card hierarchy (by points):** J(30) > 9(20) > A(11) > 10(10) > K(3) > Q(2) > 8(0) > 7(0)
- **Player modes:** 2-player (with center draw pile), 3-player (1 vs 2, dynamic teams), 4-player (2v2 fixed teams)
- **Core flow:** Deal → Bid (3 rounds) → Trump selection (hidden) → 8 tricks → Score → Next Game (cumulative scores carry over)
- **Bidding rounds:** Round 1: 150–190 (one bid/pass per player); Round 2: 200–300; Round 3 (final): 304 only — round 3 is skipped if everyone passed round 2; first 304 bid wins immediately
- **Trump mechanic:** Chosen secretly by highest bidder, placed face-down, revealed only when cutting is requested or trumper chooses to reveal — on reveal, the trump card is shown face-up to every player
- **Scoring tiers:** 150-190 (win 5 / each opponent 3), 200-300 (win 6 / each opponent 5), 304 (win 9 / each opponent 6) — trumper win/lose; scores accumulate across games
- **Spoilt trump:** If all 8 trump cards end up with trumper's team, game is void
- **Turn timeout:** 30 seconds per turn; system auto-plays a random valid card on timeout

## Implementation Notes

When building game logic, always validate against `game_rules.txt` — it contains edge cases for cutting, trump revelation timing, 3-player card exchange, rule violations (opposing team wins game + 2 bonus tokens), and communication restrictions.

## Deployment

The backend (Lambdas + DynamoDB + API Gateway, ap-south-1) is deployed via CDK to the **`nshq` AWS profile** (account 939547497912) — always use `--profile nshq`:

```
cd backend/cdk && cdk deploy Trump304Stack --profile nshq
```

Build the Android debug APK with `./gradlew :app:assembleDebug` from `android/` (output: `android/app/build/outputs/apk/debug/app-debug.apk`). The REST/WS endpoints are hardcoded in `android/app/build.gradle.kts` and `web/index.html`.
