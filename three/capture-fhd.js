// The CLI serves this adapter at /src/renderer.js on its own capture page.
// A query selects the original on-disk module without re-entering the adapter.
import { createEngine as render } from './renderer.js?original';

export function createEngine(canvas, book, shot, settings) {
  return render(canvas, { ...book, width: 1920, height: 1080 }, shot, settings);
}
