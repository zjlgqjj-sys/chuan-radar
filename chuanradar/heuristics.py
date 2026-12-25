"""Offline heuristic scorer for Chinese comment-section vibes.

This is intentionally transparent and a little playful: carefully chosen cue
phrases add evidence, saturating exponential curves turn evidence into 0–100
confidence-like scores, and a short "锐评" explains the strongest cue.

These rules are a baseline, not a scientific classifier.  Treat the output as
entertainment and a second opinion; the optional LLM engine reads context much
better than a bag of cues ever could.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable

LABELS: dict[str, str] = {
    "chuan": "串味",
    "ai": "AI 水军",
    "ad": "硬广",
    "sincere": "真情实感",
}

THRESHOLDS = {"chuan": 34, "ai": 45, "ad": 38}


@dataclass(frozen=True)
class Cue:
    regex: re.Pattern[str]
    weight: float
    tag: str
    max_count: int = 1

    def find(self, text: str) -> list[str]:
        if self.max_count <= 0:
            return []
        return [m.group(0) for m in self.regex.finditer(text)][: self.max_count]


def _cue(pattern: str, weight: float, tag: str, max_count: int = 1, flags: int = 0) -> Cue:
    return Cue(re.compile(pattern, flags), weight, tag, max_count)


# ---------------------------------------------------------------------------
# 硬广：引流、卖课、返利、链接、联系方式
# ---------------------------------------------------------------------------
AD_CUES: list[Cue] = [
    _cue(r"(私信|私我|私聊|戳我|dd我|滴滴我|加我|找我)", 0.9, "contact"),
    # "私你了" 单独出现时证据还不够强（可能只是正常回复），权重压在阈值以下；
    # 与"评论区扣 999"等引流话术叠加时才会被判成硬广。
    _cue(r"(私你了|私你啦?|已私|私发给你了?|发你(?:了|啦)|已发给你)", 0.6, "contact"),
    _cue(r"(点我头像|看我主页|主页置顶|评论区置顶|置顶评论|看简介|简介里有|看橱窗|我的橱窗)", 0.8, "contact"),
    _cue(r"(加个?[微薇vV]|加群|进群|[qQ]{2}群|扣扣群|vx|wx|v信|威信|绿泡泡)", 0.9, "contact", flags=re.I),
    # 评论区"扣 1 / 发 999 / 回复关键词"式引流漏斗
    _cue(r"(评论区|评论|弹幕|公屏|后台).{0,8}(?:发送?|扣|打|回|留言|回复).{0,6}(?:\d{1,6}|[A-Za-z]{2,8}|关键词|暗号|数字|字母)", 0.9, "leadgen"),
    _cue(r"(认准(?:本)?(?:up|UP|up主|UP主)|认准这个号|仿冒必究)", 0.45, "contact", flags=re.I),
    _cue(r"https?://\S+|www\.[a-z0-9-]+\.[a-z]{2,}", 0.6, "link", flags=re.I),
    _cue(r"(?<!\d)1[3-9]\d{9}(?!\d)", 0.8, "link"),
    _cue(r"(免费领取|免费送|免费资料|免费课程|领取资料|领取课程|资料包|资源包|内部资料|内部渠道|干货资料)", 0.6, "bait", max_count=2),
    _cue(r"(分享给大家|分享给各位|无偿分享|免费分享|自取|直接分享|发给大家|安排上|需要的(?:自己|直接)(?:领|拿|取))", 0.45, "bait"),
    _cue(r"(考研|考公|四六级|雅思|托福|论文|考编).{0,8}(资料|课程|网课|真题|笔记|模板)", 0.5, "bait"),
    _cue(r"(日入|月入过万|月入|日赚|月赚|躺赚|睡后收入|副业|兼职|零成本|零门槛|暴利|稳赚|包教包会|日结|佣金|返利|薅羊毛|提现)", 0.7, "money", max_count=2),
    _cue(r"(训练营|陪跑|带教|手把手|一对一|导师带|收徒|变现|引流|起号|涨粉|账号运营)", 0.45, "course"),
    _cue(r"(优惠券|领券|下单|拍下|链接|店铺|带货|同款|亲测|平价替代|好物推荐|拼多多|淘宝|京东|拼团|秒杀)", 0.35, "sales", max_count=3),
    _cue(r"(学生党|宝妈|上班族|考研党|考公人|需要的小伙伴|有需要的(?:小伙伴|朋友|同学))", 0.25, "audience"),
    _cue(r"(仅限|限额|名额有限|限时|手慢无|先到先得|赶紧冲|冲冲冲|最后\d+个|前\d+名|手快有)", 0.55, "urgency", max_count=2),
]

# ---------------------------------------------------------------------------
# AI 水军：模板化结构、客服收尾、过度工整、没有活人味
# ---------------------------------------------------------------------------
AI_CUES: list[Cue] = [
    _cue(r"(总的来说|综上所述|总而言之|综上|不难看出|不难发现|值得注意的是|需要指出的是|不可否认|显而易见|由此可见|由此可以看出)", 0.55, "formula", max_count=2),
    _cue(r"(首先|其次|再次|最后|一方面|另一方面|此外|另外|与此同时|不仅如此|更重要的是)", 0.3, "enum", max_count=3),
    _cue(r"(希望(这个|上述|以上|本)?(回答|解释|内容|信息|分享|分析)?(能够|能)?对你有所?帮助|希望(这|以上)(些)?(内容|信息|回答)?对你有所帮助|如果你还有(任何)?(其他)?(问题|疑问)|欢迎随时(提问|交流|告诉我))", 0.95, "helpful"),
    _cue(r"(作为一个?(AI|人工智能|大语言模型|语言模型|助手)|我无法提供|我无法确定|我并不能)", 0.9, "selfref", flags=re.I),
    _cue(r"(不仅.{0,18}而且|既能.{0,15}又能|既.{0,12}又|在.{0,12}方面|具有重要意义|发挥着?重要作用|提供.{0,6}(有力)?支撑|提供了?新(?:的)?思路|进一步提升|从而|进而|因此)", 0.16, "formal", max_count=4),
    _cue(r"(第一[、，,：:]|第二[、，,：:]|第三[、，,：:]|其一[、，,：:]|其二[、，,：:])", 0.4, "ordinal", max_count=2),
    _cue(r"(\*\*[^*]+\*\*|^#{1,4}\s|^\s*(?:[-*•]|\d+[.、)])\s+)", 0.35, "markdown", flags=re.M),
]

# 活人味：出现这些词会降低 AI 嫌疑
AI_HUMAN_SLANG = re.compile(
    r"(典中典|太典了|典完了|孝死|大孝子|急了|急眼|破防|绷不住|难绷|蚌埠住了|笑死|"
    r"赢麻了|麻了|卧槽|我靠|哥们|兄弟|老哥|up主|UP主|这波|属于是|逆天|离谱|"
    r"有点东西|整活|遥遥领先|味太冲|就这|啊这|好家伙|无语|233|hhh|哈哈哈|xswl|yyds|awsl|栓Q)"
)

SINCERE_CUES = re.compile(
    r"(谢谢|感谢|辛苦了|加油|支持|喜欢|好听|学到了|三连|收藏了|受益匪浅|讲得(真|太)?(好|清楚|明白)|"
    r"很有帮助|太强了|牛|厉害|致敬|辛苦了)"
)

# ---------------------------------------------------------------------------
# 串味：反讽、反串、捧杀、高级黑、抽象味
# ---------------------------------------------------------------------------
CHUAN_CUES: list[Cue] = [
    _cue(
        r"(典中典|太典了|典完了|典得不行|孝死|太孝了|大孝子|真孝顺|急眼了?|破防了?|"
        r"绷不住了?|难绷|蚌埠住了?|乐死了?|笑不活了|赢麻了|麻了|遥遥领先|属于是|"
        r"味(?:儿)?太(?:冲|正|对了)|科技与狠活|狠活)",
        0.65,
        "slang",
        max_count=2,
    ),
    _cue(r"(不会(真|是)?有人.{0,14}(?:吧|不会吧)|不会吧不会吧)", 0.75, "sarcasm"),
    _cue(r"(建议.{0,14}(?:直接|起步|申遗|入典|院士|颁个奖)|建议申遗|建议入典)", 0.75, "sarcasm"),
    _cue(r"(啊对对对|你说(?:得|的)(?:都对|对)|那确实|那可(?:太|真)|可太.{1,10}了|不愧是.{1,12}|"
         r"真是.{1,8}(?:呢|啊|了)|好一个.{1,12}|格局(?:小|大)了|懂得都懂|dddd|我不好说|"
         r"只能说.{0,10}|但凡.{0,16}(?:也|都|就)|好活当赏)", 0.7, "sarcasm", max_count=2),
    _cue(r"(建议申遗|建议入典|建议进教科书|建议直接院士|诺贝尔(?:奖)?(?:级别|起步)|"
         r"人类(?:科技)?天花板|国产之光|业界良心|人类灯塔|神中神|神作|圣经|巅峰之作|"
         r"封神|屠榜|世界第一|天下第一)", 0.55, "overpraise", max_count=2),
    _cue(r"(?:太|真是|真的|非常|特别|相当|十分)(?:厉害|优秀|专业|高级|有实力|用心|良心|贴心|正能量|有格局|有深度|有水平)(?:了|啊|呢|呀)?", 0.35, "praise"),
    _cue(r"(?:呵呵|[🙂🙃😅🤗🤡👏🙏])", 0.35, "emoji"),
    _cue(r"(赢|感恩|不敢想|不敢评|不敢当|好日子还在后头|大的要来了|这盛世)", 0.45, "meme", max_count=2),
    _cue(r"(虽然.{0,24}(?:但是|可|却)|表面.{0,16}(?:实际|背后)|看似.{0,16}(?:实则|其实)|嘴上.{0,16}(?:身体|实际|心里))", 0.35, "contrast"),
    _cue(r"(难怪|怪不得|原来是|就这|不过如此|笑掉大牙|贻笑大方|真是笑死人)", 0.4, "deride"),
]

# 正常用户求链接/求资源时也会出现"链接、同款、资料"，别把提问当硬广
AD_ASKING = re.compile(r"(求|蹲|有没有|给个|发个|要个|来个).{0,6}(链接|同款|店铺|优惠券|资料|资源)")


def _saturate(raw: float, scale: float) -> int:
    raw = max(0.0, raw)
    return int(round(100.0 * (1.0 - math.exp(-raw / scale))))


def _collect(text: str, cues: Iterable[Cue]) -> tuple[float, set[str], list[str]]:
    raw = 0.0
    tags: set[str] = set()
    hits: list[str] = []
    for cue in cues:
        found = cue.find(text)
        if not found:
            continue
        raw += cue.weight * len(found)
        tags.add(cue.tag)
        for item in found:
            item = item.strip()
            if item and len(item) <= 18 and item not in hits:
                hits.append(item)
    return raw, tags, hits


def _dedupe(hits: list[str], limit: int = 4) -> list[str]:
    out: list[str] = []
    for h in hits:
        if h not in out:
            out.append(h)
    return out[:limit]


def _reason_for(label: str, tags: set[str], text: str) -> str:
    if label == "chuan":
        if "sarcasm" in tags and "overpraise" in tags:
            return "先捧到天花板再顺手一推，这串味藏不住了。"
        if "sarcasm" in tags:
            return "嘴上说得客气，句句都留着钩子。"
        if "slang" in tags and "overpraise" in tags:
            return "典孝赢麻配天花板，属于是串子本串。"
        if "slang" in tags:
            return "典孝赢麻全齐活，串味顺着网线飘过来了。"
        if "overpraise" in tags:
            return "夸得比谁都用力，很难不怀疑在反串。"
        if "emoji" in tags:
            return "这个表情一出来，味道就不太对了。"
        return "话里有话，先别急着当真，让子弹飞一会儿。"
    if label == "ai":
        if "helpful" in tags:
            return "结尾一句‘希望对你有帮助’，客服腔收不住了。"
        if "formula" in tags and "enum" in tags:
            return "首先其次总的来，PPT 味比人味还重。"
        if "formula" in tags or "ordinal" in tags:
            return "一开口就是标准申论模板，工整得不像来冲浪的。"
        if "enum" in tags:
            return "条理太齐全了，像在交作业不像在评论。"
        if "markdown" in tags:
            return "分点加粗一应俱全，AI 写周报的味儿出来了。"
        if "long" in tags:
            return "又长又周到、没一点活人味，先按 AI 味处理。"
        return "工整得不像来评论区冲浪的，先按 AI 味处理。"
    if label == "ad":
        if "leadgen" in tags:
            return "评论区扣数字领福利，标准引流漏斗，就差把二维码贴脸上了。"
        if "contact" in tags:
            return "三句话不离私信和主页，流量漏斗架到评论区了。"
        if "money" in tags:
            return "副业、日入齐活，镰刀已经挥到屏幕前了。"
        if "urgency" in tags:
            return "名额有限手慢无，催单话术都搬来了。"
        if "bait" in tags:
            return "免费资料当鱼饵，下一步大概就是定金。"
        if "sales" in tags or "link" in tags:
            return "链接一挂、同款一标，带货味盖不住。"
        return "十句有八句在指路，硬广味比诚意重。"
    # sincere
    if "sincere" in tags:
        return "没钩子没话术，就是真心实意的一条评论。"
    if len(re.sub(r"\s+", "", text)) <= 12:
        return "短、直、不做作，像真人随手留的。"
    return "没闻出话术和阴阳味，先当老实人处理。"


class HeuristicEngine:
    """Dependency-free rule engine usable completely offline."""

    name = "heuristic"
    # Bump when the cue set or scoring changes so SQLite caches from older
    # rules are never silently reused.
    signature = "heuristic:v2"

    def analyze(self, text: str) -> dict:
        text = text.strip()
        compact = re.sub(r"\s+", "", text)
        length = len(compact)

        # --- 硬广 ---
        ad_raw, ad_tags, ad_hits = _collect(text, AD_CUES)
        if AD_ASKING.search(text):
            ad_raw -= 0.6
        ad_score = _saturate(ad_raw, 1.7)

        # --- AI 水军 ---
        ai_raw, ai_tags, ai_hits = _collect(text, AI_CUES)
        if length >= 80:
            ai_raw += 0.3
            ai_tags.add("long")
        if length >= 160:
            ai_raw += 0.3
            ai_tags.add("long")
        if length >= 260:
            ai_raw += 0.25
            ai_tags.add("long")
        if length >= 60 and len(re.findall(r"。(?!$)", text)) >= 2 and "！" not in text and "!" not in text:
            ai_raw += 0.15
            ai_tags.add("punct")
        slang_hits = AI_HUMAN_SLANG.findall(text)
        if slang_hits:
            ai_raw -= 0.18 * min(len(slang_hits), 4)
        if SINCERE_CUES.search(text):
            ai_raw -= 0.2
        ai_score = _saturate(ai_raw, 2.4)

        # --- 串味 ---
        chuan_raw, chuan_tags, chuan_hits = _collect(text, CHUAN_CUES)
        if SINCERE_CUES.search(text):
            chuan_raw -= 0.25 * min(len(SINCERE_CUES.findall(text)), 2)
        chuan_score = _saturate(chuan_raw, 1.7)

        scores = {
            "chuan": chuan_score,
            "ai": ai_score,
            "ad": ad_score,
        }
        # Sincere is the residual class: high when no bad cue fires.
        worst = max(chuan_score, ai_score, ad_score)
        scores["sincere"] = max(35, 96 - int(round(worst * 0.65)))

        eligible = {k: v for k, v in scores.items() if k in THRESHOLDS and v >= THRESHOLDS[k]}
        if eligible:
            label = max(eligible, key=lambda k: eligible[k])
        else:
            label = "sincere"

        tags_by_label = {
            "chuan": chuan_tags,
            "ai": ai_tags,
            "ad": ad_tags,
            "sincere": set(),
        }
        if SINCERE_CUES.search(text):
            tags_by_label["sincere"].add("sincere")
        hits_by_label = {
            "chuan": chuan_hits,
            "ai": ai_hits,
            "ad": ad_hits,
            "sincere": [],
        }
        return {
            "label": label,
            "label_name": LABELS[label],
            "score": int(scores[label]),
            "scores": scores,
            "reason": _reason_for(label, tags_by_label[label], text),
            "hits": _dedupe(hits_by_label[label]),
            "engine": "heuristic",
        }


__all__ = ["LABELS", "THRESHOLDS", "HeuristicEngine"]
