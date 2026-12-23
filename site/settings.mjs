// Where the site lives, and its languages: the folder of each one and the end of the names of its files.

const [owner, repository] = ['nielsencampos', 'rattle-streaming-poc'];

export const title = repository;
export const repositoryUrl = `https://github.com/${owner}/${repository}`;
export const site = `https://${owner}.github.io`;
export const base = `/${repository}`;

export const locales = {
  root: { path: '', suffix: '', label: 'English', lang: 'en' },
  'pt-br': { path: 'pt-br', suffix: '.pt-BR', label: 'Português (Brasil)', lang: 'pt-BR' },
  // Plain `es` as the language: Starlight has its own words in it, and none in es-419.
  'es-419': { path: 'es-419', suffix: '.es-419', label: 'Español (Latinoamérica)', lang: 'es' },
};
