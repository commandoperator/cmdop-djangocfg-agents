/** Fail the story that renders a broken image, not the next story. */
function label(image: HTMLImageElement): string {
  // Do not print data URLs, credentials or query strings.
  const source = image.currentSrc || image.getAttribute('src') || '';
  try {
    const url = new URL(source, document.baseURI);
    return url.protocol === 'data:' ? '(data image)' : url.origin === location.origin ? url.pathname : url.origin + url.pathname;
  } catch { return '(invalid image URL)'; }
}

export async function assertStoryImages(storyId: string, root: ParentNode = document): Promise<void> {
  const images = Array.from(root.querySelectorAll<HTMLImageElement>('img')).filter(
    image => image.currentSrc || image.getAttribute('src') || image.getAttribute('srcset'),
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

export async function checkStoryImages(context: { id: string }): Promise<void> {
  if ('__vitest_browser__' in globalThis) await assertStoryImages(context.id);
}
