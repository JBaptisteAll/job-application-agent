# job-application-agent

[English](README.md) | **Français**

Génère des CV et des lettres de motivation adaptés à chaque offre d'emploi à partir d'une archive LinkedIn, avec relecture humaine.

> **Votre responsabilité.** Les textes sont rédigés par une IA. Relisez chaque CV et chaque lettre de motivation avant de l'envoyer : vous restez responsable de son contenu. L'agent signale les chiffres à vérifier, mais il ne remplace jamais votre relecture.

## Vos données personnelles

Tous les fichiers personnels vivent dans `user_data/`. Rien de ce que vous y mettez n'est envoyé sur GitHub : le `.gitignore` et un hook pre-commit ne gardent que les `README.md` qui expliquent les dossiers.

| Dossier ou fichier | Contenu | Rempli par |
| --- | --- | --- |
| `user_data/linkedin_export/` | Votre export LinkedIn (`.zip`) | Vous |
| `user_data/cover_letters/` | Jusqu'à 5 anciennes lettres de motivation, PDF ou DOCX (optionnel) | Vous |
| `user_data/profil.md`, `experiences.md`, `projets.md` | Votre profil, à relire et corriger | `/init-profil`, puis vous |
| `user_data/regles_lettre.md` | Vos règles d'écriture pour les lettres de motivation, à modifier librement | Créé par l'agent avant votre première lettre, puis vous |
| `user_data/work/` | Fichiers de travail des commandes | L'agent |
| `user_data/backups/` | Une copie de vos fichiers de profil, faite avant chaque changement de langue | `/init-profil` |
| `user_data/applications/` | Un dossier par candidature, par exemple `exemple-sa_2026-12-08/` : CV, lettre, analyse de l'offre | L'agent |

**Fichiers PDF.** Chaque CV et chaque lettre est un fichier Word. Avec [LibreOffice](https://www.libreoffice.org/) (gratuit), l'agent crée aussi le PDF et garde le CV sur une page. Après une retouche dans Word, `uv run export-pdf <dossier>` recrée le PDF.

**Français ou anglais ?** `/init-profil` demande quelle langue l'outil doit parler. Pour en changer plus tard, relancez `/init-profil` : il ne demande que la langue, puis change les messages et les titres de vos fichiers de profil, jamais ce que vous avez écrit. Le CV et la lettre suivent la langue de chaque offre.

Pour supprimer tous les fichiers personnels en gardant les `README.md`, lancez depuis la racine du dépôt (irréversible) :

```bash
git clean -fdX user_data/
```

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
- **Claude Code garde aussi vos conversations sur votre ordinateur**, dans `~/.claude/projects/`. La commande ci-dessus ne les supprime pas.

## Installation pour le développement

Ce dépôt utilise [pre-commit](https://pre-commit.com) pour lancer des vérifications avant chaque commit : mise en forme, analyse du code, détection de secrets, et blocage des fichiers volumineux ou contenant des données personnelles.

Prérequis : Git et [uv](https://docs.astral.sh/uv/).

1. Installez pre-commit :

   ```
   uv tool install pre-commit
   ```

2. Activez les hooks dans votre copie du dépôt :

   ```
   pre-commit install
   ```

3. Vérifiez que tous les fichiers passent les contrôles :

   ```
   pre-commit run --all-files
   ```

Dès lors, un commit qui échoue à une vérification est bloqué. Corrigez le problème signalé, relancez `git add`, puis refaites le commit.

## Lancer les tests

1. Installez le projet et ses dépendances de développement :

   ```
   uv sync
   ```

2. Lancez les tests :

   ```
   uv run pytest
   ```

Le modèle de CV est `src/job_application_agent/templates/cv_template.docx`. Il peut être modifié dans Word : tapez chaque balise `{{ ... }}` ou `{% ... %}` d'un seul trait, sans changer sa mise en forme au milieu, puis lancez les tests pour vérifier que toutes les balises fonctionnent encore.

## Mesurer la lecture des offres

Dans Claude Code, `/test-lecture public` lit trois fois chaque offre inventée et compare le résultat avec les réponses attendues. À lancer après un changement des consignes de lecture : voir [docs/offer-readings.md](docs/offer-readings.md) (en anglais).

## Essayer l'agent avec un profil inventé

`uv run fictional-archive` crée l'export LinkedIn de Camille Exemple, une personne inventée. Dans un autre clone du dépôt, vous pouvez ensuite lancer `/init-profil` et `/candidature` sans aucune vraie donnée : voir [docs/fictional-profile.md](docs/fictional-profile.md) (en anglais).

## Contribuer

Les contributions sont les bienvenues. Lisez [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais) avant d'ouvrir une pull request, et [SECURITY.md](SECURITY.md) pour signaler une vulnérabilité.
