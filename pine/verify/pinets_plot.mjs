// 除錯用：跑 Pine 程式並輸出指定 bar 範圍的 plot 值。node pinets_plot.mjs job.json b0 b1
import { PineTS } from 'pinets';
import fs from 'fs';
const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const [b0, b1] = [Number(process.argv[3]), Number(process.argv[4])];
const s = job.series[0];
const pt = new PineTS(s.bars, s.tick, "D")  // 指定日線，timeframe.isdaily 等才會與 TV 一致;
pt._syminfo = { ticker: s.tick, tickerid: s.tick, mintick: 0.01, pricescale: 100, minmove: 1, pointvalue: 1, timezone: 'UTC', type: 'stock', currency: 'USD', session: '24x7' };
const res = await pt.run(job.code);
if (process.env.WARN) console.error(JSON.stringify(res.warnings||[]).slice(0,1500));
const out = {};
for (const [k, v] of Object.entries(res.plots || {})) out[k] = (v.data || []).slice(b0, b1).map(x => x && typeof x === 'object' ? x.value : x);
console.log(JSON.stringify(out));
