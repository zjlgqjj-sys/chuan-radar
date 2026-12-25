"""Render docs/preview.png — a static preview of the demo board.

Requires Pillow (dev-only; the service itself does not depend on it):
    python scripts/make_preview.py

The scores and 锐评 come from the real HeuristicEngine, so the preview always
matches the current rules.  It is a design mock, not a browser screenshot.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chuanradar.heuristics import HeuristicEngine  # noqa: E402

W, H = 1280, 1500
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype(r"C:\Windows\Fonts\simhei.ttf", size)


COLORS = {
    "bg": (11, 14, 20),
    "panel": (17, 21, 30),
    "panel2": (20, 24, 33),
    "detail": (15, 19, 27),
    "line": (37, 44, 59),
    "text": (232, 237, 245),
    "body": (225, 232, 242),
    "muted": (139, 149, 167),
    "dim": (111, 123, 143),
    "pink": (251, 114, 153),
    "green": (61, 220, 151),
    "amber": (255, 176, 32),
    "red": (255, 92, 92),
    "purple": (167, 139, 250),
    "blue": (56, 189, 248),
}

LABEL_STYLE = {
    "chuan": {"fg": (255, 199, 102), "bg": (255, 176, 32, 26), "border": (255, 176, 32, 110), "short": "串味"},
    "ai": {"fg": (196, 181, 255), "bg": (167, 139, 250, 30), "border": (167, 139, 250, 110), "short": "AI 水军"},
    "ad": {"fg": (255, 143, 143), "bg": (255, 92, 92, 28), "border": (255, 92, 92, 110), "short": "硬广"},
    "sincere": {"fg": (127, 230, 182), "bg": (61, 220, 151, 22), "border": (61, 220, 151, 80), "short": "真情实感"},
}

COMMENTS = [
    {
        "user": "气泡汽水", "initial": "汽", "level": "LV6", "meta": "2小时前 · 虚构示例", "likes": "1.2万",
        "c": (251, 114, 153),
        "text": "不会真有人觉得这五分钟就能学会吧？建议直接申遗，毕竟已经是人类科技天花板了，遥遥领先，赢麻了。",
    },
    {
        "user": "公交小助手", "initial": "公", "level": "LV4", "meta": "1小时前 · 虚构示例", "likes": "268",
        "c": (167, 139, 250),
        "text": "总的来说，该方案在城市出行与公共服务方面具有重要意义。首先，它能够有效缩短候车时间；其次，新增的夜班车进一步提升了出行的便利性；此外，该策略为公交线路的优化提供了新的思路。希望以上内容对你有所帮助。",
    },
    {
        "user": "考研资料墙", "initial": "考", "level": "LV3", "meta": "3小时前 · 虚构示例", "likes": "45",
        "c": (255, 92, 92),
        "text": "学生党看过来！免费领取内部考研资料，私信我秒发，仅限前50名，手慢无～主页置顶还有更多福利",
    },
    {
        "user": "今天也要早睡", "initial": "早", "level": "LV5", "meta": "5小时前 · 虚构示例", "likes": "892",
        "c": (61, 220, 151),
        "text": "讲得真清楚，三连了，谢谢up主，辛苦了！",
    },
]


def rgba(color, alpha=255):
    return (color[0], color[1], color[2], alpha)


def wrap(draw, text, fnt, max_width):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=fnt) > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def pill(draw, x, y, text, fnt, fg, bg, border, *, dot=False, height=26, pad_x=10):
    tw = draw.textlength(text, font=fnt)
    dot_w = 12 if dot else 0
    w = int(tw + pad_x * 2 + dot_w)
    draw.rounded_rectangle([x, y, x + w, y + height], radius=height // 2, fill=bg, outline=border, width=1)
    if dot:
        cy = y + height / 2
        draw.ellipse([x + pad_x - 1, cy - 3, x + pad_x + 5, cy + 3], fill=fg)
    draw.text((x + pad_x + dot_w, y + (height - fnt.size) / 2 - 2), text, font=fnt, fill=fg)
    return w


def main():
    engine = HeuristicEngine()
    img = Image.new("RGB", (W, H), COLORS["bg"])

    # soft colour glows
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-280, -340, 820, 430], fill=(251, 114, 153, 46))
    gd.ellipse([760, -300, 1500, 420], fill=(56, 189, 248, 38))
    gd.ellipse([340, 900, 980, 1600], fill=(61, 220, 151, 20))
    glow = glow.filter(ImageFilter.GaussianBlur(170))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    f_name = font(31, True)
    f_sub = font(13)
    f_pill = font(14)
    f_eyebrow = font(16, True)
    f_title = font(58, True)
    f_tag = font(20)
    f_notice = font(15)
    f_board_title = font(22, True)
    f_board_sub = font(13)
    f_user = font(20, True)
    f_level = font(11, True)
    f_meta = font(13)
    f_body = font(20)
    f_badge = font(14, True)
    f_small = font(13)
    f_detail_title = font(12, True)
    f_reason = font(18, True)
    f_chip = font(13, True)
    f_btn = font(13, True)
    f_footer = font(13)

    # ---------------- header ----------------
    lx, ly, ls = 140, 56, 56
    draw.rounded_rectangle([lx, ly, lx + ls, ly + ls], radius=16, fill=(16, 22, 36), outline=(47, 62, 88), width=2)
    for rr, aa in ((21, 150), (13, 210), (5, 255)):
        cx, cy = lx + ls / 2, ly + ls / 2 + 1
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(61, 220, 151, aa), width=2)
    draw.ellipse([lx + 39, ly + 10, lx + 46, ly + 17], fill=COLORS["amber"])
    name_x = lx + ls + 18
    draw.text((name_x, ly + 2), "串子", font=f_name, fill=COLORS["text"])
    draw.text((name_x + draw.textlength("串子", font=f_name), ly + 2), "雷达", font=f_name, fill=COLORS["pink"])
    draw.text((lx + ls + 19, ly + 41), "C H U A N R A D A R   ·   L O C A L   F I R S T", font=f_sub, fill=COLORS["muted"])

    status = "本地启发式引擎 · 离线可跑 · 在线"
    sw = int(draw.textlength(status, font=f_pill) + 38)
    sx, sy = W - 140 - sw, 68
    draw.rounded_rectangle([sx, sy, sx + sw, sy + 34], radius=17, fill=(20, 24, 33, 230), outline=COLORS["line"], width=1)
    draw.ellipse([sx + 14, sy + 13, sx + 21, sy + 20], fill=COLORS["green"])
    draw.text((sx + 28, sy + 7), status, font=f_pill, fill=(185, 195, 211))

    # ---------------- hero ----------------
    draw.text((140, 156), "只有串子才懂串子", font=f_eyebrow, fill=COLORS["green"])
    draw.text((138, 184), "给评论区装一台", font=f_title, fill=COLORS["text"])
    draw.text((138, 252), "串味雷达。", font=f_title, fill=COLORS["pink"])
    draw.text((140, 340), "每条评论一枚小徽章：串味 89% · AI 水军 77% · 硬广 91% · 真情实感 96%。点开还能看锐评理由。", font=f_tag, fill=(170, 180, 196))

    # ---------------- notice ----------------
    ny = 392
    draw.rounded_rectangle([140, ny, 1140, ny + 46], radius=12, fill=(56, 189, 248, 16), outline=(56, 189, 248, 48), width=1)
    draw.text((160, ny + 11), "离线演示场 · 以下评论为虚构样例，由本机引擎实时打分    |    启用远程模型会发送评论文本    |    娱乐向，别拿它当判案证据", font=f_notice, fill=(159, 179, 200))

    # ---------------- board ----------------
    bx, by, bw, bh = 140, 458, 1000, 842
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=24, fill=COLORS["panel"], outline=COLORS["line"], width=1)
    draw.rounded_rectangle([bx, by, bx + bw, by + 54], radius=24, fill=COLORS["panel2"])
    draw.rectangle([bx + 1, by + 30, bx + bw - 1, by + 54], fill=COLORS["panel2"])
    draw.line([bx, by + 54, bx + bw, by + 54], fill=COLORS["line"], width=1)
    draw.ellipse([bx + 24, by + 22, bx + 32, by + 30], fill=COLORS["pink"])
    draw.text((bx + 42, by + 15), "评论区", font=f_board_title, fill=COLORS["text"])
    draw.text((bx + 122, by + 22), "· 串子雷达已上线", font=f_small, fill=COLORS["dim"])
    # tabs
    draw.rounded_rectangle([bx + bw - 142, by + 14, bx + bw - 88, by + 42], radius=9, fill=(35, 43, 61))
    draw.text((bx + bw - 130, by + 20), "最热", font=f_small, fill=(240, 244, 251))
    draw.text((bx + bw - 72, by + 20), "最新", font=f_small, fill=COLORS["muted"])
    draw.text((bx + 24, by + 64), "共 4 条演示评论", font=f_board_sub, fill=COLORS["dim"])
    right_sub = "徽章由本机规则引擎实时生成 · 仅作风格参考"
    draw.text((bx + bw - 24 - draw.textlength(right_sub, font=f_board_sub), by + 64), right_sub, font=f_board_sub, fill=COLORS["dim"])

    cursor_y = by + 92
    x_avatar = bx + 24
    x_content = bx + 86
    x_right = bx + bw - 36
    content_w = x_right - x_content

    for idx, c in enumerate(COMMENTS):
        res = engine.analyze(c["text"])
        comment_top = cursor_y + 12

        # avatar
        draw.ellipse([x_avatar, comment_top, x_avatar + 44, comment_top + 44], fill=c["c"])
        init_font = font(20, True)
        tw = draw.textlength(c["initial"], font=init_font)
        draw.text((x_avatar + 22 - tw / 2, comment_top + 8), c["initial"], font=init_font, fill=(13, 17, 25))

        # head
        uname = c["user"]
        draw.text((x_content, comment_top - 1), uname, font=f_user, fill=(240, 244, 251))
        ux = x_content + draw.textlength(uname, font=f_user) + 8
        lw = int(draw.textlength(c["level"], font=f_level) + 12)
        draw.rounded_rectangle([ux, comment_top + 5, ux + lw, comment_top + 23], radius=4, fill=(251, 114, 153, 35), outline=(251, 114, 153, 85), width=1)
        draw.text((ux + 6, comment_top + 6), c["level"], font=f_level, fill=(255, 166, 192))
        draw.text((ux + lw + 8, comment_top + 5), c["meta"], font=f_meta, fill=COLORS["dim"])

        # body
        lines = wrap(draw, c["text"], f_body, content_w - 150)
        ty = comment_top + 34
        for i, line in enumerate(lines):
            draw.text((x_content, ty + i * 32), line, font=f_body, fill=COLORS["body"])
        last_y = ty + (len(lines) - 1) * 32
        last_w = draw.textlength(lines[-1], font=f_body)
        style = LABEL_STYLE[res["label"]]
        label_text = f'{res["label_name"]} {res["score"]}%'
        badge_w = int(draw.textlength(label_text, font=f_badge) + 32)
        badge_x = x_content + last_w + 10
        badge_y = last_y + 1
        if badge_x + badge_w > x_right:
            badge_x = x_content
            badge_y = last_y + 36
        pill(draw, badge_x, badge_y, label_text, f_badge, style["fg"], style["bg"], style["border"], dot=True, height=28, pad_x=11)

        # foot row
        foot_y = badge_y + 34
        draw.text((x_content, foot_y), f'点赞 {c["likes"]}     回复     分享', font=f_meta, fill=COLORS["dim"])

        # expanded detail for first comment
        bottom_y = foot_y + 28
        if idx == 0:
            det_x, det_y, det_w, det_h = x_content, bottom_y + 2, content_w, 148
            draw.rounded_rectangle([det_x, det_y, det_x + det_w, det_y + det_h], radius=14, fill=COLORS["detail"], outline=(41, 50, 70), width=1)
            draw.text((det_x + 16, det_y + 12), "雷 达 锐 评", font=f_detail_title, fill=(127, 141, 163))
            eng_text = "engine: heuristic"
            draw.text((det_x + det_w - 16 - draw.textlength(eng_text, font=f_small), det_y + 11), eng_text, font=f_small, fill=(120, 134, 155))
            draw.text((det_x + 16, det_y + 34), f'“{res["reason"]}”', font=f_reason, fill=(243, 246, 251))
            # chips
            cx = det_x + 16
            for key, short in (("chuan", "串味"), ("ai", "AI 水军"), ("ad", "硬广"), ("sincere", "真情实感")):
                val = res["scores"][key]
                hot = key == res["label"]
                fg = (255, 255, 255) if hot else (154, 167, 186)
                bg = (38, 49, 70) if hot else (20, 25, 34)
                border = (91, 108, 140) if hot else (42, 51, 69)
                cw = pill(draw, cx, det_y + 68, f"{short} {val}", f_chip, fg, bg, border, height=24, pad_x=9)
                cx += cw + 7
            # feedback row
            draw.text((det_x + 16, det_y + 112), "雷达准不准？", font=f_small, fill=(127, 141, 163))
            pill(draw, det_x + 108, det_y + 106, "准，给它加鸡腿", f_btn, (215, 224, 238), (32, 40, 56), (52, 65, 88), height=28, pad_x=10)
            pill(draw, det_x + 252, det_y + 106, "离谱，误伤了", f_btn, (215, 224, 238), (32, 40, 56), (52, 65, 88), height=28, pad_x=10)
            bottom_y = det_y + det_h + 6

        # separator
        cursor_y = bottom_y + 4
        if idx < len(COMMENTS) - 1:
            draw.line([x_content, cursor_y, x_right, cursor_y], fill=(37, 44, 59, 190), width=1)
            cursor_y += 1

    # ---------------- footer ----------------
    fy = by + bh + 24
    draw.text((140, fy), "串子雷达 ChuanRadar v0.1.0  ·  MIT License  ·  默认离线分析", font=f_footer, fill=(104, 117, 138))
    note = "UI 预览示意图 · 实际以浏览器演示页为准"
    draw.text((W - 140 - draw.textlength(note, font=f_footer), fy), note, font=f_footer, fill=(104, 117, 138))

    out = ROOT / "docs" / "preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, optimize=True)
    print("wrote", out, f"({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
