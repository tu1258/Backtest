// 用 PineTS 跑同一段 Pine 程式，輸出 closedtrades（驗證用）。
// 用法：node pinets_runner.mjs job.json out.json
// job = {code, series: [{tick, bars:[{open,high,low,close,volume,openTime}]}]}
import { PineTS } from 'pinets';
import fs from 'fs';
const [job, outPath] = [JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), process.argv[3]];
const out = {};
for (const s of job.series) {
  const t0 = Date.now();
  try {
    const pt = new PineTS(s.bars, s.tick, "D")  // 指定日線，timeframe.isdaily 等才會與 TV 一致;
    // 陣列資料沒有 syminfo；設成美股常見的 0.01 最小跳動，與 panel 引擎一致
    pt._syminfo = { ticker: s.tick, tickerid: s.tick, mintick: 0.01, pricescale: 100, minmove: 1, pointvalue: 1, timezone: 'UTC', type: 'stock', currency: 'USD', session: '24x7' };
    const res = await pt.run(job.code);
    const st = res.strategy || {};
    out[s.tick] = {
      ok: true, ms: Date.now() - t0,
      trades: (st.closedtrades || []).map(t => [t.entry_bar_index, t.exit_bar_index, Math.sign(t.size), t.entry_price, t.exit_price, t.entry_id]),
      open: (st.opentrades || []).length,
    };
  } catch (e) {
    out[s.tick] = { ok: false, err: String(e && e.message || e).slice(0, 200) };
  }
}
fs.writeFileSync(outPath, JSON.stringify(out));
