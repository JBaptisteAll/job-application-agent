# Trial with a real export

> Status: done. Related issues: #31 (this trial), #33 (trial with a fictional profile), #130 (work files of the previous application).

The trial of [`fictional-profile.md`](fictional-profile.md) uses an invented person. This one uses the export of a real user, who had already corrected their profile by hand. These corrections show what the AI gets wrong on a real case.

This document holds counts and types of defects only: no text of the profile, of the CV or of the letter.

## Method

One trial, on 27 December 2026, on Windows, with Claude Code 2.1.358, Claude Opus 5.6 and an empty Claude Code configuration.

1. `/init-profil` in a separate clone, with the most recent export and the same answers as the first time.
2. Comparison of the new profile with the one corrected by the user, and of each text with the export. The compared files hold neither the phone nor the email.
3. `/candidature` with the corrected profile, on a real offer already used. A fact corrected by the user had come back in a former letter for this offer (#106).
4. Each sentence of the CV and of the letter compared with the profile.

## The profile

The export holds 7 positions, 16 projects, 62 skills and 13 certifications. The AI wrote 29 bullet points and 16 project summaries, each in French and in English.

| Type of difference | Count | Detail |
| --- | --- | --- |
| Former error that comes back | 1 | A wording that the user had changed. It comes from the export itself, so the AI cannot know about the change |
| New error | 3, minor | A "more than" lost before a percentage, a topic of a project listed in its stack, a clumsy sentence |
| To watch | 1 | A lesson deduced from a former career, in the strengths |
| Improvement | 4 | LinkedIn and GitHub links found, shorter locations, no `[CHIFFRE ?]`, an exercise no longer presented as the request of a client |
| Personal choice, or absent from the export | 6 | Native language, level and dates of the degree, order of the title, featured skills, one translated title |

No invented figure and no invented tool were found in the bullet points and the summaries.

## The application

| Check | Result |
| --- | --- |
| CV and letter | One page each. No invented fact found |
| Fact marked `À ne pas citer` by the user | In neither document |
| Result or lesson deduced from an experience | None in the letter |
| Exercise presented as the mission of a client | Not checked: this project was not chosen for the offer |

## Decisions

| Finding | Decision of the user |
| --- | --- |
| The AI read the texts of the previous application before writing the new ones | To correct in #130 |
| The letter names a personal project without saying that it is personal | Kept: the sentence is true, and the CV shows it under "Projects" |
| A skill can be on the CV when it is only in the list of skills of the export | Kept: the user chose their skills, and the analysis lists it under « Compétences à prouver » |

## Known limits

- One user and one offer: the trial shows what can happen, not what always happens.
- The texts were compared by an AI (Claude), then the user read the documents. Another reader could find other defects.
- The user had already seen a first version of these texts, so the comparison is not blind.
