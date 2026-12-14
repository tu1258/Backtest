# 進度（最新的寫在最上面）

## 給使用者的摘要
**全部完成（2026-12-14 第 10 次自動執行）：最終報告 `pine/results/REPORT.md` 已寫好，PLAN 階段 1–5 完成。**
- 2,463 個公開 Pine v5/v6 策略 → 1,842 個轉換正確（逐筆對照 PineTS）→ 1,844 個跑完約 4,900 檔美股 × 20 年 → 再疊約 40 萬個濾網組合。
- 結論：**隔天才進場的條件下，沒有任何公開策略在統計控制下勝過等權持有或同頻率隨機進出**；濾網／市況也沒有產生新優勢。
- 唯一通過全部關卡的是「做多短期均值回歸、訊號當天收盤成交」（0a3ba81c81、65a01ec272，Sharpe 約 0.8–1.0，等權持有 0.46/0.62），
  但優勢幾乎全在收盤→隔天開盤的跳空，隔天開盤買就和等權持有一樣；而且還沒排除倖存者偏差。
- 階段 6（每日掃描）需要你決定是否要做（見「需要使用者處理」）。之後的排程執行只會確認狀態後結束；建議可以把這個排程任務停掉。

**2026-12-14（第 9 次自動執行）：濾網／市況疊加（PLAN 第 4 節）跑完——加濾網也沒有產生新的優勢。**
- 在 1,816 個策略的交易紀錄上，事後疊加 28 種單層濾網（個股：200MA 上下、RS 前/後 30%、離 52 週高點遠近、ADR、成交額、股價；
  市況：QQQ 50/200MA、站上 50MA 比例、QQQ 波動、新高新低差、4% 動能比；時間：月初月底、11–4 月 / 5–10 月）
  以及 192 種兩層組合（個股 × 市況/時間），**共試了約 40 萬個組合**，每個組合都配一個「同濾網、日期與股票隨機」的對照組。
- 濾網對策略的一般效果幾乎是零：加濾網後 Sharpe 的變化，和同一個濾網套在隨機交易上的變化差不多（中位差 -0.11～+0.02）。
  也就是說濾網只是改變了「在什麼市況下持股」，沒有讓策略本身變好。
- 通過全部關卡（A 組、成本、固定格數、運氣上限、B 組）的組合，全部來自之前已知的 3–4 個策略
  （收盤成交的均值回歸 0a3ba81c81、65a01ec272、只做空的 f2e49633df，以及限價等回檔的 84df397625），沒有新策略冒出來。
  改成隔天開盤進場後，加濾網也救不回來（最好只有 Sharpe 約 0.5–0.6，跟等權持有差不多）。
- 1,000 萬成交額股票池版本結論相同。下一步：寫最終報告 `pine/results/REPORT.md`。

**2026-12-14（第 7 次自動執行）：第 4 輪全市場回測（修正版）完成——在「隔天開盤才進場」的條件下，1,816 個公開策略沒有任何一個通過全部關卡。**
- 修正後（期末仍抱著的虧損部位也算進去、另看固定格數持股）只剩 2 個策略過關，兩個都是**做多的短期均值回歸、而且在訊號當天收盤成交**：
  Larry Williams 3 根＋EMA（0a3ba81c81）、連 3 根下跌買／連 3 根上漲賣（65a01ec272）。A/B 兩組、前後兩段 Sharpe 約 0.8–1.0（等權持有 0.46/0.62），
  參數 ±20% 也都不翻盤（0.64–1.16）。
- 但改成隔天開盤進場後兩個都只剩 0.37–0.61，**跟等權持有差不多**。也就是說優勢完全在「收盤那一刻進場」：
  實務上要在收盤前幾分鐘算訊號、用 MOC（收盤市價）單進場才拿得到，而且仍有倖存者偏差（股票清單是現存上市股票）。
- 這和之前對話的結論一致：日線公開策略裡唯一反覆出現的東西是「急跌後的進場時點」，指標本身沒有優勢。

**2026-12-14（第 6 次自動執行）：階段 4（全市場回測）初步結論——1,816 個通過轉換驗證的公開策略，目前沒有一個是真的優勢。**
- 全市場（約 4,900 檔 × 2006–2026）跑完後，大約只有 1/4 的策略勝過「同樣交易頻率、隨機選股」的對照組，中位數比隨機還差。
- 篩到最後剩 6 個「看起來」通過所有關卡（含保留的 B 組股票）的策略，逐一檢查後**全部是假象**：
  - 4 個是「訊號當天收盤就成交」：改成隔天開盤進場後優勢消失（短期均值回歸的報酬幾乎都在「收盤→隔天開盤」那段跳空）。
  - 2 個（多層 RSI、3 分鐘 K 線突破）是**「賠錢的部位永遠不賣」**：只算已平倉交易時勝率 96–100%，把期末仍抱著的虧損部位算進去後，Sharpe 只剩 0.1–0.6，和等權持有差不多。
  - 1 個（N 根突破、隔天限價掛在訊號 K 線開盤價等回檔）每筆平均扣成本後是負的；它的高 Sharpe 來自「訊號少的日子只有少數幾檔、每檔權重很大」，改成固定格數持股後 Sharpe 只剩 0.21/0.45（低於等權持有 0.46/0.62）。改成隔天開盤市價買則大賠。
- 已修正回測程式（未平倉部位計入、加上固定格數組合的關卡），正在重跑全部策略（第 4 輪）確認排名。
- 跟之前對話的結論一致：日線公開策略裡唯一反覆出現的東西是「短期急跌後的進場時點」（收盤或盤前限價接），不是指標本身。另外注意：股票清單是現存上市股票，有倖存者偏差。

**2026-12-14（第 2 次自動執行）：轉換器 v1 完成（PLAN 階段 3）。**
全部 2,463 個 Pine v5/v6（非多週期）策略都跑過 PineTS 逐筆驗證：**1,813 個通過（74%）**，超過目標 1,000 個。
其餘：不一致 278、未支援 187（主要是陣列 57、盤中時段策略 39、語法解析失敗 47）、兩邊都沒交易 109、PineTS 自己出錯 56、Python 錯誤 20。
這次修掉一個影響很大的錯誤（if/else 條件是常數時 else 分支的遮罩會壞掉），並讓移動停損、收盤成交、成交價跳動格等細節與 PineTS 一致。
驗證已搬到 GitHub Actions 平行跑（12 台 × 4 行程，約 30 分鐘跑完全部）。
下一步是 PLAN 階段 4：把這 1,813 個策略跑全市場（約 4,900 檔 × 2005–2026），再做統計控制。這一步仍然只是「轉換正確」，還沒有判斷 edge。

**2026-12-14：轉換器 v0 完成（PLAN 階段 2）。**
已經能把 TradingView 的 Pine v5/v6 策略自動轉成 Python，一次跑「全部約 4,900 檔美股 × 2005–2026 每天」，
單一策略全市場約 8–30 秒。用 PineTS（獨立的 Pine 執行器）逐筆比對交易來驗證轉換是否正確：
隨機抽 100 個策略、每個策略 5 檔股票，**78 個策略逐筆交易一致率 ≥ 95%（通過）**，
9 個不一致、10 個用到尚未支援的功能、2 個兩邊都沒有交易、1 個 PineTS 自己出錯。
這一步只是確認「轉換正確」，還沒有開始判斷哪個策略有 edge；接下來會擴充支援範圍，然後全市場回測＋統計控制。

## 需要使用者處理
- **階段 6 是否要做（需要你決定）**：唯一過關的是「收盤成交」的短期均值回歸，實務上要收盤前幾分鐘算訊號、下 MOC 單；
  而且股票清單沒有下市股票（倖存者偏差）。建議先取得含下市股票的資料重跑，再決定是否寫成每日掃描。若要做，請在 PROGRESS.md 或對話中說明，
  並說明要 MOC 版還是盤前限價版。沒有指示前，排程執行不會再做新工作。
- 這個每小時的排程任務已經沒有工作可做，可以停用。
- （已處理：排程提示詞已加上 LOCK 檢查。以下保留作紀錄）**同一個排程任務的兩次執行同時在改 pine-panel**：本次執行（session_018iyyvy5…，12:37 UTC 起）還沒結束時，下一次排程執行
  （session_018iyyvv33…，13:38 UTC 起）也開始了，並寫入 `pine/LOCK`。兩邊做了大量重疊的工作；後者把自己的成果放在分支 **`pine-panel-run2`**，
  只把「PineTS 指定日線」修正合進 pine-panel，並已移除 LOCK。原因是單次執行時間（約 2 小時）超過排程間隔。
  建議：把排程間隔拉長到 ≥ 3 小時，或在排程提示詞加上「開工先檢查 pine/LOCK（例如 3 小時內的 LOCK 就直接結束），開工時寫 LOCK、結束時刪除」。

## 下一步（依序）
1. [x] 轉換器 v1：≥ 1,000 個通過驗證。**日線修正後重跑（run 49309575035）：1,817 / 2,463 通過**（fail 276、unsupported 184、no_trades 111、
   pinets_error 55、py_error 20）。`pine/results/verify_all.csv`、`verify_all_diffs.json` 已更新。
1c. [x] 已從 `pine-panel-run2` 移植：顏色改數值、`strategy.risk.allow_entry_in`、`strategy.grossprofit/grossloss`、verify.py `--ids`/`--grep`。
   （本機小測：原本 20 個「顏色比較」失敗策略 → 13 個通過；25 個已通過的顏色策略維持 25/25；31 個 allow_entry_in/gross 策略 → 11 個通過。）
   這些修改**還沒跑全量驗證**；新通過的策略之後要補跑全市場回測（見 2b）。
2. [x] 全市場回測第二輪（run 49340325817，修正移動停損假象後）成功：1,816 ok、1 error（1a85d86574）。
   `pine/results/bt_summary.csv`、`stage4_overview.md`、`selection_top200.csv` 已更新。結果見第 5 次執行紀錄。
2a. [x] 收盤成交敏感度：61 個 pooc 策略（全部）已用 `run_all.py --no-pooc` 重跑（`pine/results/pooc_sensitivity.{csv,md}`）。
   結論：原本前 4 名中的 3 個（f2e49633df、0a3ba81c81、65a01ec272）與 a6cff08388 的優勢主要來自「訊號當根收盤成交」，改成隔日開盤就消失或大減。
2c. [x] 剩下 3 個候選檢查完（`pine/scripts/inspect_candidates.py` → `pine/results/inspect_2c.md`）：**全部是假象**（見第 6 次執行紀錄）。
2d. [x] 第 4 輪全市場回測（run 49365187771）完成：1,816 ok、1 error。`bt_summary.csv`、`stage4_overview.md`、`selection_top200.csv` 已更新，
   第 2 輪改名 `*_run2.*`。pass_all（替代運氣關卡＋B 組＋固定格數）＝ 2：0a3ba81c81、65a01ec272（都是收盤成交）。
   改隔日開盤（`--no-pooc`）→ 都不過（`pooc_sensitivity_run4_pass.csv`）。參數鄰近（`param_neighbors_pass2.csv`）在收盤成交下穩定。
2b. [x] 全量驗證 run 49374952621 完成：**1,842 / 2,463 通過**（fail 269、unsupported 173、no_trades 109、pinets_error 58、py_error 12）。
   `pine/results/verify_all.csv`、`verify_all_diffs.json` 已更新（舊的改名 `*_run49309575035.*`）。新通過 30 個已本機補跑並併入
   `bt_summary.csv`（1,847 列：ok 1,844、timeout 2（8a3fcf52cc、b4dc98d232，本機 900 秒逾時）、error 1）。重跑 `analyze_summary.py`：
   **結論不變**——pass_all 仍只有 0a3ba81c81、65a01ec272（收盤成交）；固定格數 A > 0.5 從 31 → 32。
   - 新失去「通過」的 5 個：4 個 `parse:`（理由空白，本機都能解析、只是慢 5–37 秒 → 應是 Actions 上的解析逾時，不是退步），
     0702f791ae 用到 `timenow`（依執行當下時間決定是否 close_all，結果不固定，本來就不該算數）。它們仍留在 bt_summary（之前已回測）。
   - 30 個新策略的交易紀錄（`bt_trades_extra.parquet`，約 55MB）**無法從本機上傳到 Release**（uploads.github.com 被代理擋，HTTP 415），
     沒有硬繞。之後需要時用 workflow 重跑這 30 個，或全量重跑時一併產生。
3a. [x] 濾網/市況疊加（PLAN 第 4 節）：`pine/scripts/filter_overlay.py`（事後篩選交易紀錄 → A/B 組前後段 Sharpe、0.2% 成本、固定格數、
   同濾網 RT 隨機對照）＋ `analyze_filters.py`（關卡＋濾網一般效果）＋ workflow `pine_filters.yml`（改 `pine/triggers/filters.txt` 觸發；
   內容含 `u10` → 1,000 萬股票池、含 `pairs` → 兩層濾網）。結果 `pine/results/filters_{overview,effect,pass}{,_u10,_pairs}.*`，
   原始表在 Release（`filter_overlay.csv.gz`、`filter_overlay_u10.csv.gz`、`filter_overlay_pairs.csv.gz`）。
   **結論：沒有新策略；通過者全是已知的 pooc 均值回歸 / f2e4 / 84df**（見第 9 次執行紀錄）。
3. [x] 統計控制（PLAN 第 3 節）＋ **最終報告 `pine/results/REPORT.md` 已完成（第 10 次執行）**：`analyze_summary.py` 已實作第一版（A 組兩段 Sharpe > 0.5 且勝等權 → 扣 0.2% 仍正 → 超過隨機對照最大值 → B 組）。
   參數鄰近：`pine/scripts/param_neighbors.py`（input.int/float 一次改一個 ±20%，用 run_all 重跑；已用於 2 個 pass_all）。
   濾網疊加、1,000 萬股票池版本已完成（3a）；QQQ 基準已在各 overview 中。
   **下一步：寫 `pine/results/REPORT.md`（繁中）**——彙整：轉換器覆蓋（verify_all）、全市場結果（stage4_overview）、隨機對照、
   pooc 敏感度（pooc_sensitivity*）、2c 假象檢查（inspect_2c）、濾網疊加（filters_overview*）、參數鄰近、倖存者偏差與限制；
   最後列「實務上唯一值得追的方向：收盤前算訊號、MOC 進場的短期均值回歸（需另外用含下市股票的資料確認）」。
   可選：做空比例高的策略另外看；30 個 extra 策略（交易紀錄未上傳 Release）的濾網疊加。
4. [ ] （可選，只在使用者要求時做；不影響結論）轉換器 v2：陣列（array.*）、`opentrades.entry_id`、`math.random`、numpy 字串 dtype 錯誤、Timestamp 溢位；
   不一致 276 個依 diffs 分類修。
   - 已知 PineTS 與 TV 不同、不必修：v5 的 `timeframe.period`（TV "D"、PineTS "1D"）、盤中時段 `time(tf, session)`（標為未支援）。
   - 未查清：9865e287ab、f194c121ba、3ca413441a / e09d903846（見舊紀錄）；2ad3babb27（`x := if … else x := if …` 巢狀 if 運算式，一致率 0.27）。

## 紀錄

### 2026-12-14（第 10 次自動執行，22:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。寫最終報告 `pine/results/REPORT.md`（繁中）：轉換覆蓋、全市場結果與關卡、通過者、收盤成交敏感度、
  參數鄰近、假象檢查、濾網疊加、限制、實務建議。數字直接取自 bt_summary.csv（1,844 ok：A 組 min Sharpe 中位 -0.34、
  每筆平均中位 -0.2%、35% 為正、做空 > 50% 的 703 個中位 -0.49）與既有 overview 檔。
- 計畫階段 1–5 **全部完成**；階段 6 等使用者決定；轉換器 v2 改為「只在使用者要求時做」。之後的排程執行：確認狀態後直接結束。

### 2026-12-14（第 9 次自動執行，21:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。做 3a（濾網/市況疊加）。
- 新增 `filter_overlay.py`：濾網全以訊號日（進場前一天）收盤已知資料計算；RS＝IBD 40/20/20/20 在股票池內的百分位；
  新高新低＝股票池內 252 日新高數 − 新低數；動能比＝10 日內 ±4% 股票數比。濾網 `none` 與 bt_summary 的 A_sh1 差 < 0.0003（自我檢查通過）。
  單一策略約 2 秒（單層）/ 8–15 秒（含兩層）；Actions 20 台約 3 分鐘（單層）/ 12 分鐘（兩層）。
- 只涵蓋 Release 上有交易紀錄的 1,816 個策略（第 8 次補跑的 30 個沒有上傳成功）。
- **≥2,500 萬股票池、單層 28 種**（50,848 組合）：運氣上限 0.92；A 組關卡 269 組合（113 策略）→ 過運氣 11（4 策略）→ B 組 9（3 策略）：
  f2e49633df（far_52wh / adr_hi4 / stk_below200）、0a3ba81c81、65a01ec272、84df397625（px_lt30，固定格數 B 0.43 → 不算）。
  濾網一般效果（dA − dRT 中位）都在 -0.11～+0.02：例如 nov_apr dA +0.12 但隨機版也 +0.11；px_lt30 讓 80% 策略變好、A 關卡 72 組合，
  但隨機版變好更多（+0.14）→ 是低價股整體報酬高（也最受倖存者偏差影響），不是策略優勢。
- **≥1,000 萬股票池**（`--univ 10`）：EW A 0.47/0.58；過運氣 19（5 策略，多了 a6cff08388 做空 pooc）→ B 組 15（4 策略）；84df397625 nov_apr
  （固定格數 A 0.66/0.55、B 0.61/0.57）勉強過，但 nov_apr 對隨機也 +0.11，且 84df 每筆平均是負的（見 2c）→ 不採信。
- **兩層（個股 × 市況/時間，192 種）＋單層**：399,520 組合，運氣上限 0.97（99.9 分位 0.69）；A 組關卡 2,186 組合（277 策略）→
  過運氣 20（4 策略）→ B 組 14（3 策略），仍是同一批。兩層濾網 edge 中位 > 0 的只有 14%（最高 +0.08）。
- 隔日開盤版（`run_all.py --no-pooc` 3 個 pooc 策略 + 濾網，`filters_nopooc_3pooc.csv`）：0a3b 最好 near_52wh A 0.57/0.62（RT 0.31/0.55、B 0.44/0.62）、
  65a0 最好 px_lt30 0.50/0.73（B 0.45/0.66），f2e4 全負 → 都不勝等權持有／隨機對照太多，不過關。

### 2026-12-14（第 8 次自動執行，20:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。完成 2b（見「下一步」2b）：驗證 run 49374952621 成功，1,842 通過（+25 淨增；新通過 30、失去 5）。
- 30 個新通過的策略本機補跑全市場（2 行程，約 45 分鐘；本機只有 2 核，比 Actions 慢很多），併入 `bt_summary.csv` 後重跑分析：
  基準與關卡數字幾乎不變（A 組 min Sharpe 中位 -0.34、真實減隨機中位 -0.049、pass_all 2）。新策略裡沒有任何一個過 A 組關卡
  （最好的 13d3b7411e A 0.35/0.44、fb5ec8f4e3 每筆平均 +8.8% 但 A 0.28/0.69，屬長抱型，不勝等權）。

### 2026-12-14（第 7 次自動執行，19:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。第 4 輪回測 run 49365187771 約 19:50 完成（1,816 ok、1 error 1a85d86574）。
- 第 4 輪總覽：基準等權 A 0.46/0.62、B 0.45/0.58、QQQ 0.62/0.84。真實策略 A 組 min Sharpe 中位 -0.34（隨機版 -0.31）；
  真實減自己的隨機版中位 -0.05、33% 勝過（第 2 輪 -0.13、24%：計入期末未平倉後，原本「只算已平倉」灌水的策略下降、部分長抱型上升）。
  805 / 1,816 個策略的 A 組 min Sharpe 變動 > 0.01；跌最多的是只停利不停損型（6ea23d8599 0.01 → -0.75、ab0b6c5667 0.75 → 0.12）。
  關卡：A 組 17 → 成本 17 → 原運氣上限 1（f2e49633df）→ B 1；替代運氣關卡 4（0a3ba81c81、65a01ec272、84df397625、f2e49633df）；
  固定格數 A > 0.5 的 31；**pass_all 2：0a3ba81c81、65a01ec272**（84df shK 0.21/0.45、f2e4 shK 0.82/0.20 被固定格數關卡擋下）。
- 兩個 pass_all 都是 pooc（收盤成交）做多均值回歸，平均持有 13–18 天、期末未平倉約 3,000 筆。
  - 固定格數 A 0.69/0.78、0.66/0.78；B 0.60/0.77、0.59/0.71。
  - 隔日開盤（`--no-pooc`，含新口徑）：0a3b A 0.44/0.61（shK 0.40/0.54）、65a0 A 0.37/0.61（shK 0.41/0.56）→ 等於等權持有，不過關。
  - 參數鄰近（收盤成交）：0a3b 的 EMA 高/低週期 2–4 → A min 0.86–1.06；65a0 的進場 2–4 根 → 0.84–0.88、出場 2–4 根 → 0.64–1.16（出場 2 根最好）。
    EMA 濾網預設關閉，所以 emaPeriod 變體結果相同（正常）。
- 新增 `pine/scripts/param_neighbors.py`；`run_all.py` 的隨機種子對變體 id（`原id~參數=值`）取 `~` 前段。
- 觸發全量驗證 run 49374952621（2b，含從 run2 移植的顏色/allow_entry_in/gross），本次結束時 6/12 片仍在跑。

### 2026-12-14（第 6 次自動執行，18:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。做 2c：新增 `pine/scripts/inspect_candidates.py`（每年報酬 vs 等權、beta/alpha、多空腿、固定格數組合、
  持有分位、前 10 大交易、前 1% 貢獻、成交型態；變體 `mkt`=限價改市價、`open`=期末未平倉計入）。結果 `pine/results/inspect_2c.md`。
- **84df397625（N 根突破、限價等回檔）**：每筆平均扣 0.2% 後 -0.06%（中位 -0.96%、勝率 34%），但等權日組合 A 0.93/0.97、alpha t=5.3/3.2。
  差異來自組合權重：每日持股數 49–387 檔，訊號少的日子（2008–09、2020）每檔權重大。改成**固定格數**（每格 1/K，K=該段每日持股數中位，
  不足放現金）→ A **0.21/0.45**（等權持有 0.46/0.62）。改成隔天開盤市價進場（`mkt`）→ -0.14/0.05、21 年都輸等權持有。
  → 不算優勢；它說明「等權日組合」這個口徑會放大「訊號稀少時的集中押注」，之後關卡要同時看固定格數版。
  限價單沒有被取消（Pine 掛單會一直留著），所以實際上是「突破後等跌回訊號 K 線開盤價才買」＝回檔買進，和均值回歸結論一致。
- **ab0b6c5667（多層 RSI）**、**f24932b482（3 分鐘 K 線突破）**：只出停利、不停損 → 已平倉交易勝率 96.5% / 100%，期末未平倉 1,527 / 4,428 筆。
  舊流程只計已平倉交易（等於事先知道哪些部位會賺）。期末未平倉以最後收盤計入後：ab0b A 0.48/0.12（做空腿 -0.24/-0.68）、
  f249 A 0.39/0.56（beta 1.1、alpha ≈ 0）→ 都不勝等權持有。
- **通用修正**：`broker.open_result()`＋`run()` 回傳 `info["open"]`（期末未平倉 lot，以各股最後一根有效 K 線收盤平倉；驗證模式不受影響）。
  `run_all.py` 預設把它們計入（`--closed-only` 恢復舊行為），並輸出 `A_shK1/2`、`B_shK1/2`（固定格數組合 Sharpe）。
  `analyze_summary.py` 加 pass_slots（A 兩段 shK > 0.5）與 pass_all（替代運氣關卡 + B 組 + 固定格數）。
  本機 4 策略試跑：84df shK 0.21/0.45、f2e49633df shK 0.82/0.20、ab0b 0.43/0.12、f249 0.29/0.47 → pass_all 0。
- 觸發第 4 輪全市場回測 run 49365187771（`pine/triggers/backtest.txt`）。
- 注意：股票清單是 `data/stock_ticker.csv`（現存上市股票），有倖存者偏差；長期持有型策略特別受影響。

### 2026-12-14（第 5 次自動執行，17:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。第二輪全市場回測 run 49340325817 成功（1,816 ok、1 error）。
- 第二輪總覽（`stage4_overview.md`）：基準 Sharpe 等權 A 0.46/0.62、QQQ 0.62/0.84。真實策略 A 組 min(前,後) Sharpe 中位 -0.50（隨機版中位 -0.33）；
  真實減自己的隨機版中位 -0.13、只有 24% 勝過自己的隨機版。A 組兩段 > 0.5 且勝等權 37 → 扣 0.2% 仍正 37 → 超過運氣上限（1.16）1 → B 組 1（f2e49633df）。
  移動停損假象已消失（前 25 名平均持有都 ≥ 3 天、Sharpe ≤ 2.3）。
- **運氣上限的問題**：R 對照保留真實策略的進場日與方向，含擇時資訊，不是純運氣（例 0784669cd3：R 版 1.16/1.19、真實 -1.45/-1.45、RT 版 -2.5）。
  `analyze_summary.py` 另加「替代運氣關卡」：只用 RT 對照（日期也打亂）的最大值 0.74，且真實要比自己的 R、RT 對照都高 0.2 →
  6 個通過、B 組也都成立：0a3ba81c81、65a01ec272、84df397625、ab0b6c5667、f24932b482、f2e49633df。原本的關卡也保留。
  另修：min(前,後) 改成 skipna=False（之前前段無交易的策略會只看後段而排進前幾名）。
- **收盤成交敏感度**（`run_all.py --no-pooc`；`compare_pooc.py` → `pooc_sensitivity.md`）：61 個 pooc 策略全部跑完
  。整體中位幾乎不變（+0.05），但前幾名幾乎都是「收盤成交」造成的：
  - f2e49633df（只做空 IBS）：A 2.25/1.28 → **-0.82/-1.06**；B 2.26/1.02 → -0.57/-1.21。
  - a6cff08388（只做空 ATR 賣反彈）：A 1.30/0.66 → -0.56/-0.72。
  - 0a3ba81c81（Larry Williams 3 根＋EMA 均值回歸，做多）：A 0.96/1.12 → 0.44/0.67（不再過關）。
  - 65a01ec272（連 3 根下跌買、連 3 根上漲賣）：A 0.84/1.05 → 0.37/0.66（不再過關）。
  - 解讀：短期均值回歸的報酬大部分在「訊號當天收盤 → 隔天開盤」這段跳空；若實務上能在收盤前幾分鐘用接近收盤的價格算訊號並下 MOC 單，
    這部分可能拿得到（但有輕微前視與收盤價差），隔天開盤才進場就拿不到。與之前對話中「盤前限價單接急跌」的結論一致：優勢在「進場時點」。
  - 有趣的是每筆平均報酬（u25_avg10）兩版幾乎一樣（f2e49633df 都是 -0.1%），差異來自等權日組合在訊號少的日子權重大；之後報告要同時看兩種口徑。
- `run_all.py`：新增 `--no-pooc`；摘要改成每個策略寫一次。

### 2026-12-14（第 4 次自動執行，16:37– UTC）
- 開工 `pine/LOCK` 不存在 → 寫入。第一輪全市場回測 run 49316194019 成功：1,817 個策略，1,816 ok、1 error，單策略中位 36 秒。
- 跑 `analyze_summary.py`：通過 A 組關卡 48 → 扣成本 47 → 超過運氣上限 9 → B 組 9。**但前 9 名都是假象**：
  Sharpe 2.5–12.7、平均持有 0.1–7 天、多半是 `trail_points/trail_offset`（單位是 tick，作者常誤當價格寫 atr*2 → 實際偏移只有幾分錢）。
  舊引擎保守模式用 O→L→H→C 路徑：同一根先上到高點把最佳價推高，再以極小偏移在高點附近出場 → 每筆都吃到 K 線大半段。
- **修正（broker.py，只影響回測用的 conservative=True；驗證模式不變）**：
  - `_exit_trail_cons`：本根用「前一根為止」的移動停損價判斷（開盤跳空 → 不利極值碰停損 → 開盤/有利極值碰限價），判斷完才用本根有利極值更新最佳價與啟動；
    偏移 0 的「一啟動就成交」也延到下一根。
  - 本根由盤中限價單進場（成交價不是開盤價）的股票，本根不算停利（看不出先低後高）；停損照算。收盤成交模式的收盤 exit 不受影響。
  - 本機重跑原前 11 名：前 9 名全部變成負 Sharpe 且與隨機版相當（例 c2b991c8fc：12.74/16.97 → -2.05/-2.49）；
    f2e49633df（無移動停損）不變 2.25/1.28；另 3 個無移動停損策略結果完全不變（確認沒有副作用）。
- 第一輪結果保留為 `pine/results/bt_summary_run1.csv`、`stage4_overview_run1.md`（加註無效）、`selection_top200_run1.csv`。
- 第一輪其餘觀察（大致可信，待第二輪確認）：真實策略 A 組 min(前,後) Sharpe 中位 -0.49，隨機版中位 -0.33；
  真實減自己的隨機版中位 -0.13、只有 25% 勝過自己的隨機版 → 絕大多數公開策略不如同頻率隨機進出。
  基準 Sharpe：A 組等權持有 0.46/0.62、QQQ 0.62/0.84。
- 觸發第二輪 run 49340325817。

### 2026-12-14（第 3 次自動執行，14:37–15:50 UTC）
- 開工檢查 `pine/LOCK`（不存在）→ 寫入 LOCK。上一個「需要使用者處理」的同時執行問題：排程提示詞已加上 LOCK 檢查，之後應不會再重疊。
- 驗證重跑（run 49309575035，含 PineTS 日線修正）完成：1,817 通過（+4）。
- 新增 `pine/scripts/run_all.py`：每策略在整張 panel 上跑（conservative=True），輸出：
  - 交易紀錄 parquet（只存 ≥1,000 萬股票池內的交易；欄位 sid,s,t_in,t_out,dir,px_in,px_out,w）。
  - 摘要：交易數、每筆平均報酬（含股息、扣 0.1%/0.2% 單邊成本）、勝率、平均持有、A/B 組 × 2006–2015/2016– 分段；
    等權日報酬組合（`portfolio.py`）的 Sharpe/CAGR/MDD/曝險，A/B × 兩段，另 0.2% 成本的 Sharpe；
    每策略一個同分布隨機對照（`random_control.py`：同進場日/持有天數/方向，股票隨機 R；或同年內日期隨機 RT）。
  - 單一策略全市場約 15–40 秒（含組合與隨機對照多約 5 秒），單行程記憶體峰值約 2.7GB。
- 本機 4 個策略試跑：真實策略的 Sharpe 跟自己的隨機對照差不多（例：三重 EMA 趨勢 A 組 0.33/0.40，隨機 0.45/0.60；
  等權持有 A 組 0.46/0.62）→ 流程正常，也預告大部分策略不會勝過隨機。
- 股票池注意：C 是分割調整後價格，「股價 ≥ 5」對早年之後大量分割的股票會排除（輕微未來資訊，對做多偏保守）；
  隨機對照碰到下市（出場日無價格）的交易會被丟掉；做空不計借券費；期末未平倉部位不計入。
- 新增 `.github/workflows/pine_backtest.yml`（改 `pine/triggers/backtest.txt` 觸發），第一次觸發後發現要把組合指標放進去，取消（run 49315786300）
  後重新觸發 run 49316194019。
- `analyze_summary.py`：讀摘要做第 3 節的關卡篩選與真實 vs 隨機比較，輸出 `stage4_overview.md`、`selection_top200.csv`。

### 2026-12-14（第 2 次自動執行，12:37–14:40 UTC）
- **重大錯誤修正**：`tb()` 對純量回傳 Python bool，產生的程式碼用 `M & ~c` 組 else 遮罩，`~True` = -2、`~False` = -1 → 遮罩變成整數陣列
  （被當成索引），所有「條件是常數（例如 input 開關、字串比較）的 if/else」的 else 分支都算錯。改成回傳 `np.bool_`。例：d0f954b888 從 0.20 → 1.00。
- 移動停損改成沿 K 線內路徑（開→較近極值→另一極值→收）逐段模擬，規則對齊 PineTS `walkTrail`：trail_offset 取整數 tick（截斷）、
  profit/loss 往外取整、偏移 0 時一啟動就以啟動價成交、下單時收盤已達啟動價則立即啟動（peak=收盤）、trail_price 遠離收盤取格、
  v5「價格腿優先」（limit/stop/trail_price 優先於 profit/loss/trail_points）、v6 取較近者；from_entry 沒有部位也沒有掛單時 exit 不建立。
- `process_orders_on_close`：本根新掛的 exit 在收盤可成交時於收盤成交（8b8811b00f 0.51 → 1.00）。
- 驗證模式（conservative=False）成交價與撮合用 OHLC 放到 0.01 跳動格（PineTS 行為；修掉 close == position_avg_price 這類邊界）；回測模式不放格。
- 新功能：`strategy.order`（淨額、FIFO、不受 pyramiding 限制）、`strategy.closedtrades.*(i)`（保留每檔最近 8 筆）、
  `opentrades.entry_time/profit`、`eventrades`、`ta.accdist/pvt/wad/nvi/pvi/iii/wvad`、`ta.percentile_linear_interpolation/nearest_rank`、
  `syminfo.minmove/pricescale`、`strategy.commission.*`/`strategy.oca.*` 常數、向量版 `timestamp()`。
- verify.py：每 10 個策略寫一次 CSV、Python 端逾時（240 秒）、PineTS 逾時 120 秒。
- 新增 `.github/workflows/pine_verify.yml`（修改 `pine/triggers/verify.txt` 觸發；12 片 × 4 行程）＋ `pine/scripts/merge_verify.py`，
  結果上傳 Release `pine-data`（`verify_all.csv`、`verify_all_diffs.json`），也 commit 到 `pine/results/`。
  注意：本機沙盒抓不到 Actions artifact（blob 網域被擋），所以由 workflow 上傳到 Release 再用 REST 下載。
- **全量驗證（Actions run 49302415186）**：2,463 個 → pass 1,813、fail 278、unsupported 187、no_trades 109、pinets_error 56、py_error 20。
  通過的策略交易數中位 572（5 檔 × 20 年）。fail 的一致率分佈：<50% 133、50–80% 67、80–90% 41、90–95% 37。
  （此次 run 的程式碼還沒有 v6 `timeframe.period = "1D"` 的修改，影響極小。）
- `pine/results/verify_v1_b.csv`：本機舊碼對 offset 100–370 的部分結果（修正前），僅供對照。


### 2026-12-14（另一個同時執行的排程，13:38–14:30 UTC；成果在分支 pine-panel-run2）
- **重要修正（已放進 pine-panel）**：PineTS 要用 `new PineTS(bars, tick, "D")` 指定日線。原本 PineTS 認為不是日線，
  `timeframe.isdaily`、`timeframe.period == 'D'` 等判斷與 TV 不同，造成假的不一致（例：f0ee1995a7 0% → 100%、8a3fcf52cc 15% → 100%）。
- 在分支 pine-panel-run2 上獨立實作了 strategy.order、closedtrades.*、opentrades.entry_time/profit、allow_entry_in、顏色數值、ta.pvt/accdist、
  pooc 收盤成交 exit、移動停損 K 線內路徑（與固定停損/限價同一路徑判斷）。用該分支引擎驗證：v0 的 100 個 80 通過（無退步）、
  offset 100 起 150 個 108 通過（可比對者約 86%）、累計 188 個通過。
- 推送時發現本次（12:37 起）執行已在 pine-panel 推了重疊的實作（見「需要使用者處理」），因此未合併，只把 PineTS 日線修正放進來。
- 觀察：pynescript 解析約 1 秒/策略；`time(tf, session)` 在 PineTS 日線上回傳 na，無法驗證 TV 行為，維持不支援。

### 2026-12-14（第 1 次自動執行）
- 確認 Release `pine-data` 已由 `pine_data.yml` 產生：`panel.npz`（5,525 日 × 4,871 檔，2005-01-03 ～ 2026-12-14；最後一列全為 NaN，當天還沒收盤，程式會自動跳過）。
  - 注意：`gh release download` 走 GraphQL 會被擋，改用 REST（寫在 pine/README.md）。
- 安裝 pynescript、PineTS 0.13.1（`pine/verify/package.json` 鎖版本；`npm i` 在 pine/verify/）。
- **轉換器 v0**（`pine/transpiler/compile.py`）：解析 → 產生逐日 step(M) 函式。支援：算術/比較/邏輯/三元、`[n]`（常數或動態）、
  `var`/`varip`、`:=`/`+=`、if/else if/else（遮罩）、switch（有/無 subject）、`for i = a to b [by s]`（含 break/continue、向量邊界）、
  使用者函式（每個呼叫點內聯，各自的狀態/歷史）、tuple 解構、input.*（取預設值）、math.*、nz/na/fixnan、timestamp/year/month/dayofweek…、
  barstate.*、syminfo.mintick（0.01）、timeframe.*（日線）、畫圖類語句忽略。
- **ta.***（`pine/engine/ta.py`，語意對照 PineTS 原始碼）：sma ema rma wma vwma hma swma alma rsi atr tr stdev variance dev
  highest lowest highestbars lowestbars range change mom roc crossover crossunder cross rising falling macd stoch bb bbw kc kcw cci
  supertrend barssince valuewhen pivothigh pivotlow dmi linreg cum obv mfi wpr percentrank median max min cmo tsi correlation sar vwap(日線=src)。
  ta.sar 與 PineTS 全序列差 < 1e-10。
- **撮合引擎**（`pine/engine/broker.py`）：市價單下一根開盤；限價/停損進場；strategy.exit 的 stop/limit/profit/loss/trail（含本根內移動停損）；
  多個 exit 掛同一 entry；部分出場（qty/qty_percent，交易紀錄帶權重 w）；同 id 的 exit 成交後同一部位內不再成交；
  pyramiding；反手；process_orders_on_close（含可成交的限價單在收盤成交）；close(immediately)；cancel；
  數量照 TV（fixed/cash/percent_of_equity）讓 position_size/openprofit/equity 一致；委託價放到 0.01 跳動格。
  不模擬保證金/拒單/手續費/滑價（驗證時也把 PineTS 的 margin 設 0、拿掉 slippage）。
- **v0 驗證**（`pine/results/verify_v0.csv`，差異細節 `verify_v0_diffs.json`）：v5/v6 非多週期策略固定洗牌後的前 100 個 × 每個 5 檔股票：
  - 通過 78、不一致 9、未支援 10、兩邊皆無交易 2、PineTS 錯誤 1。
  - 修過的問題：函式最後一行是賦值時的回傳值、多個 exit 同 entry、percent_of_equity 時 PineTS 會因資金不足拒單（改成驗證時 margin=0）、
    stoch 無法計算時沿用前值、移動停損本根內觸發、收盤成交模式的限價單、slippage。
  - 仍不一致：9865e287ab（次跳動停損＋同根反手）、b562f3205a（次跳動移動停損）、b6aef070a9/6ea23d8599（多個部分出場的數量保留）、
    0409ae302e（ta.vwap：PineTS 在日線上的 vwap 不是每根重設，跟 TV 不同；我們採 TV 語意）、0dfc42341c（pyramiding=5）、
    2c965258a7、76b573a624、a35c45d800（未細查）。
- 全市場速度：簡單策略（SMA+MACD）4,871 檔 × 5,525 日約 8 秒、記憶體 < 2GB。

### 2026-12-14（對話中）
- 建立分支 pine-panel、PLAN.md、資料腳本、`pine_data.yml`。初步發現：5,153 個策略可抽出（v5 2,504、v6 336、v4 1,422、更早的 842）；
  pynescript 隨機 60 個全可解析；PineTS 在 AAPL 5,500 根日線約 0.28 秒/策略。v5/v6 中 66% 用到 var/陣列/迴圈，程式行數中位 33。
