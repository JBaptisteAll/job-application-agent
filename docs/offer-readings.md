# Measure the reading of the offers

> Status: implemented. Related issues: #32 (this document), #29 (offer analysis), #99 and #117 (reading rules and score).

In `/candidature`, Python computes the score, so the same facts always give the same score. The facts are read by an AI, and two readings of one offer can differ: a skill added by one of them took a score from 82 to 76. `/test-lecture` measures this, so that a change of the reading rules is kept only when the result is better.

## How it works

| Step | Who | Result |
| --- | --- | --- |
| `uv run offer-readings prepare <set>` | Python | Checks the set, removes the former readings, lists the files to write |
| Three readings of each offer | The `lecteur-offre` agent, started from scratch each time | `user_data/work/readings/<set>/<offer>/1.json`, `2.json` and `3.json` |
| `uv run offer-readings check <set>` | Python | The same checks as `/candidature`. The facts with a problem go back to the AI, twice at most |
| `uv run offer-readings compare <set>` | Python | The report, kept in `user_data/evaluation/results/` |

`/candidature` and `lecteur-offre` follow the same file, [`offer-reading.md`](../.claude/skills/shared/offer-reading.md). The agent uses the model of the session.

## Two sets of offers

| Set | Where | Profile |
| --- | --- | --- |
| `public` | `evaluation/`, in the repository. Every offer, company and person is fictional | `evaluation/profile.json` |
| `private` | `user_data/evaluation/`, never on GitHub. The real offers of the user | `user_data/work/profile.json` |

## Run it

In Claude Code, from the root of the repository:

```text
/test-lecture public
```

Three readings run at the same time: about 1 minute 30 for the 9 readings of the public set, and 3 minutes for 15 readings of real offers. They use the Claude plan of the user, so the measure is for a change of the rules, not for each application.

## Read the report

- **Bien lues**: the skills found with the right level, over the three readings. A skill forgotten, a skill added and a wrong level are mistakes: 8 skills well read and 1 added give 8 out of 9.
- **Écart**: the points between the lowest and the highest scores of one offer.
- **Change d'une lecture à l'autre**: another fact that moves the score, such as the years asked or the skill of the profile linked to a skill of the offer.

The targets are at least 9 skills out of 10 well read over the set, and at most 5 points between the readings of one offer.

## Add an offer

Create one folder in `offers/` with two files. A real offer goes in `user_data/evaluation/offers/`, never in `evaluation/`.

- `offer.txt`: the text of the offer.
- `expected.toml`: what a careful human reads in it, **written before looking at a reading of the AI**.

```toml
# Read or not, these names never count.
tolerated = ["logging"]

[[skills]]
names = ["SQL"]
level = "required"

# The offer gives a choice: one of them is enough.
[[skills]]
names = ["Snowflake", "BigQuery"]
level = "plus"
```

`level` is `required`, `recommended` or `plus`. Each name is written as in the offer, and Python checks it.

## Check the rules on new offers

Offers used to correct the rules cannot tell whether these rules work elsewhere. After a change:

1. put the offers already used apart, out of `user_data/evaluation/offers/`;
2. add 2 or 3 offers never read before, from different sites, and write their expected answers;
3. run `/test-lecture private` once, and change neither the rules nor the answers afterwards.

From then on, these offers are known too: the next check needs others.

## Results

Measured on 25 December 2026 with Claude Opus 5.6. The first measure uses the rules of #99 and #117.

| Offers | First measure | With the current rules |
| --- | --- | --- |
| 3 fictional offers | 9.2 skills out of 10 | 10 out of 10, no difference between the scores |
| 5 real offers, used to correct the rules | 9.3 out of 10, up to 10 points of difference | 9.8 out of 10, no difference |
| 3 real offers never read before | | 9.7 out of 10, up to 2 points of difference |

Measured again on 27 December 2026, after the salary (#101) and new examples in the rules (#34):

| Offers | Result |
| --- | --- |
| 3 fictional offers | 10 out of 10, no difference between the scores |
| The 8 real offers | 9.7 out of 10, with the same mistakes as on 25 December. Up to 6 points of difference on two of them |

The 6 points do not come from the skills read. In one reading out of three, a broad skill of the offer was linked to the profile ("code review" to GitHub, "AI and LLM principles" to artificial intelligence), and in the two others it was not. The target of 5 points is missed on these two offers. The rule was not changed: correcting it on offers already known would prove nothing.

Measured again on 31 December 2026, after the English interface (#55). The rules now say in which language the AI writes its own words:

| Offers | Result |
| --- | --- |
| 3 fictional offers | 10 out of 10, no difference between the scores |
| The same 8 real offers | 9.7 out of 10. No difference on six of them, 4 points on one, 8 points on the last one |

The 8 points are above the target of 5. On this offer, the business asset was read as `partial` twice and `missing` once, and one more skill was added in one reading. The change of #55 does not touch these levels, but three readings cannot prove that it plays no part. This offer scores between 15 and 23 out of 100, so the user would decide the same way. The rule was not changed, for the reason given above.

## Known limits

- Three readings show a frequent problem, not a rare one. Two reports can differ by a few points with the same rules.
- Rules corrected again and again on the same offers end up fitting these offers only. Add a new offer from time to time.
- The expected answers cover the skills and their level. For the other facts, the report shows what changes, not what is wrong.
- A name in `tolerated` never counts here, but it counts in the score. A long list of tools in an offer lowers the score even when it is well read.
- It measures neither the CV nor the cover letter.
