// Screenshot 1080x1920 HTML files to JPEG. Usage: node shot.mjs in.html out.jpg [in2 out2 ...]
import { createRequire } from 'node:module'; import { execSync } from 'node:child_process'; import path from 'node:path';
const require = createRequire(import.meta.url); let pw;
try { pw = require('playwright'); } catch { pw = require(execSync('npm root -g').toString().trim() + '/playwright'); }
const a = process.argv.slice(2); const b = await pw.chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
for (let i = 0; i < a.length; i += 2) { await p.goto('file://' + path.resolve(a[i])); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(300);
  await p.screenshot({ path: a[i + 1], type: 'jpeg', quality: 90 }); console.log('shot', a[i + 1]); }
await b.close();
