/** Fail the story that renders a broken image, not the next story. */
function label(image: HTMLImageElement): string {
  // Do not print data URLs, credentials or query strings.
  const source = image.currentSrc || image.getAttribute('src') || '';
  try {
    const url = new URL(source, document.baseURI);
    return url.protocol === 'data:' ? '(data image)' : url.origin === location.origin ? url.pathname : url.origin + url.pathname;
  } catch { return '(invalid image URL)'; }
}

function isExternal(image: HTMLImageElement): boolean {
  try {
    const url = new URL(image.currentSrc || image.getAttribute('src') || '', document.baseURI);
    return (url.protocol === 'http:' || url.protocol === 'https:') && url.origin !== location.origin;
  } catch { return false; }
}

/** `skipExternal`: the story may load images from another site, so whether that site answers is not the story's fault. */
export async function assertStoryImages(storyId: string, root: ParentNode = document, skipExternal = false): Promise<void> {
  const images = Array.from(root.querySelectorAll<HTMLImageElement>('img')).filter(
    image => (image.currentSrc || image.getAttribute('src') || image.getAttribute('srcset')) && !(skipExternal && isExternal(image)),
  );
  // Eager images must settle. Do not force network loads for offscreen lazy
  // images; check those that have actually attempted to load.
  const pending = images.filter(image => !image.complete && image.loading !== 'lazy');
  if (pending.length) {
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      await Promise.race([
        Promise.allSettled(pending.map(image => image.decode())),
        new Promise<void>(resolve => { timer = setTimeout(resolve, 4000); }),
      ]);
    } finally { clearTimeout(timer); }
  }
  const broken = images.filter(image => image.isConnected && (
    image.complete ? image.naturalWidth === 0 : image.loading !== 'lazy'
  ));
  if (broken.length) throw Error('Story "' + storyId + '" has ' + broken.length + ' broken or unresolved image(s):\n' + broken.map(label).join('\n'));
}

/**
 * Images from another site make a story depend on that site being up: one pravatar.cc hiccup turned a Stage 2 run red
 * (2026-12-16). Opt-in: a Storybook turns it on with the global parameter `forbidExternalImages: true` once its stories
 * have local placeholders (the framework's own keeps them in `public/workbench/img/`). A story whose component must
 * load remote images (map tiles) then opts out with `parameters: { externalImagesAllowed: true }`.
 */
export function assertNoExternalImages(storyId: string, root: ParentNode = document): void {
  const external = Array.from(root.querySelectorAll<HTMLImageElement>('img')).filter(isExternal);
  if (external.length) {
    throw Error('Story "' + storyId + '" loads ' + external.length + ' image(s) from another site; use local placeholders or parameters.externalImagesAllowed:\n'
      + external.map(label).join('\n'));
  }
}

export async function checkStoryImages(context: { id: string; parameters?: Record<string, unknown> }): Promise<void> {
  if (!('__vitest_browser__' in globalThis)) return;
  const parameters = context.parameters ?? {};
  if (parameters.forbidExternalImages === true && !parameters.externalImagesAllowed) assertNoExternalImages(context.id);
  await assertStoryImages(context.id, document, parameters.externalImagesAllowed === true);
}
