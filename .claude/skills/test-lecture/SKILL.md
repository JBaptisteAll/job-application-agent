---
name: test-lecture
description: Measure how well and how steadily the AI reads job offers. Each offer of a set is read three times from scratch, then Python compares the readings with the answers written by a human. For the people who change the reading rules, not needed to apply to an offer.
disable-model-invocation: true
argument-hint: "[public or private]"
allowed-tools: Bash(uv run read-profile *) Bash(uv run offer-readings *) PowerShell(uv run read-profile *) PowerShell(uv run offer-readings *) Agent(lecteur-offre)
---

# /test-lecture: measure the reading of the offers

You start several readings of the same offers, and Python compares them (issue #32). You never read an offer yourself, and you never judge a reading. How it works is in `docs/offer-readings.md`.

## Rules

- **Speak French only.**
- **Never open an offer, a reading or an `expected.toml`**, and never put any of their content in the message of an agent: each reading must start from scratch.
- **Run each command exactly as written**, from the repository root, without `cd`, `&&` or any other command around it. If a command is refused or cannot run, stop and tell the user why.
- **Never change a rule, an offer or an answer** to get a better result.

## Step 1: choose the set

The user gave: $ARGUMENTS

- `public`: the fictional offers of the repository.
- `private`: the real offers of the user, in `user_data/evaluation/`. Run `uv run read-profile` first. On an error, show the message as it is, and stop.
- Nothing, or another word: ask « Quelles offres veux-tu tester : `public` (les offres inventées) ou `private` (tes vraies offres) ? », and wait.

`<set>` is this word in the commands below.

## Step 2: prepare

Run `uv run offer-readings prepare <set>`. On an error, show the message as it is, and stop.

It prints the path of the profile, then one line per reading: the offer to read and the file to write. Say how many readings will start, and that one takes less than a minute.

## Step 3: read

Start one `lecteur-offre` agent **per line**, three at a time, and wait for the three before the next ones. Its message holds these three lines and nothing else:

```text
Offre : <the offer to read>
Profil : <the path of the profile>
Fichier à écrire : <the file to write>
```

Never start one agent for several lines: it would remember its first reading.

## Step 4: check

Run `uv run offer-readings check <set>`.

- Exit code 0: go on to step 5.
- `Lectures à corriger`: for each file listed, start one `lecteur-offre` agent with the same three lines, then « Problèmes : » and the problems of this file, copied as they are. Then run the command again. Do this twice at most, as `/candidature` does: after that, go on to step 5.
- Any other error: show the message as it is, and stop.

## Step 5: compare

Run `uv run offer-readings compare <set>`, and show the report **as it is**. Add nothing, unless the user asks for your opinion.
