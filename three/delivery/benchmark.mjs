// Measure the interactive preview, not the renderer's offscreen capture mode.
// Usage: node three/delivery/benchmark.mjs <build root> <new report.json> [rounds] [Mbps] [shots]
import { chromium } from 'playwright-core';
import { createServer } from 'node:http';
import { createReadStream } from 'node:fs';
import { stat, writeFile } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';
import { pipeline } from 'node:stream/promises';
import { platform, arch } from 'node:os';

const [base, output, repeat = '3', rate = '100', sequence = 'bay'] = process.argv.slice(2);
const rounds = Number(repeat), mbps = Number(rate);
if (!base || !output || !Number.isInteger(rounds) || rounds < 1 || !(mbps >= 0)) {
  throw new Error('Expected build root, new report path, positive integer rounds, Mbps (0 disables shaping)');
}
const mime = { '.js':'text/javascript', '.html':'text/html; charset=utf-8', '.css':'text/css',
  '.json':'application/json', '.jpg':'image/jpeg', '.png':'image/png', '.hdr':'image/vnd.radiance' };
const args = ['--enable-gpu','--disable-software-rasterizer','--force-color-profile=srgb',
  ...(platform() === 'darwin' ? ['--use-angle=metal'] : ['--use-angle=vulkan','--enable-features=Vulkan'])];

function staticSite(root, transfers) {
  return createServer(async (req,res) => {
    const socket = req.socket, start = socket.bytesWritten;
    const send = (status, bytes = 0, type = '') => {
      res.on('finish', () => transfers.push({path:req.url,status,body:bytes,http:socket.bytesWritten-start}));
      res.writeHead(status, {'Content-Length':bytes, 'Content-Type':type || 'application/octet-stream',
        'Cache-Control':'no-store'});
    };
    try {
      if (req.url === '/favicon.ico') { send(204); return res.end(); }
      const url = new URL(req.url, 'http://127.0.0.1');
      const filename = resolve(root, '.' + (url.pathname === '/' ? '/index.html' : decodeURIComponent(url.pathname)));
      if (req.method !== 'GET' || !filename.startsWith(root+sep)) throw Error('Outside root');
      const info = await stat(filename);
      if (!info.isFile()) throw Error('Not a file');
      send(200,info.size,mime[extname(filename)]);
      await pipeline(createReadStream(filename),res);
    } catch (error) {
      if (res.headersSent) return res.destroy();
      send(404); res.end();
    }
  });
}

// preview() queues its drawing callback before labReady resolves. On the very
// same RAF, read back the default framebuffer, before the compositor clears it.
function watchFrame() {
  addEventListener('DOMContentLoaded', () => {
    window.measurement = window.labReady.then(({info}) => new Promise((resolve,reject) => {
      requestAnimationFrame(() => {
        try {
          const canvas = document.querySelector('#view');
          const gl = canvas.getContext('webgl2');
          const {width:w, height:h} = canvas;
          if (w!==1280 || h!==720 || info.capture || info.samples!==1 || info.shadow!==2048 ||
              /swiftshader|llvmpipe|software|warp/i.test(info.adapter)) throw Error(JSON.stringify(info));
          const rgba = new Uint8Array(4*w*h);
          gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
          const ms = performance.now();
          if (gl.getError() || gl.isContextLost()) throw Error('WebGL readback failed');
          let lo = 255, hi = 0;
          for(let i=0; i<rgba.length; i+=64) {
            lo = Math.min(lo,rgba[i]);
            hi = Math.max(hi,rgba[i]);
          }
          if (hi-lo<16) throw Error('Empty frame');
          const bytes = performance.getEntriesByType('navigation').concat(performance.getEntriesByType('resource'))
            .filter(e => e.name.startsWith(location.origin+'/')).reduce((n,e)=>n+e.encodedBodySize,0);
          crypto.subtle.digest('SHA-256',rgba).then(hash=>resolve({
            ms:Math.round(ms), adapter:info.adapter, triangles:info.triangles, encodedBodyBytes:bytes,
            rgbaSha256:[...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join('')
          }),reject);
        } catch (error) { reject(error); }
      });
    }));
  }, {once:true});
}

async function run(edition,shot) {
  const transfers = [];
  const server = staticSite(resolve(base,edition,'three'),transfers);
  await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok));
  let browser;
  try {
    const chrome = process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {channel:'chrome'};
    browser = await chromium.launch({...chrome,headless:true,args});
    const origin = 'http://127.0.0.1:' + server.address().port;
    const page = await browser.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1,serviceWorkers:'block'});
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
    if (mbps) await cdp.send('Network.emulateNetworkConditions',{
      offline:false,latency:0,downloadThroughput:mbps*1e6/8,uploadThroughput:-1
    });
    page.on('pageerror',error=>console.error(error.message));
    page.on('console',item=>{ if(item.type()==='error') console.error(item.text().slice(0,500)); });
    await page.route('**/*',r=>new URL(r.request().url()).origin===origin ? r.continue() : r.abort());
    await page.addInitScript(watchFrame);
    await page.goto(origin+'/?shot='+encodeURIComponent(shot), {waitUntil:'domcontentloaded',timeout:120000});
    const result = await page.evaluate(()=>Promise.race([
      window.measurement, new Promise((_,reject)=>setTimeout(()=>reject(Error('First frame timed out')),180000))
    ]));
    if (transfers.some(t=>t.status>=400)) throw Error(JSON.stringify(transfers.filter(t=>t.status>=400)));
    const total = (key,pattern)=>transfers.filter(t=>pattern.test(t.path)).reduce((n,t)=>n+t[key],0);
    const bodyBytes = total('body',/./);
    if (bodyBytes!==result.encodedBodyBytes) throw Error('Browser and server byte counts differ: '+JSON.stringify([bodyBytes,result,transfers]));
    return {edition,shot,chrome:browser.version(),...result,bodyBytes,
      httpBytes:total('http',/./),responses:transfers.length,
      geometryBytes:total('body',/\/stage\/(scene\.bin|blocks\/)/),
      skyBytes:total('body',/\/stage\/sky\//),textureBytes:total('body',/\/stage\/textures\//)};
  } finally {
    await browser?.close().catch(()=>{});
    server.closeAllConnections();
    await new Promise(ok=>server.close(ok));
  }
}

const report = {platform:platform(),arch:arch(),node:process.version,rounds,mbps,results:[]};
await writeFile(output,JSON.stringify(report),{flag:'wx'});
for (const shot of sequence.split(',')) {
  for (let i=0;i<rounds;i++) {
    const order = i%2===0 ? ['original','compact'] : ['compact','original'];
    for (const edition of order) {
      const sample = await run(edition,shot);
      console.log(JSON.stringify(sample));
      report.results.push(sample);
      await writeFile(output,JSON.stringify(report,null,2)+'\n');
    }
  }
  if (new Set(report.results.filter(row=>row.shot===shot).map(row=>row.rgbaSha256)).size!==1) {
    throw Error('First-frame RGBA mismatch for '+shot);
  }
}
