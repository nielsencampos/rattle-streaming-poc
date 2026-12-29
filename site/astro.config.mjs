// The site: Starlight, its languages and its menu.

import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';
import { base, locales, repositoryUrl, site, title } from './settings.mjs';

/**
 * Makes the name of a part of the menu, in the three languages.
 *
 * Args:
 *     en: The name in English.
 *     pt: The name in Portuguese.
 *     es: The name in Spanish.
 *
 * Returns:
 *     What Starlight wants of a name: its `label` and its `translations`.
 */
const group = (en, pt, es) => ({ label: en, translations: { 'pt-BR': pt, es } });

// The pages of docs/ that have a place of their own in the menu. One that no longer exists fails the
// build. Any other page goes to "More", so a new one shows up by itself.
const placed = ['why', 'kafka-on-vinyl', 'poc-article', 'poc-report', 'plan', 'architecture', 'data-model', 'message-format', 'consumer', 'mcp'];
const others = readdirSync(join(import.meta.dirname, 'src/content/docs'))
  .filter((file) => file.endsWith('.md') && file !== 'index.md')
  .map((file) => file.replace(/\.md$/, ''))
  .filter((page) => !placed.includes(page))
  .sort();

export default defineConfig({
  site,
  base,
  trailingSlash: 'always',
  integrations: [
    starlight({
      title,
      logo: { src: '../assets/logo.png', alt: '' },
      favicon: '/logo.png',
      locales: Object.fromEntries(Object.entries(locales).map(([key, { label, lang }]) => [key, { label, lang }])),
      social: [{ icon: 'github', label: 'GitHub', href: repositoryUrl }],
      customCss: ['./src/site.css'],
      components: { MarkdownContent: './src/components/MarkdownContent.astro' },
      sidebar: [
        { link: '/', ...group('Home', 'Início', 'Inicio') },
        'why',
        'kafka-on-vinyl',
        { ...group('Journal', 'Diário', 'Diario'), items: [{ autogenerate: { directory: 'journal' } }] },
        'poc-article',
        'poc-report',
        { slug: 'plan', ...group('Plan', 'Plano', 'Plan') },
        'architecture',
        { ...group('Data and message', 'Dados e mensagem', 'Datos y mensaje'), items: ['data-model', 'message-format', 'consumer', 'mcp'] },
        { ...group('Decisions', 'Decisões', 'Decisiones'), collapsed: true, items: [{ autogenerate: { directory: 'adr' } }] },
        ...(others.length ? [{ ...group('More', 'Mais', 'Más'), items: others }] : []),
      ],
    }),
  ],
});
