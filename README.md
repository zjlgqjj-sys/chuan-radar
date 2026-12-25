<div align="center">

<img src="docs/preview.png" alt="串子雷达演示预览" width="920">

# 串子雷达 ChuanRadar

**只有串子才懂串子。** 给 B 站评论区装一台本地优先的「味觉雷达」。

[![License: MIT](https://img.shields.io/badge/license-MIT-3ddc97.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](pyproject.toml)
[![Manifest V3](https://img.shields.io/badge/chrome-Manifest%20V3-fb7299.svg)](extension/manifest.json)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-ffb020.svg)](CONTRIBUTING.md)

</div>

> [!NOTE]
> 娱乐向辅助工具，不是事实核查、不是审查、更不是给人定性的判官。雷达也会看走眼——点「离谱，误伤」就是在教它做人。

## 它是什么

装上扩展后，B 站评论区里**可疑的评论**旁边会多一枚小徽章（正常评论默认不打扰，弹窗里可打开「显示真情实感徽章」让每条都戴）：

| 徽章 | 含义 |
|---|---|
| `串味 89%` | 疑似反串：捧杀、高级黑、假装赞同实际递刀、抽象梗复读 |
| `AI 水军 77%` | 模板化结构、客服腔收尾、工整得不像来冲浪的 |
| `硬广 91%` | 私信/主页引流、卖课卖资料、副业返利、带货链接 |
| `真情实感 96%` | 没闻出话术和阴阳味，先当老实人处理 |

- **点开或悬停徽章**：弹出雷达锐评（一句人话理由）+ 四维分数 + 证据词；还能点「准，加鸡腿 / 离谱，误伤」。
- **老实人模式**：一键折叠高置信度（≥ 80）的 **硬广 / AI 水军**，被折叠的评论随时可以手动展开；**不会折叠串味和正常评论**。
- **默认只标可疑的**：真实 B 站页面动辄几百条「999」，所以扩展默认隐藏 `真情实感` 徽章，只让串味 / AI 水军 / 硬广跳出来；弹窗里可打开「显示『真情实感』徽章」看全量标注（在线演示场仍展示全部 6 条）。
- **离线可用**：不配任何 API Key 也能跑，内置零依赖启发式引擎；想要更懂上下文，可接任意 OpenAI 兼容接口（DeepSeek / Ollama / vLLM / OpenAI……），失败自动回退离线规则。
- **本地优先**：服务默认监听 `127.0.0.1:8765`；反馈默认不含原文，结果缓存可能包含评论片段；扩展不会自动发评论、私信或点赞。

## 快速开始

### 1. 启动本地雷达

需要 Python 3.10+。

```powershell
cd chuan-radar

python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS / Linux: source .venv/bin/activate

pip install -e .
python -m chuanradar                # 默认 http://127.0.0.1:8765 ，离线启发式
```

打开 <http://127.0.0.1:8765/demo> 就能看到演示场（6 条虚构评论，由本机引擎实时打分）。

```powershell
python -m chuanradar --heuristic     # 强制离线引擎，不调用任何模型
python -m chuanradar --port 8765
curl http://127.0.0.1:8765/health    # 看当前引擎状态
```

### 2. 装上浏览器扩展（Chrome / Edge）

1. 地址栏打开 `chrome://extensions`（Edge 用 `edge://extensions`）。
2. 打开右上角 **开发者模式**。
3. 点 **加载已解压的扩展程序**，选择本仓库的 `extension/` 目录。
4. 打开任意有评论区的 B 站视频页（如 `https://www.bilibili.com/video/BV...`）。评论区加载后，可疑评论的文字后会出现徽章；若没出现，刷新一下页面。
5. 点工具栏的雷达图标可看引擎状态、缓存条目、反馈统计，并开关「老实人模式」和「显示『真情实感』徽章」。

扩展只申请了 `storage` 权限和 `127.0.0.1` / `localhost` 的本地访问权限，不读取其他网站。

### 3. 可选：换上更聪明的 LLM 引擎

```powershell
Copy-Item .env.example .env
# 编辑 .env，填入你的 OpenAI 兼容接口（不要提交 .env）
```

```dotenv
# 例 1：DeepSeek
CHUANRADAR_MODE=auto
CHUANRADAR_LLM_BASE=https://api.deepseek.com/v1
CHUANRADAR_LLM_KEY=
CHUANRADAR_LLM_MODEL=deepseek-chat

# 例 2：本机 Ollama（文本不出本机）
# CHUANRADAR_LLM_BASE=http://127.0.0.1:11434/v1
# CHUANRADAR_LLM_KEY=ollama
# CHUANRADAR_LLM_MODEL=qwen2.5:7b
```

重启 `python -m chuanradar`。`auto` 模式下有 Key 就用 LLM、没有就用离线启发式；`/health` 会显示当前引擎与模型。请只在本机填写 `CHUANRADAR_LLM_KEY`，并先核对模型服务地址。项目不会自动读取其他应用的通用密钥。

**隐私提示**：使用远程模型时，服务会把评论文本发送至你配置的提供方。远程接口须使用 HTTPS，本机接口可以使用 HTTP。扩展把评论文本和临时序号交给本机服务。服务没有身份验证，请保持回环监听，只在可信设备上运行。

## 离线启发式引擎是怎么打分的

规则全部写在 [`chuanradar/heuristics.py`](chuanradar/heuristics.py)，可读、可改、可 PR：

- 每条评论会命中若干 **线索（cue）**：如「不会真有人……吧」「建议申遗」「遥遥领先」给串味加分；「总的来说 / 首先其次 / 希望以上内容对你有所帮助」给 AI 水军加分；「私信 / 免费领取 / 仅限前 N 名 / 主页置顶」给硬广加分。
- 例如，虚构的推广语「评论区发送123，免费分享给大家，认准本UP」会被识别为 **硬广（引流漏斗）**；而单独一句「私你了」证据不足，仍按正常回复处理。
- 各维度原始分经饱和曲线映射到 0–100（不是概率，是「味觉浓度」）。超过阈值才贴对应徽章：`串味 ≥ 34`、`AI 水军 ≥ 45`、`硬广 ≥ 38`；都不够就归为 `真情实感`。
- 「求个链接」「淘宝同款可以吗」这类正常提问会做扣分处理，不把老实人当广告。
- 锐评理由由主线索模板生成，例如「先捧到天花板再顺手一推，这串味藏不住了。」

实测样例（离线引擎）：

| 评论（节选） | 判定 |
|---|---|
| 不会真有人觉得这五分钟就能学会吧？建议直接申遗，毕竟已经是人类科技天花板了，遥遥领先，赢麻了。 | 串味 89% · 先捧到天花板再顺手一推，这串味藏不住了。 |
| 总的来说，该方案……具有重要意义。首先……其次……此外……希望以上内容对你有所帮助。 | AI 水军 77% · 结尾一句‘希望对你有帮助’，客服腔收不住了。 |
| 学生党看过来！免费领取内部考研资料，私信我秒发，仅限前50名，手慢无～主页置顶还有更多福利 | 硬广 91% · 三句话不离私信和主页，流量漏斗架到评论区了。 |
| 讲得真清楚，三连了，谢谢up主，辛苦了！ | 真情实感 96% · 没钩子没话术，就是真心实意的一条评论。 |

LLM 引擎的 prompt 在 [`chuanradar/llm.py`](chuanradar/llm.py)：强调「直接批评/普通玩梗不是串子」「大多数评论是真情实感」「理由必须扣住原文措辞、不评价立场、不人身攻击」，返回严格 JSON，由服务端校验和钳制分数；任何调用失败都会回退到启发式引擎。

## 配置项

全部通过环境变量或项目根目录 `.env` 配置（`.env` 已在 `.gitignore` 中）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `CHUANRADAR_HOST` | `127.0.0.1` | 监听地址。**建议保持本机回环，不要暴露到局域网/公网** |
| `CHUANRADAR_PORT` | `8765` | 监听端口 |
| `CHUANRADAR_MODE` | `auto` | `auto` / `heuristic` / `llm` |
| `CHUANRADAR_LLM_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容接口 base URL（带 `/v1`） |
| `CHUANRADAR_LLM_KEY` | 空 | 项目专用 API Key |
| `CHUANRADAR_LLM_MODEL` | `deepseek-chat` | 模型名 |
| `CHUANRADAR_LLM_TIMEOUT` | `25` | LLM 请求超时（秒） |
| `CHUANRADAR_DB` | `data/radar.db` | SQLite 路径（缓存 + 反馈） |
| `CHUANRADAR_MAX_TEXT_CHARS` | `2000` | 单条评论截断长度 |
| `CHUANRADAR_MAX_BATCH` | `40` | `/analyze` 单次上限 |

## HTTP API

服务只面向本机，接口都很简单：

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/health` | 版本、当前引擎、标签表 |
| GET | `/stats` | 缓存条目/命中、反馈总数与按标签统计 |
| POST | `/analyze` | 批量分析评论（最多 `max_batch` 条） |
| POST | `/feedback` | 记录「准/误伤」反馈（不存原文） |
| GET | `/export/feedback` | 导出反馈记录（JSON，最近 N 条） |
| GET | `/demo` | 自带演示场页面 |

```bash
curl -X POST http://127.0.0.1:8765/analyze \
  -H "Content-Type: application/json" \
  -d '{"items":[{"id":"c1","text":"不会真有人觉得这五分钟就能学会吧？建议直接申遗，遥遥领先，赢麻了。"}]}'
```

```json
{
  "ok": true,
  "count": 1,
  "cached": 0,
  "results": [
    {
      "id": "c1",
      "text_hash": "…16位哈希…",
      "label": "chuan",
      "label_name": "串味",
      "score": 89,
      "scores": {"chuan": 89, "ai": 0, "ad": 0, "sincere": 38},
      "reason": "先捧到天花板再顺手一推，这串味藏不住了。",
      "hits": ["遥遥领先", "赢麻了", "不会真有人觉得这五分钟就能学会吧", "建议直接申遗"],
      "engine": "heuristic"
    }
  ]
}
```

## 工作原理

```text
B 站评论区 DOM（老版 .reply-item / 新版 bili-comment-renderer Shadow DOM）
        │  MutationObserver + 1.8s 轮询
        ▼
extension/content.js ── 徽章 / 锐评气泡 / 反馈 / 老实人模式折叠
        │  chrome.runtime.sendMessage
        ▼
extension/background.js ── 仅访问本机 HTTP 服务
        ▼
Flask (chuanradar/app.py) ──▶ SQLite 缓存（按 文本哈希 + 引擎签名）
        │
        ├─ HeuristicEngine（离线规则，零网络）
        └─ LLMEngine（可选，OpenAI 兼容；失败自动回退）
```

**扩展适配**：`content.js` 同时识别旧版 `.reply-item` / `.sub-reply-item` 和新版 `<bili-comment-renderer>` / `<bili-comment-reply-renderer>`（包含 Shadow DOM 内部）；如果 B 站改版，通常只需要改 `collectContainers()` 和 `getTextElement()` 两个函数。徽章使用内联样式，锐评气泡挂在独立的 Shadow DOM 里，不受 B 站主题样式影响。

**缓存与反馈**：同一段文字（规范化空白后）在同一引擎下只分析一次；反馈表仅有 `comment_hash / label / score / verdict / engine / created`，没有评论原文。结果缓存中的命中词或模型理由可能包含评论片段，哈希也不保证匿名。请勿公开 `data/`、日志或反馈导出文件。内置演示场的评论都是虚构样例。

## 已知局限

- 启发式是「线索词袋」，对反讽、自嘲、很绕的阴阳话、圈内新梗一定会误判；它只是 0 成本的快速初筛。
- LLM 引擎也不客观：模型会看走眼，也会被长文、立场和语境带偏；分数和理由仅供参考，不是事实判断。
- 「串味」高度依赖视频上下文、UP 主风格和评论区氛围。目前只看单条评论文本，还没吃视频标题/简介/弹幕/回复链。
- 目前只适配 B 站（新旧两套评论区）与 Chromium 内核浏览器；微博 / 小红书 / 贴吧 / 知乎、Firefox 还没做。
- 请不要用它挂人、网暴、批量举报或给任何人贴永久标签。它是个乐子，也是提醒自己「先别急着当真」的小镜子。

## 路线图

- [ ] 接入视频上下文（标题、简介、置顶评论、回复链）提升反讽识别
- [ ] 更多站点适配器：微博 / 小红书 / 贴吧 / 知乎
- [ ] Firefox 扩展打包（MV3 兼容层）
- [ ] 本机小模型预设（Ollama / llama.cpp）与一键校准
- [ ] 把用户反馈做成可导出的评测集，定期回归对比启发式与 LLM
- [ ] 可配置阈值、按站点开关、折叠后显示被折叠评论摘要
- [ ] 基于向量检索的「典中典」相似评论召回

## 开发与测试

```powershell
# 后端：28 个单元测试（评分规则、模拟引流话术、API 校验、缓存、反馈、LLM 解析与回退、CORS 限制）
python -m unittest discover -s tests -v

# 扩展脚本语法检查
node --check extension/background.js
node --check extension/content.js
node --check extension/popup.js

# 扩展 + 演示页行为冒烟测试（jsdom）
npm install
python -m chuanradar --mode heuristic      # 另开一个终端保持运行
npm run test:js
```

`test:extension` 覆盖新旧评论区 DOM、Shadow DOM、气泡、反馈、默认隐藏真情实感 / 开关后显示、老实人模式折叠、DOM 变更与离线状态；`test:demo` 覆盖演示页的实时打分、自动展开首条锐评、折叠/展开与反馈。

目录结构：

```text
chuan-radar/
├─ chuanradar/            # Flask 服务 + 启发式/LLM 引擎 + 演示页
│  ├─ heuristics.py       # 规则、阈值、锐评模板（最好玩的地方）
│  ├─ llm.py              # OpenAI 兼容调用、prompt、JSON 校验
│  ├─ engine.py           # 引擎选择与回退
│  ├─ store.py            # SQLite 缓存与反馈
│  ├─ app.py / __main__.py
│  └─ demo.html           # http://127.0.0.1:8765/demo
├─ extension/             # Chrome / Edge MV3 扩展（零构建）
│  ├─ manifest.json
│  ├─ background.js       # 与本地雷达通信
│  ├─ content.js          # DOM 适配、徽章、气泡、折叠
│  └─ popup.html/css/js
├─ tests/                 # unittest + jsdom 冒烟测试
├─ scripts/               # 图标 / 预览图生成（可选，不影响运行）
└─ docs/preview.png
```

## 参与贡献

欢迎 PR，尤其是这些「好上手」的方向：

- 往 [`chuanradar/heuristics.py`](chuanradar/heuristics.py) 里加你观察到的真实串子/硬广/AI 腔线索，**并补一条测试**；
- 给 `tests/test_heuristics.py` 增加容易误判的边界样例（自嘲、反讽、方言、长文、纯表情等）；
- 提交新的站点 DOM 适配（`extension/content.js`）；
- 把「你觉得雷达判错的一条真实评论（打码后）」提成 issue，标注你认为的正确标签与理由。

小改动直接开 PR；大改动先开 issue 聊一下。提交前请跑一遍上面的后端测试与扩展检查。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## License

[MIT](LICENSE) © 2026 ChuanRadar contributors

本项目与哔哩哔哩（bilibili）官方无关。评论内容版权归原作者所有，使用远程模型前，请确认你可以向该服务发送所分析的文本。
