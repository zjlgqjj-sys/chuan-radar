# 参与贡献 ChuanRadar

谢谢你想让雷达更准一点。这个项目刻意保持小而透明：规则好读、扩展零构建、测试能离线跑。

## 本地开发

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 后端测试
python -m unittest discover -s tests -v
# 或：pytest -q

# 扩展语法检查
node --check extension/background.js
node --check extension/content.js
node --check extension/popup.js

# 扩展行为冒烟测试（需要先启动本地服务）
npm install
python -m chuanradar --mode heuristic
# 另开终端：
npm run test:extension
```

Windows 沙箱里 `sqlite3` 可能无法在 `%TEMP%` 下建库，测试会把临时库放在项目内 `_test_tmp/`（已 gitignore），测完自动清理。

## 加一条新的「串味 / AI 腔 / 硬广」线索

1. 打开 [`chuanradar/heuristics.py`](chuanradar/heuristics.py)，找到对应的 `CHUAN_CUES` / `AI_CUES` / `AD_CUES`。
2. 用 `_cue(regex, weight, tag)` 追加一条。`tag` 决定锐评用哪句模板；新 tag 记得在 `_reason_for()` 里补一个分支。
3. 在 [`tests/test_heuristics.py`](tests/test_heuristics.py) 加两条测试：
   - 正例：这条评论应该被判成什么、分数至少多少；
   - 反例：包含相似字面但**不应该**误伤的正常评论。
4. 跑 `python -m unittest discover -s tests -v`。

调参小提示：单条普通线索权重别超过 0.8；误伤成本远高于漏判，宁可让 LLM 引擎补刀也别乱贴「串子」。

## 接一个新站点

扩展适配集中在 [`extension/content.js`](extension/content.js)：

- `collectContainers()`：返回“每条评论的容器元素”（可穿透 open shadow root）；
- `getTextElement(container)`：在容器内找到正文元素；
- `manifest.json` 的 `content_scripts.matches` 加上站点匹配。

不要依赖某个容易变的 class 链做唯一判断；给选择器留回退顺序，并用 jsdom 加一个冒烟用例。

## 提交 PR

- 一个 PR 只做一件事，标题写清楚「加了什么 / 修了哪条误判」。
- 附上复现评论（可打码）与前后对比：`旧标签 分数 → 新标签 分数`。
- 不提交真实 API Key、Cookie、个人聊天/评论数据、`data/`、`_test_tmp/`。
- 不提交有版权的表情包/图片素材。
- 跑一遍上面的后端与扩展检查，贴结果即可。

## 行为准则

- 这个项目是娱乐 + 辅助判断，不欢迎把它拿去挂人、网暴、批量举报或训练「举报机器人」的用法。
- 不评价评论者立场对错，不针对地域、性别、民族、职业等群体；线索词只描述表达风格。
- 对误伤保持幽默感：每一句「离谱，误伤」都是数据，不是攻击。

