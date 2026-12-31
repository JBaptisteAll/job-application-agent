# User guide

**English** | [Français](guide.fr.md)

From the installation to your first application, with no knowledge of programming. You only need to know how to copy a command into a terminal.

The tool reads your LinkedIn export and creates your profile, which you correct. Then, for each job offer, it shows you what matches and what is missing, and it writes a CV and a cover letter if you decide to apply. **It never sends anything for you.**

| Step | When | Command |
| --- | --- | --- |
| [1. Check what you need](#1-check-what-you-need) | Only once | |
| [2. Install the tool](#2-install-the-tool) | Only once | |
| [3. Get your LinkedIn export](#3-get-your-linkedin-export) | Only once, up to 24 hours of waiting | |
| [4. Create your profile](#4-create-your-profile) | Only once | `/init-profil` |
| [5. Review your profile](#5-review-your-profile) | Once, then when you want | |
| [6. Prepare an application](#6-prepare-an-application) | For each offer | `/candidature` |
| [7. Update your profile](#7-update-your-profile) | When your LinkedIn has changed | `/update-profil` |

Do you want to see the result before you give your data? Do step 2, then [try with an invented person](#try-with-an-invented-person).

The commands and a few files have French names: *candidature* means "application", *profil* means "profile" and *projets* means "projects". Everything else is in English.

## 1. Check what you need

| You need | Why | Price |
| --- | --- | --- |
| A computer with Windows 10 or 11, macOS 13 or later, or Linux | The tool runs on your computer | |
| A paid Claude plan, or a Claude Console account | The tool runs in Claude Code, which the free plan of Claude does not include | [See the prices](https://claude.com/pricing) |
| A LinkedIn account | Your profile comes from your LinkedIn export | Free |
| Git, uv and Claude Code, installed in step 2 | Download the tool, run it, talk with Claude | Free |
| LibreOffice (recommended) | Create the PDF files and keep your CV on one page | Free |

The tool is free, but each command uses a part of the limits of your Claude plan, or of the credit of your Console account. `/init-profil` is the longest one, and you need it only once.

> **Your data.** Your files stay on your computer and never go to GitHub. However, what Claude reads to help you is sent to Anthropic, the company that makes Claude. Read [what is sent, and what is not](../README.md#what-is-sent-to-anthropic) before you start.

## 2. Install the tool

### Install the programs

**On Windows**, open PowerShell: press the Windows key, type `PowerShell`, then press Enter. Open it normally, not as an administrator: the line must start with `PS C:\Users\`, followed by your name. Copy these commands one by one:

```powershell
winget install --id Git.Git -e --source winget
winget install --id astral-sh.uv -e
winget install --id TheDocumentFoundation.LibreOffice -e
irm https://claude.ai/install.ps1 | iex
```

If `winget` asks you to accept terms, type `Y`, then press Enter. The last command installs Claude Code. It shows nothing during the download: wait until it ends.

<details>
<summary><strong>On macOS or Linux</strong></summary>

The whole flow was tried on Windows. It was not tried on macOS and Linux yet.

1. Install Git: `xcode-select --install` on macOS, `sudo apt install git` on Ubuntu and Debian.
2. Install uv, then Claude Code:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. Install [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/).

</details>

**Close the terminal, then open a new one**: it only knows the new programs after that. Then check the installation:

```text
git --version
uv --version
claude --version
```

Each command must show a version number. If not, see the [common problems](#common-problems).

### Download the tool

```text
cd ~
git clone https://github.com/JBaptisteAll/job-application-agent.git
cd job-application-agent
uv sync
```

The tool is now in the `job-application-agent` folder of your home folder. `uv sync` installs the rest, Python included. Check that everything works:

```text
uv run check-ready
```

The answer must start with « Il manque des fichiers de profil », which means "Some profile files are missing". This is normal: you are going to create them, and the tool speaks French until you choose English in step 4.

### Open Claude Code

Still in the `job-application-agent` folder:

```text
claude
```

The first time, Claude Code asks you to sign in to your Claude account, then whether you trust this folder. Answer yes.

The next times, two commands are enough:

```text
cd ~/job-application-agent
claude
```

To quit Claude Code, type `/exit`.

> **Where do you type the commands?** Those that start with `/` are typed in Claude Code. All the others are typed in the terminal: open a second window, then type `cd ~/job-application-agent` first.

## 3. Get your LinkedIn export

**Before you ask for it, complete your LinkedIn profile.** The tool invents nothing: a position without a description stays empty. Describe what you did, with which tools and for what result.

1. On LinkedIn, click **Me**, then **Settings & Privacy**, **Data privacy** and **Download your data**.
2. Select the first option, which starts with **"Download larger data archive"**. The other one only gives a part of your data.
3. Request the archive. LinkedIn sends you an email within 24 hours.
4. Download the `.zip` file with the link you received, which works for 72 hours. **Do not open it and do not extract it.**
5. Put it in the `user_data/linkedin_export/` folder of the tool. To open this folder from PowerShell:

   ```powershell
   explorer user_data\linkedin_export
   ```

LinkedIn sometimes changes the names of its menus. If you cannot find them, search for "Download your data" in the settings.

**Do you have former cover letters?** Put up to 5 of them, in PDF or Word, in `user_data/cover_letters/`. The tool uses them to write in your style. This is optional.

## 4. Create your profile

Open Claude Code in the folder of the tool, then type:

```text
/init-profil
```

### Answer the questions

The tool first asks for your language, then asks 12 short questions, one per message. Answer `skip` to skip a question: you can complete it later.

| Question | What you answer | Example |
| --- | --- | --- |
| 1. Target roles | 1 to 3 jobs, the most important one first | `Data Analyst, Analytics Engineer` |
| 2. Contract | `permanent`, `fixed-term`, `freelance`, `apprenticeship` or `internship` | `permanent` |
| 3. Search area | The area, then the city to show on the CV. The tool then asks whether there is another one | `Lyon area → Lyon`, then `no` |
| 4. Remote work | `on site`, `hybrid`, `full remote` or `no preference` | `hybrid` |
| 5. Availability | `immediate` or `notice period` | `immediate` |
| 6. Long-term ambition | Free text, or `none` | `Analytics Engineer` |
| 7. Jobs or companies to avoid | Free text, or `none` | `none` |
| 8. LinkedIn address | `yes` if the one proposed is right | `yes` |
| 9. GitHub address | The address, `skip`, or `do not show` | `do not show` |
| 10. Field of study | One answer per education entry | `Statistics` |
| 11. Writing style | `posts` (your LinkedIn posts), `letters`, `both` or `none` | `posts` |
| 12. Interests, competitions, open source | A list, or `none`. The tool asks you to confirm the type | `Running`, then `yes` |

### Check the table

The tool shows a table of your answers. Is everything right? Answer `ok`. If not, say what must change.

It then writes the texts of your profile, in French and in English. This takes a few minutes. At the end, it tells you what to review, and it sometimes asks about a useful figure, such as a number of users. If you do not know the figure, change nothing.

## 5. Review your profile

This is the most important step: **all your CVs and all your letters come from these three files.** A mistake here will be found everywhere.

| File in `user_data/` | Content |
| --- | --- |
| `profil.md` | Your contact details, your search, your education, your skills, your style |
| `experiences.md` | Your positions, with a stock of sentences for the CVs |
| `projets.md` | Your projects |

Open them with Notepad, VS Code or another text editor, but not with Word:

```powershell
notepad user_data\profil.md
```

### What you must do

- **Check each sentence, in French and in English.** The texts marked `src: ai` were written by the AI. Keep only what you could explain in an interview. If you do not read French, keep in mind that the French texts are only used for offers in French.
- **Complete the `[INCOMPLETE]`.** An empty value appears on no document.
- **Replace each `[XX ?]` with the real figure**, or write the sentence again without a figure. As long as one is left, the sentence is on no CV.
- **When a file is reviewed**, replace `reviewed: false` with `reviewed: true`, at the very top.

### What you can do

| You want to | Do this |
| --- | --- |
| Hide your phone, your email or a link | Replace the value with `[INVISIBLE]` |
| Hide a position or a project | Replace `Visible: yes` with `Visible: no` |
| Keep a detail out of all your documents | Add `- Exclusions: the detail` below the `Visible` line |

Do not delete the comments `<!-- src: ... -->` and do not change the identifiers such as `b1`: the tool needs them.

To know what is left to complete, type in PowerShell:

```text
uv run check-ready
```

## 6. Prepare an application

In Claude Code, type `/clear` to start from an empty conversation, then:

```text
/candidature
```

### Give the offer

The tool asks for the link of the offer, then for its text. **The safest way is to paste the text**: on the page of the offer, Ctrl+A then Ctrl+C. The menus and the other offers of the page are not a problem, the tool removes them.

With the link only, the tool tries to read the page. Claude Code first shows you the link: accept only if it is exactly the one of the offer. LinkedIn, Indeed and Welcome to the Jungle refuse this reading, so you need to paste the text.

### Read the analysis

The tool shows a score out of 100, your strengths, what is missing and the alerts, such as a place outside your area.

- **The score compares your profile with the offer.** It is not your chance of being hired.
- **Compare the analysis with the offer.** If the AI misread a point, say so: the tool corrects it and computes the score again.
- **Is a skill missing that you really have?** Add it in section 6 of `profil.md`, then tell the tool.

### Decide

The tool asks whether you want to apply or to discard the offer. **It never decides for you.** If you discard the offer, it stops there and keeps the analysis.

If you apply, it writes the CV and the letter in the language of the offer, checks the figures and the skills, does a second reading, then creates the files.

### Get your documents

They are in `user_data/applications/`, in a folder with the name of the company and the date of the day:

| File | What it is for |
| --- | --- |
| `CV_First_Last_Job.docx` and `.pdf` | Your CV |
| `Cover_Letter_First_Last_Job.docx` and `.pdf` | Your letter, named `LM_...` for an offer in French |
| `analyse.md` | The full analysis, to read again before an interview, with a place for your notes |
| `offer.txt` | The text of the offer, useful if it is taken down |

The other files of the folder are for the tool.

**Read the whole CV and the whole letter before you send them.** The tool makes checks, but it does not see everything: you remain responsible for what you send.

### Change something

| You want to | Do this |
| --- | --- |
| Change a sentence or a choice | Ask for it in the conversation. The tool creates a new version and keeps the former one |
| Correct wrong information | Correct it in your profile, then tell the tool. The next CVs will be right too |
| Make a small change | Change the Word file, then create the PDF again (command below) |
| Go back to an application later | `/candidature` followed by the name of the folder, for example `/candidature exemple-energy_2026-12-31` |
| Change the writing rules of the letters | Edit `user_data/regles_lettre.md`, created before your first letter |

```text
uv run export-pdf "user_data/applications/exemple-energy_2026-12-31"
```

## 7. Update your profile

**For a small change**, edit your profile files directly.

**When your LinkedIn has changed a lot**, ask for a new export (step 3), put it in the same folder, then type in Claude Code:

```text
/update-profil
```

The tool adds the new positions, projects, skills and certifications. **It never changes what you have already written**: the other differences are in `user_data/work/update_report.md`, and you decide. Then review the texts that were added.

**To change the language of the tool**, run `/init-profil` again. It only asks for the language, and does not translate what you wrote. The language of the CVs and the letters remains the one of each offer.

**To install the latest version of the tool**, quit Claude Code, then type in the folder of the tool:

```text
git pull
uv sync
```

Your personal files are not touched.

## Try with an invented person

Camille Exemple does not exist. Her LinkedIn export comes with the tool, so that you can try the whole flow without any real data. The trial uses your Claude plan, like a real application.

1. Create a second copy of the tool, so that Camille is never mixed with your data:

   ```text
   cd ~
   git clone https://github.com/JBaptisteAll/job-application-agent.git camille-trial
   cd camille-trial
   uv sync
   uv run fictional-archive
   claude
   ```

2. Type `/init-profil`, choose `English`, then give the answers of the "Example" column of the [table of questions](#answer-the-questions). Answer `ok` to the table of your answers.
3. Type `/clear`, then `/candidature`. Answer `skip` for the link, then paste the text of the file [`evaluation/offers/data-engineer/offer.txt`](../evaluation/offers/data-engineer/offer.txt).
4. Answer `I apply`. The CV and the letter of Camille are in `user_data/applications/`.

The links of Camille lead to no profile, this is normal.

To delete the trial, quit Claude Code and close the open files, then type in PowerShell:

```powershell
cd ~
Remove-Item camille-trial -Recurse -Force
```

## Delete your data

In the folder of the tool, this command deletes your export, your profile and all your applications. **It cannot be undone**: first copy the CVs and the letters that you want to keep to another place.

```text
git clean -fdX user_data/
```

Claude Code also keeps your conversations on your computer, in the `.claude/projects` folder of your home folder. This command does not delete them.

## Common problems

### Installation

| What you see | What to do |
| --- | --- |
| `git`, `uv` or `claude` is not recognized | Close all the windows of the terminal, then open a new one |
| `claude` is still not recognized | Follow the [solution of the Claude Code documentation](https://code.claude.com/docs/en/terminal-guide#windows-troubleshooting) |
| `winget` is not recognized | Install [Git](https://git-scm.com/downloads/win), [uv](https://docs.astral.sh/uv/getting-started/installation/) and [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/) from their websites |
| `irm` is not recognized | You are in the Command Prompt. Open PowerShell instead |
| `/init-profil` does not exist in Claude Code | Claude Code is not open in the right folder. Quit it, type `cd ~/job-application-agent`, then `claude` |

### Profile

| What you see | What to do |
| --- | --- |
| "No archive found" | Put the `.zip` in `user_data/linkedin_export/`, then answer `ok` |
| "This .zip does not look like a LinkedIn export" | Download the archive again from the email of LinkedIn, without extracting it |
| A position is empty | It has no description on LinkedIn. Complete it in `experiences.md` |

### Application

| What you see | What to do |
| --- | --- |
| The page of the offer is not read | Paste the text of the offer (Ctrl+A, then Ctrl+C on the page) |
| There is no PDF | Install LibreOffice, then run `uv run export-pdf` with the folder of the application |
| "could not be written", after the name of a PDF | The PDF is open. Close it, then try again |
| The CV takes more than one page | Hide a position of little use with `Visible: no`, or shorten the CV in Word |
| A sentence is never on your CVs | Look for a `[XX ?]` in this sentence, or a `Visible: no` above it |
| Claude Code says that you reached your limit | Wait until the time shown, then type `continue`. If the conversation is closed, `/candidature` followed by the name of the folder goes back to an offer already analyzed |

Is your problem not in the list? [Open an issue](https://github.com/JBaptisteAll/job-application-agent/issues) in English or in French. **Never put your CV, your export or your contact details in it**: everyone can read it.
