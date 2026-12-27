// Makes the pages of the site from the texts of the repository, which stay the only copy in Git: it
// ignores everything written here. A text needs nothing special. It reads well on GitHub, and what
// the site wants (a title, a folder for each language, its own links) is added here.

import { cpSync, existsSync, globSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { base, locales, repositoryUrl } from './settings.mjs';

const ROOT = join(import.meta.dirname, '..');
const PAGES = join(import.meta.dirname, 'src/content/docs');
const PUBLIC = join(import.meta.dirname, 'public');
const HOME = 'site/home.md';

const LANGUAGE = /\.(pt-BR|es-419)\.md$/;
const CODE = /(^[ \t]*```[\s\S]*?^[ \t]*```[ \t]*$|`[^`]*`)/m;
const DIAGRAM = /^```mermaid\n([\s\S]*?)^```$/gm;
const BUTTON = /^- \[([^\]]+)\]\(([^)]+)\)$/gm;

// The colored boxes of GitHub (`> [!WARNING]`), by their names in Starlight.
const BOX = /^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\n((?:^>.*\n?)+)/gm;
const BOXES = { NOTE: 'note', TIP: 'tip', IMPORTANT: 'note', WARNING: 'caution', CAUTION: 'danger' };

/** Every English text that the site shows, by its path in the repository. */
const texts = globSync([HOME, 'docs/**/*.md'], { cwd: ROOT }).filter((path) => !LANGUAGE.test(path));

/** The address of each text inside a language: `docs/adr/README.md` is `adr/index`. */
const slugs = new Map(texts.map((path) => [path, slugOf(path)]));

/**
 * Works out the address of a text inside a language.
 *
 * Args:
 *     path: The path of the English text in the repository.
 *
 * Returns:
 *     The address, with no slash at the ends. The home page has an empty one.
 */
function slugOf(path) {
  if (path === HOME) return '';

  return path.replace(/^docs\//, '').replace(/\.md$/, '').replace(/(^|\/)README$/, '$1index').toLowerCase();
}

/**
 * Works out the address of a page on the site.
 *
 * Args:
 *     slug: The address of the text inside a language.
 *     locale: The key of the language in `settings.mjs`.
 *
 * Returns:
 *     The address, with the base path and the folder of the language.
 */
const pageUrl = (slug, locale) =>
  `${[base, locales[locale].path, slug.replace(/(^|\/)index$/, '')].filter(Boolean).join('/')}/`;

/**
 * Finds where a link of a text goes on the site: to its page, to an image, or to the file on GitHub.
 * An image is copied to the site.
 *
 * Args:
 *     link: The link, as the text has it.
 *     from: The path of the text in the repository.
 *     locale: The key of the language of the page.
 *     isImage: Whether the link shows an image.
 *
 * Returns:
 *     The new link. One to another site, or to a place in the same page, stays as it is.
 *
 * Raises:
 *     Error: If the file of the link is not in the repository.
 */
function resolve(link, from, locale, isImage) {
  if (/^([a-z][a-z0-9+.-]*:|\/\/|#)/i.test(link)) return link;

  const [file, anchor] = decodeURI(link).split('#');
  const path = relative(ROOT, join(ROOT, dirname(from), file));
  const hash = anchor ? `#${anchor}` : '';
  const english = path.replace(LANGUAGE, '.md');

  if (!existsSync(join(ROOT, path))) throw new Error(`${from}: broken link: ${link}`);

  // The line of languages of the home page is the only link that leaves a language.
  if (english === HOME) locale = Object.keys(locales).find((key) => path === HOME.replace('.md', `${locales[key].suffix}.md`));

  if (slugs.has(english)) return pageUrl(slugs.get(english), locale) + hash;

  if (isImage) {
    cpSync(join(ROOT, path), join(PUBLIC, path));

    return `${base}/${path}`;
  }

  return `${repositoryUrl}/blob/main/${path}${hash}`;
}

/**
 * Changes the Markdown of GitHub into the one of Starlight: diagrams, boxes and links. Code stays as
 * it is.
 *
 * Args:
 *     text: The Markdown.
 *     from: The path of the text in the repository.
 *     locale: The key of the language of the page.
 *
 * Returns:
 *     The Markdown for the site.
 *
 * Raises:
 *     Error: If a link goes to a file that is not in the repository.
 */
function convert(text, from, locale) {
  /**
   * Writes code so that HTML shows it as it is.
   *
   * Args:
   *     code: The code.
   *
   * Returns:
   *     The HTML.
   */
  const html = (code) => code.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

  return text
    .replace(DIAGRAM, (_, code) => `<pre class="mermaid">\n${html(code)}</pre>`)
    .replace(BOX, (_, kind, lines) => `:::${BOXES[kind]}\n${lines.replace(/^> ?/gm, '').trimEnd()}\n:::\n`)
    .split(CODE)
    .map((part, index) =>
      index % 2 // What CODE captured.
        ? part
        : part
            .replace(/(!\[[^\]]*)?\]\(([^)\s]+)\)/g, (_, image = '', link) => `${image}](${resolve(link, from, locale, image !== '')})`)
            .replace(/\b(src|href)="([^"]+)"/g, (_, name, link) => `${name}="${resolve(link, from, locale, name === 'src')}"`),
    )
    .join('');
}

/**
 * Puts on top of a page what Starlight wants to know about it. In the home page, the first paragraph
 * and the items that are only a link leave the text, and go there.
 *
 * Args:
 *     { title, from, slug }: The title, the path of the text in the repository, and the address of the
 *         page with the folder of the language.
 *     body: The Markdown of the page.
 *
 * Returns:
 *     The whole page.
 */
function frontMatter({ title, from, slug }, body) {
  const fields = { title, slug, editUrl: `${repositoryUrl}/edit/main/${from}` };

  if (from.startsWith('site/home')) {
    // The first paragraph goes below the title, and the items that are only a link become the buttons.
    const [tagline] = body.match(/^\w.+$/m);
    const buttons = [...body.matchAll(BUTTON)];

    Object.assign(fields, {
      template: 'splash',
      hero: {
        tagline,
        image: { html: `<img class="snake" src="${base}/logo.png" alt="">` },
        actions: buttons.map(([, text, link], index) => ({ text, link, variant: index ? 'secondary' : 'primary' })),
      },
    });
    body = body.replace(tagline, '').replace(BUTTON, '');
  }

  return `---\n${JSON.stringify(fields)}\n---\n${body}`;
}

/**
 * Writes the page of a text in one language. If the text is not in that language, there is no page.
 *
 * Args:
 *     english: The path of the English text in the repository.
 *     locale: The key of the language in `settings.mjs`.
 *
 * Raises:
 *     Error: If a link goes to a file that is not in the repository.
 *     TypeError: If the text has no title.
 */
function writePage(english, locale) {
  const { path: folder, suffix } = locales[locale];
  const from = english.replace(/\.md$/, `${suffix}.md`);

  if (!existsSync(join(ROOT, from))) return; // Starlight shows the English page, and says so.

  const slug = slugs.get(english);
  const source = readFileSync(join(ROOT, from), 'utf8');
  const title = source.match(/^# (.+)$/m)[1].replaceAll('`', '');
  const text = source.replace(/^# .+$/m, '');
  // The site has a menu for the languages, but not on the home page of a phone: there the line stays.
  const body = convert(english === HOME ? text : text.replace(/^.*(?:\*\*English\*\*|\[English\]\().*$/m, ''), from, locale);
  const page = join(PAGES, folder, `${slug || 'index'}.md`);

  mkdirSync(dirname(page), { recursive: true });
  writeFileSync(page, frontMatter({ title, from, slug: [folder, slug.replace(/(^|\/)index$/, '')].filter(Boolean).join('/') }, body));
}

rmSync(PAGES, { recursive: true, force: true });
rmSync(PUBLIC, { recursive: true, force: true });
mkdirSync(PUBLIC, { recursive: true });
cpSync(join(ROOT, 'assets/logo.png'), join(PUBLIC, 'logo.png'));

for (const english of texts) for (const locale of Object.keys(locales)) writePage(english, locale);

console.log(`${texts.length} texts, for ${base}.`);
