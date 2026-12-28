export interface Release {
  version: string;
  publishedAt: string | null;
}
export interface PackageMetadata {
  name: string;
  description: string;
  latest: string | null;
  releases: Release[];
  sourceUrl: string;
  retrievedAt: string;
}
export function registryUrl(input: string): string {
  const name = input.trim();
  if (name.length > 214 || !/^(?:@[a-z0-9._~-]+\/)?[a-z0-9][a-z0-9._~-]*$/.test(name)) {
    throw new Error('Enter a valid npm package name.');
  }
  return 'https://registry.npmjs.org/' + encodeURIComponent(name);
}
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Invalid registry response.');
  return value as Record<string, unknown>;
}
export function parseMetadata(value: unknown, name: string, sourceUrl: string): PackageMetadata {
  const data = record(value);
  if (data.name !== name) throw new Error('Registry package name mismatch.');
  const versions = record(data.versions);
  const times = record(data.time ?? {});
  const tags = record(data['dist-tags'] ?? {});
  const releases = Object.keys(versions).map(version => {
    const time = times[version];
    return { version, publishedAt: typeof time === 'string' && Number.isFinite(Date.parse(time)) ? time : null };
  });
  releases.sort((a,b) => (b.publishedAt ?? '').localeCompare(a.publishedAt ?? ''));
  return {name, description: typeof data.description === 'string' ? data.description : '', latest: typeof tags.latest === 'string' ? tags.latest : null, releases, sourceUrl, retrievedAt: new Date().toISOString()};
}
export async function fetchPackage(input: string, signal: AbortSignal): Promise<PackageMetadata> {
  const name = input.trim();
  const url = registryUrl(name);
  const response = await fetch(url, {signal, cache: 'no-store', credentials: 'omit', headers: {Accept: 'application/json'}});
  if (response.status === 404) throw new Error('Package not found.');
  if (response.status === 429) throw new Error('Registry rate limit reached. Try again later.');
  if (!response.ok) throw new Error('Registry request failed (' + response.status + ').');
  return parseMetadata(await response.json(), name, url);
}
