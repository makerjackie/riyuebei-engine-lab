// Stored as .pack, not Content-Encoding: gzip. Plain static HTTP is sufficient.
export async function inflate(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error(url + ' HTTP ' + response.status);
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function documentAt(url) {
  return JSON.parse(new TextDecoder().decode(await inflate(url)));
}

// Each channel is a stream of uint32 bit patterns. Reassemble the four
// planes, undo ZigZag and prefix-sum modulo 2^32 without using float math.
export function restore(input, cursor, output, at, count, stride) {
  for (let channel=0; channel<stride; channel++) {
    let value = 0;
    for (let i=0, j=at+channel; i<count; i++, j+=stride) {
      const p = cursor+i;
      const z = input[p] | input[p+count]<<8 | input[p+2*count]<<16 | input[p+3*count]<<24;
      value = (value + ((z>>>1) ^ -(z&1))) | 0;
      output[j] = value;
    }
    cursor += count*4;
  }
  return cursor;
}

// Recover the exact RGBE bytes from four planes of horizontal differences.
// The stock HDRLoader accepts a flat Radiance stream as well as row RLE.
export function radiance(bytes) {
  const header = new DataView(bytes.buffer,bytes.byteOffset,8);
  const width = header.getUint32(0,true), height = header.getUint32(4,true);
  if (!width || !height || width*height*4+8 !== bytes.length) throw Error('Invalid RGBE dimensions');
  const flat = new Uint8Array(bytes.length-8);
  let read = 8;
  for (let channel=0; channel<4; channel++) {
    let write = channel;
    for (let y=0; y<height; y++) {
      let sum = 0;
      for (let x=0; x<width; x++, write+=4) flat[write] = (sum += bytes[read++]);
    }
  }
  if (flat[0]===2 && flat[1]===2 && flat[2]<128) throw Error('Ambiguous flat RGBE header');
  return new Blob(['#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y '+height+' +X '+width+'\n',flat]);
}
