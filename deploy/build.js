// Runs inside the n8n container. Reads .env from standard input, writes the logins and the filled-in workflows to /tmp/build.
// Prints the ids of the workflows that have everything they need. The others are loaded but stay switched off.
const fs = require('fs');
const env = {};
for (const line of fs.readFileSync(0, 'utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_]+)=(.*)$/);
  if (m) env[m[1]] = m[2].trim().replace(/^(["'])(.*)\1$/, '$2');
}
const settings = JSON.parse(fs.readFileSync('/setup/config/settings.json', 'utf8'));
const channels = settings.channels;
settings.public_address = 'https://' + env.DOMAIN;
for (const k in settings) if (Array.isArray(settings[k])) settings[k] = settings[k].join(',');

const google = env.GOOGLE_KEY_JSON ? JSON.parse(env.GOOGLE_KEY_JSON) : null;
const youtubeThere = env.YOUTUBE_LOGIN_EXISTS === '1';
// name: [id, n8n type, is it there?, data]
const logins = {
  database: ['ContentDatabase1', 'postgres', true, { host: 'db', port: 5432, database: 'content', user: 'content', password: env.CONTENT_DB_PASSWORD, ssl: 'disable', maxConnections: 10 }],
  studio: ['ContentStudio001', 'httpBearerAuth', env.STUDIO_TOKEN, { token: env.STUDIO_TOKEN }],
  telegram: ['ContentTelegram1', 'telegramApi', env.TELEGRAM_BOT_TOKEN, { accessToken: env.TELEGRAM_BOT_TOKEN, baseUrl: 'https://api.telegram.org' }],
  google: ['ContentGoogle001', 'googleApi', google, google && { region: 'global', email: google.client_email, privateKey: google.private_key }],
  youtube: ['ContentYoutube01', 'youTubeOAuth2Api', youtubeThere || env.YOUTUBE_CLIENT_ID, { clientId: env.YOUTUBE_CLIENT_ID, clientSecret: env.YOUTUBE_CLIENT_SECRET }],
  instagram: ['ContentInstagrm1', 'facebookGraphApi', env.INSTAGRAM_TOKEN, { accessToken: env.INSTAGRAM_TOKEN }],
  buffer: ['ContentBuffer001', 'httpBearerAuth', env.BUFFER_API_KEY, { token: env.BUFFER_API_KEY }],
};
const loginFor = (n) => ({ postgres: 'database', telegram: 'telegram', telegramTrigger: 'telegram', googleSheets: 'google', youTube: 'youtube', facebookGraphApi: 'instagram',
  httpRequest: n.parameters.url?.includes('buffer.com') ? 'buffer' : n.parameters.authentication ? 'studio' : undefined })[n.type.split('.').pop()];
// A channel that is not used does not need a login
const unused = new Set([['youtube', 'youtube'], ['instagram', 'instagram'], ['tiktok', 'buffer']].filter(([c]) => !channels.includes(c)).map(([, l]) => l));

const ready = [];
const out = '/tmp/build';
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out + '/workflows', { recursive: true, mode: 0o700 });
fs.writeFileSync(out + '/logins.json', JSON.stringify(Object.entries(logins).filter(([name, l]) => l[2] && !(name === 'youtube' && youtubeThere))
  .map(([name, [id, type, , data]]) => ({ id, name: 'Content: ' + name, type, data }))), { mode: 0o600 });
for (const file of fs.readdirSync('/setup/n8n').filter((f) => f.endsWith('.json')).sort()) {
  const w = JSON.parse(fs.readFileSync('/setup/n8n/' + file, 'utf8'));
  const missing = new Set();
  w.settings.timezone = settings.timezone;
  for (const n of w.nodes) {
    for (const a of n.parameters.assignments?.assignments ?? []) if (a.name in settings) a.value = settings[a.name];
    const name = loginFor(n);
    if (!name) continue;
    if (logins[name][2]) n.credentials = { [logins[name][1]]: { id: logins[name][0], name: 'Content: ' + name } };
    else if (!unused.has(name)) missing.add(name);
  }
  fs.writeFileSync(`${out}/workflows/${w.id}.json`, JSON.stringify(w));
  if (missing.size) console.error(`  off: ${w.name} (no login in .env for: ${[...missing].join(', ')})`);
  else ready.push(w.id);
}
// n8n switches a workflow on only after the workflows it calls
const first = ['ContentErrors001'];
console.log([...first.filter((id) => ready.includes(id)), ...ready.filter((id) => !first.includes(id))].join('\n'));
