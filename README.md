# job-application-agent

**English** | [Français](README.fr.md)

Prepares a CV and a cover letter for each job offer, from your LinkedIn export. **The AI writes, Python checks, you decide.** Nothing is ever sent for you.

[![How it works: you give your LinkedIn export, the AI writes your profile and you correct it. For each offer, the tool gives a score, you decide, then it writes the CV and the letter.](docs/images/how-it-works.svg)](docs/images/how-it-works.svg)

## What you get

A CV and a letter written for one offer, in the language of this offer. Camille Exemple, shown here, is an invented person. Click an image to enlarge it.

| CV | Cover letter |
| --- | --- |
| [![CV of Camille Exemple, an invented person](docs/images/cv.png)](docs/images/cv.png) | [![Cover letter of Camille Exemple, an invented person](docs/images/cover-letter.png)](docs/images/cover-letter.png) |

You also get an analysis of the offer: a score out of 100 explained line by line, your strengths, what is missing, and what to read again before the interview.

## Why this tool

- **Your profile is the only source of facts about you.** It comes from LinkedIn, and you correct it. Python compares the figures and the skills of each document with it, and reports what it does not find.
- **The same facts always give the same score.** The AI reads the offer and quotes it, Python finds each quote again, then computes the points.
- **You decide at each step.** The tool shows, explains and writes. You choose whether to apply, you correct, you send.

> **Your responsibility.** The texts are written by an AI, and the checks do not see everything. Read every CV and every cover letter before you send it: you remain responsible for its content.

## Quick start

You need a paid Claude plan or a Claude Console account, with [Claude Code](https://code.claude.com/docs/en/setup), Git and [uv](https://docs.astral.sh/uv/). [LibreOffice](https://www.libreoffice.org/) is recommended, to create the PDF files.

```text
git clone https://github.com/JBaptisteAll/job-application-agent.git
cd job-application-agent
uv sync
claude
```

Then, in Claude Code:

| Command | What it does | When |
| --- | --- | --- |
| `/init-profil` | Creates your profile from your LinkedIn export and 12 questions | Once |
| `/candidature` | Analyzes an offer, then writes the CV and the letter if you decide to apply | For each offer |
| `/update-profil` | Adds what is new on LinkedIn, without changing what you wrote | When your LinkedIn has changed |

**First time? Follow the [user guide](docs/guide.md).** It explains everything from the installation, and lets you [try the tool with Camille](docs/guide.md#try-with-an-invented-person), without any real data.

## Your personal data

Your files stay on your computer, in `user_data/`, and never go to GitHub. The content of this folder is described in [its README](user_data/README.md), and the guide explains how to [delete everything](docs/guide.md#delete-your-data).

### What is sent to Anthropic

The skills run in Claude Code. What Claude reads leaves your computer and is sent to Anthropic, which makes Claude.

| Claude reads | Claude does not receive |
| --- | --- |
| Your name, your public links (LinkedIn, GitHub, portfolio), your experiences, education, skills, projects and the rest of your profile | Your phone and your email: Python takes them out of the work files, then adds them to the CV and the letter |
| Your answers to the questions of `/init-profil` | Your LinkedIn export itself, with its messages, invitations and contacts. From the invitations, Python only keeps the address of your own profile |
| The text of your recent posts and former cover letters, only if you choose them as a model for your style | The final Word and PDF files |
| The job offers, and the texts of your applications | |

- **`profil.md` still holds your phone and your email**, because this is where you correct them. The skills never ask Claude to read these lines, but nothing technical prevents it: do not give this file to Claude yourself.
- **A link is opened only after you accept it.** Claude Code shows it to you first. Refuse it when it is not exactly the link of the offer.
- **Your Claude account decides how long this data is kept**, and whether it can be used to train the models. See [how Claude Code uses data](https://code.claude.com/docs/en/data-usage) and your [privacy settings](https://claude.ai/settings/data-privacy-controls).
- **Claude Code also keeps your conversations on your computer**, in `~/.claude/projects/`. Deleting `user_data/` does not delete them.

## Good to know

- The tool is made for the French job market: French or English offers, French or English messages.
- The whole flow was tried on Windows only. The Python part is also tested on Linux.
- LinkedIn, Indeed and Welcome to the Jungle refuse automatic reading: you paste the text of the offer.

## For developers

The AI only writes work files. Python, in `src/`, reads the export, checks the facts, computes the score and creates the documents, without calling any AI. More than 1,900 automated tests check it. The code was written with the help of Claude.

| To understand | Read |
| --- | --- |
| How the score is computed, and how an offer is read | [Offer analysis](docs/offer-analysis.md) |
| How the CV and the letter are written and checked | [Document generation](docs/document-generation.md) |
| How well the AI reads the offers, with the results | [Offer readings](docs/offer-readings.md) |
| How to install the project, run the tests and propose a change | [Contributing](CONTRIBUTING.md) |

To report a vulnerability, read [SECURITY.md](SECURITY.md). This project is under the [MIT license](LICENSE).
