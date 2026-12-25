import { HDRLoader as Original } from './HDRLoader.base.js';
import { inflate, radiance } from '../src/inflate.js';

export class HDRLoader extends Original {
  async loadAsync(url, progress) {
    const local = URL.createObjectURL(radiance(await inflate(url + '.pack')));
    try {
      return await super.loadAsync(local, progress);
    } finally {
      URL.revokeObjectURL(local);
    }
  }
}
