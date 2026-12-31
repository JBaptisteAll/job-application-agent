# job-application-agent

[English](README.md) | **Français**

Prépare un CV et une lettre de motivation pour chaque offre d'emploi, à partir de votre export LinkedIn. **L'IA rédige, Python vérifie, vous décidez.** Rien n'est jamais envoyé à votre place.

[![Comment ça marche : vous donnez votre export LinkedIn, l'IA écrit votre profil et vous le corrigez. Pour chaque offre, l'outil donne une note, vous décidez, puis il écrit le CV et la lettre.](docs/images/how-it-works.fr.svg)](docs/images/how-it-works.fr.svg)

## Ce que vous obtenez

Un CV et une lettre écrits pour une offre, dans la langue de cette offre. Camille Exemple, montrée ici, est une personne inventée. Cliquez sur une image pour l'agrandir.

| CV | Lettre de motivation |
| --- | --- |
| [![CV de Camille Exemple, une personne inventée](docs/images/cv.fr.png)](docs/images/cv.fr.png) | [![Lettre de Camille Exemple, une personne inventée](docs/images/cover-letter.fr.png)](docs/images/cover-letter.fr.png) |

Vous obtenez aussi une analyse de l'offre : une note sur 100 expliquée ligne par ligne, vos points forts, ce qui manque, et ce qu'il faut relire avant l'entretien.

## Pourquoi cet outil

- **Votre profil est la seule source de faits sur vous.** Il vient de LinkedIn, et vous le corrigez. Python compare les chiffres et les compétences de chaque document avec lui, et signale ce qu'il ne retrouve pas.
- **Les mêmes faits donnent toujours la même note.** L'IA lit l'offre et la cite, Python retrouve chaque citation, puis calcule les points.
- **Vous décidez à chaque étape.** L'outil montre, explique et rédige. Vous choisissez de postuler ou non, vous corrigez, vous envoyez.

> **Votre responsabilité.** Les textes sont rédigés par une IA, et les vérifications ne voient pas tout. Relisez chaque CV et chaque lettre avant de l'envoyer : vous restez responsable de son contenu.

## Démarrage rapide

Il vous faut un abonnement Claude payant ou un compte Claude Console, avec [Claude Code](https://code.claude.com/docs/en/setup), Git et [uv](https://docs.astral.sh/uv/). [LibreOffice](https://www.libreoffice.org/) est conseillé, pour créer les PDF.

```text
git clone https://github.com/JBaptisteAll/job-application-agent.git
cd job-application-agent
uv sync
claude
```

Ensuite, dans Claude Code :

| Commande | Ce qu'elle fait | Quand |
| --- | --- | --- |
| `/init-profil` | Crée votre profil à partir de votre export LinkedIn et de 12 questions | Une fois |
| `/candidature` | Analyse une offre, puis écrit le CV et la lettre si vous décidez de postuler | Pour chaque offre |
| `/update-profil` | Ajoute ce qui est nouveau sur LinkedIn, sans changer ce que vous avez écrit | Quand votre LinkedIn a changé |

**C'est votre première fois ? Suivez le [guide d'utilisation](docs/guide.fr.md).** Il explique tout depuis l'installation, et permet d'[essayer l'outil avec Camille](docs/guide.fr.md#essayer-avec-une-personne-inventée), sans aucune vraie donnée.

## Vos données personnelles

Vos fichiers restent sur votre ordinateur, dans `user_data/`, et ne vont jamais sur GitHub. Le contenu de ce dossier est décrit dans [son README](user_data/README.md), et le guide explique comment [tout supprimer](docs/guide.fr.md#supprimer-vos-données).

### Ce qui est envoyé à Anthropic

Les skills s'exécutent dans Claude Code. Ce que Claude lit quitte votre ordinateur et est envoyé à Anthropic, l'entreprise qui crée Claude.

| Claude lit | Claude ne reçoit pas |
| --- | --- |
| Votre nom, vos liens publics (LinkedIn, GitHub, portfolio), vos expériences, formations, compétences, projets et le reste de votre profil | Votre téléphone et votre email : Python les retire des fichiers de travail, puis les ajoute au CV et à la lettre |
| Vos réponses aux questions de `/init-profil` | Votre export LinkedIn lui-même, avec ses messages, ses invitations et ses contacts. Des invitations, Python ne garde que l'adresse de votre propre profil |
| Le texte de vos posts récents et de vos anciennes lettres, seulement si vous les choisissez comme modèle de style | Les fichiers Word et PDF finaux |
| Les offres d'emploi, et les textes de vos candidatures | |

- **`profil.md` contient toujours votre téléphone et votre email**, car c'est là que vous les corrigez. Les skills ne demandent jamais à Claude de lire ces lignes, mais rien ne l'en empêche techniquement : ne donnez pas ce fichier à Claude vous-même.
- **Un lien n'est ouvert qu'avec votre accord.** Claude Code vous le montre d'abord. Refusez-le si ce n'est pas exactement celui de l'offre.
- **Votre compte Claude détermine la durée de conservation de ces données**, et si elles peuvent servir à entraîner les modèles. Voir [comment Claude Code utilise les données](https://code.claude.com/docs/en/data-usage) (en anglais) et vos [réglages de confidentialité](https://claude.ai/settings/data-privacy-controls).
- **Claude Code garde aussi vos conversations sur votre ordinateur**, dans `~/.claude/projects/`. Supprimer `user_data/` ne les supprime pas.

## Bon à savoir

- L'outil est fait pour le marché du travail français : offres en français ou en anglais, messages en français ou en anglais.
- Le parcours complet n'a été essayé que sous Windows. La partie Python est aussi testée sous Linux.
- LinkedIn, Indeed et Welcome to the Jungle refusent la lecture automatique : vous collez le texte de l'offre.

## Pour les développeurs

L'IA n'écrit que des fichiers de travail. Python, dans `src/`, lit l'export, vérifie les faits, calcule la note et crée les documents, sans appeler d'IA. Plus de 1 900 tests automatiques le vérifient. Le code a été écrit avec l'aide de Claude.

| Pour comprendre | Lisez (en anglais) |
| --- | --- |
| Comment la note est calculée, et comment une offre est lue | [Offer analysis](docs/offer-analysis.md) |
| Comment le CV et la lettre sont écrits et vérifiés | [Document generation](docs/document-generation.md) |
| Si l'IA lit bien les offres, avec les résultats | [Offer readings](docs/offer-readings.md) |
| Comment installer le projet, lancer les tests et proposer un changement | [Contributing](CONTRIBUTING.md) |

Pour signaler une vulnérabilité, lisez [SECURITY.md](SECURITY.md). Ce projet est sous [licence MIT](LICENSE).
