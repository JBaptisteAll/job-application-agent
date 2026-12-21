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
| `user_data/applications/` | Un dossier par candidature, par exemple `decathlon_2026-12-08/` : CV, lettre, analyse de l'offre | L'agent |

**Fichiers PDF.** Chaque CV et chaque lettre est un fichier Word. Avec [LibreOffice](https://www.libreoffice.org/) (gratuit), l'agent crée aussi le PDF et garde le CV sur une page. Après une retouche dans Word, `uv run export-pdf <dossier>` recrée le PDF.

Pour supprimer tous les fichiers personnels en gardant les `README.md`, lancez depuis la racine du dépôt (irréversible) :

```bash
git clean -fdX user_data/
```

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

## Contribuer

Les contributions sont les bienvenues. Lisez [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais) avant d'ouvrir une pull request, et [SECURITY.md](SECURITY.md) pour signaler une vulnérabilité.
