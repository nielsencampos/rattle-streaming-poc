# 9. A site made from the texts where they are

**English** · [Português (Brasil)](0009-a-site-made-from-the-texts-where-they-are.pt-BR.md) · [Español (Latinoamérica)](0009-a-site-made-from-the-texts-where-they-are.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The texts read well on GitHub, but there is no menu, no search, and the journal is hard to find. A site gives all that. It can also bring a second copy of each text, and one day the two disagree.

## Options

- **No site.** Nothing to maintain, and the journal stays hidden in a folder.
- **Another generator**, such as Docusaurus or Hugo. The first wants each language in its own folder. The second leaves the look to us.
- **Starlight.** Made for documentation: the menu, the search, the languages and the dark theme come ready. It wants a title in its own format and a folder for each language, and brings about 300 npm packages.

When to publish it was the other question: at each version, as Dummy User Manager does, or at each merge.

## Decision

Starlight, starting from the site of Dummy User Manager, with the newest version of each package on this date, always exact.

The texts stay where they are and are not copied into Git. A script, [`site/prepare.mjs`](../../site/prepare.mjs), makes the pages during the build, and Git ignores them. A text has nothing that only the site understands.

The site is published at each merge to `main`, after every check passed. Dummy User Manager is a program that people install, so its site describes the version that they can get. Here, on that date, there was nothing to install and no version: what matters is the story, and it changes with each pull request.

## Consequences

- A new page in `docs/` shows up on the site by itself, and so does a typo that was fixed.
- The site may describe something that is in no version. The home page says what exists and what does not, and somebody has to update it at the end of each phase.
- Node and its packages enter the project. Their versions are exact, and they only build the site. Each one is still somebody else's code running in our CI.
- The job that builds the site can only read the repository. Only the one that publishes can write to GitHub Pages, and it runs none of those packages.
- Each pull request builds the site, follows its links and draws its diagrams in a browser. GitHub draws them with its own version of Mermaid, which may differ.
- The script is ours: if Starlight changes how it reads a page, we fix it.
