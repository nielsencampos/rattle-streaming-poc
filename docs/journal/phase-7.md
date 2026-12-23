# Journal of Phase 7: delivery

**English** · [Português (Brasil)](phase-7.pt-BR.md) · [Español (Latinoamérica)](phase-7.es-419.md)

What was tried, what got stuck and how it was solved. This phase is not open yet: only the site came early, to let people read the journal while the work goes on.

## The site

2026-12-23. The work is done by an AI assistant.

**What was tried.** The site of Dummy User Manager, with only what fits here, and then the newest version of each package. The texts stay where they are, and a script makes the pages ([decision 9](../adr/0009-a-site-made-from-the-texts-where-they-are.md)).

**What worked at once.** The first build had every page and drew all 18 diagrams, with no change in any text.

**What got stuck, and how it was solved.**

- **A black outline on a dark page.** The snake lost its shape, and the lines of its rattle disappeared. On the dark theme it now has a thin white line around it.
- **Two rules that did not fit together.** The check of the site had to be in `scripts/`, and nothing in `python/` could change. But the tests, their coverage and the list of packages are in `python/`. The maintainer chose a small exception, for the tools only.
- **The coverage missed lines that had run.** Playwright switches between tasks in its own way (greenlets), and the tool that counts the lines lost track. One setting tells it about them.
- **Six security alerts.** All came from `domutils`, which one package still asks for in an old version. Forcing a newer `css-select`, which uses the fixed one, took them to zero.

**What is different from Dummy User Manager.** The menu has the journal near the top, a page with no place of its own goes to "More", and the warnings of GitHub become boxes. The site goes online at each merge, and not at each version.
