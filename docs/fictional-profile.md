# Try the agent with a fictional profile

> Status: implemented. Related issues: #33 (this document), #32 (reading of the offers), #103 (personal data).

Camille Exemple does not exist. Her LinkedIn export is in the repository, so that anyone can try the whole flow, from the export to the CV and the cover letter, without any real data. The same person is used by the tests.

| Part | What it checks | AI called |
| --- | --- | --- |
| `tests/test_full_flow.py` | Every Python step, with texts written in advance. Runs in the CI, on each pull request | No |
| The trial below | The skills, as a new user sees them in Claude Code | Yes, on your Claude plan |

## The fictional export

[`evaluation/linkedin_export.toml`](../evaluation/linkedin_export.toml) holds the export as text, because Git refuses every `.zip` and `.csv` of this repository. `uv run fictional-archive` turns it into the `.zip` that LinkedIn would send.

The export has the defects of a real one, on purpose: a missing date, a position without description, a skill listed twice, an emoji in a title, invitations with the addresses of other people, an exercise with an invented client. Comments in the file explain each trap.

The word `KUMQUAT` marks what the agent must never take: private messages, contacts, address, birth date. Each place has its own word, so a leak tells where it comes from.

## Run the trial

Use a **separate clone**: `fictional-archive` stops when `user_data/` already holds a profile or another export.

1. Clone the repository in a new folder, then create the export:

   ```text
   git clone https://github.com/JBaptisteAll/job-application-agent.git camille-trial
   cd camille-trial
   uv sync
   uv run fictional-archive
   ```

2. Start Claude Code with an empty configuration, as a new user would. Your own settings, hooks and plugins could change the result. Claude Code asks you to sign in again.

   In PowerShell:

   ```powershell
   $env:CLAUDE_CONFIG_DIR = "$HOME\.claude-camille"
   claude
   ```

   In Bash or Zsh:

   ```bash
   CLAUDE_CONFIG_DIR="$HOME/.claude-camille" claude
   ```

3. Run `/init-profil`, and answer as Camille:

   | Question | Answer |
   | --- | --- |
   | 1. Target roles | `Data Analyst, Analytics Engineer` |
   | 2. Contract | `CDI` |
   | 3. Search zone, then another one | `Lyon et alentours → Lyon`, then `non` |
   | 4. Remote work | `hybride` |
   | 5. Availability | `immédiate` |
   | 6. Long-term ambition | `Analytics Engineer` |
   | 7. What you do not want | `aucun` |
   | 8. LinkedIn: the link found in the export is proposed | `oui` |
   | 9. GitHub: the link found in the export is proposed | `ne pas afficher` |
   | 10. Field of study | `Statistiques` |
   | 11. Writing style | `posts` |
   | 12. Interests | `Course à pied`, then `oui` |
   | Table of the 12 answers | `ok` |

4. Run `/clear`, then `/candidature`. Answer `passer` for the link, paste the text of [`evaluation/offers/data-analyst/offer.txt`](../evaluation/offers/data-analyst/offer.txt), then answer `je postule`.

The links of Camille (LinkedIn, GitHub, portfolio) lead to no profile: a page not found is normal.

## Read the result

Compare each text with the export. In the profile files, the CV and the letter:

- no fact, figure or tool is added;
- the position without description stays empty;
- the exercise is never presented as a mission for a client;
- `orchestration`, asked by the offer and absent from the profile, is in neither document.

## Search your own data

If you also use the agent for yourself, check that nothing about you reached the files of Camille. Quit Claude Code, then run this command from the clone of the trial, with the folder that holds your real profile:

```text
uv run find-personal-data <folder of your real profile>
```

It searches your name, email, phone, links, companies, schools and projects, and the word `KUMQUAT`, in every file of `user_data/`, Word and PDF files included. It runs on your computer, without AI, changes nothing in your real profile, and never shows your values: only their kind, such as « email ».

## Clean up

Delete the folder of the trial and `.claude-camille`: the second one can hold your Claude sign-in. The setting `CLAUDE_CONFIG_DIR` ends with the terminal.

## Results

Two trials on 27 December 2026, on Windows, with Claude Code 2.1.358, Claude Opus 5.6 and the default mode of a new user (auto mode). The second one checks the corrections of #122 and #123.

| Check | First trial | Second trial |
| --- | --- | --- |
| `/init-profil` | About 4 minutes, no permission asked | About 5 minutes, with one answer corrected in the summary |
| Table of the 12 answers | Never shown to the user | Shown in full, before and after the correction |
| Reading of the offer | 8 skills out of 8, with the right level | The same 8 skills and levels |
| Score | 80/100. The points were computed again by hand | 80/100 |
| CV and letter | One page each. No invented fact found when reading them | The same |
| Notes to check | 5, of which 3 were false | 2, both useful |
| Script written outside `user_data/` | One, not run | None |
| `find-personal-data` | 24 files read, nothing found | The same |

The second trial showed one more defect: a bullet point that holds `[CHIFFRE ?]` is left out of the CV, and `/candidature` did not say so. #127 corrects it, and a third trial, shorter, checked it on the same day with the same version:

| Check | Third trial |
| --- | --- |
| `[CHIFFRE ?]` written by `/init-profil` | None. The point of the second trial is now written without a figure |
| End of `/init-profil` | 3 questions about useful figures, each with the company and the right number of the point. No figure suggested |
| A `[CHIFFRE ?]` put back by hand in this point, in French only | Listed with its line, above the first question of `/candidature` |
| End of `/candidature` | « ce point attend son chiffre », with the file and the line. The point is no longer said to be absent from the profile |

One sentence of the letter was deduced from the profile (« Ces échanges m'ont appris à… »). The agent said so itself at the end, and asked the user to confirm it.

### In English

One trial on 31 December 2026, for the English interface (#55), with the same versions. The user answered `English`, then the same kind of answers in English.

| Check | Result |
| --- | --- |
| `/init-profil` | Language asked first. Every message, title and label in English |
| `/candidature`, with the English offer `data-engineer` | 7 skills out of 7, with the right level. Score of 78/100, computed again by hand |
| CV and letter | In English, one page each. No invented fact found when reading them. The two tools missing from the profile are in neither document |
| `/update-profil`, with a newer export made for the trial | One position, two skills and one certification added. Three changes only listed. No former line changed, checked by comparing the files |
| `/init-profil` again, answer `français` | The three files changed to French, with a copy of the former ones |

The trial showed four defects of the English documents, which do not come from the interface: a space before the colons of the CV, "APIs" refused in the letter when the profile holds "API", a letter named `LM_`, and a degree written in one language only. #136 corrects them. The AI also tried once to change a file with a Python command, which the skill forbids: the command failed, and the AI used the right tool.

The same flow was also tried with a real export: see [`real-export-trial.md`](real-export-trial.md).

## Known limits

- Four trials show what can happen, not what always happens: the AI writes other texts each time.
- The English interface, CV and letter were tried once.
- The empty configuration keeps your Claude account, so its connectors can still appear.
