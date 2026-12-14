"""從公開的 Pine 策略庫抽出策略原始碼（執行時才下載，不把別人的原始碼放進本 repo）。
來源：github.com/fmzquant/strategies（約 5,800 個，多數來自 TradingView）、github.com/Alorse/pinescript-strategies。
輸出：/tmp/pine/strats.json，每筆 {id, name, code, ver, mtf}。id 用來源檔名的穩定雜湊。
"""
import glob, hashlib, json, os, re, subprocess
W = os.environ.get("PINE_DIR", "/tmp/pine"); os.makedirs(W, exist_ok=True)
for url, d in [("https://github.com/fmzquant/strategies.git", "fmz"), ("https://github.com/Alorse/pinescript-strategies.git", "alorse")]:
    if not os.path.exists(f"{W}/{d}"):
        subprocess.run(["git", "clone", "-q", "--depth", "1", url, f"{W}/{d}"], check=True)
out = []
def add(name, code):
    code = re.sub(r'/\*backtest.*?\*/', '', code, flags=re.S).strip() + "\n"
    v = re.search(r'@version=(\d)', code)
    out.append(dict(id=hashlib.md5(name.encode()).hexdigest()[:10], name=name, code=code,
                    ver=v.group(1) if v else '?', mtf=('security(' in code)))
for f in sorted(glob.glob(f"{W}/fmz/*.md")):
    s = open(f, encoding='utf-8', errors='ignore').read()
    for b in re.findall(r"```[ \t]*[a-zA-Z]*[ \t]*\n(.*?)```", s, re.S):
        if 'strategy(' in b and ('strategy.entry' in b or 'strategy.order' in b):
            add('fmz/' + os.path.basename(f)[:-3], b); break
for f in sorted(glob.glob(f"{W}/alorse/strategies/**/*.pine", recursive=True)):
    c = open(f, encoding='utf-8', errors='ignore').read()
    if 'strategy(' in c: add('alorse/' + os.path.relpath(f, f"{W}/alorse/strategies"), c)
json.dump(out, open(f"{W}/strats.json", "w"))
print(len(out), 'strategies')
