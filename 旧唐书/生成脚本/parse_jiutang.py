# -*- coding: utf-8 -*-
"""《旧唐书》底本解析器：殆知阁 史藏/正史/旧唐书.txt → vols.json

底本结构（与魏书/北齐书都不相同，须专门处理）：
  1. 开头 214 行「卷X<上下中> 部类第N<上下中>」为总目，无篇名。
  2. 正文卷首为「部类第N<上下中> [篇名]」，不含「卷」字。
  3. 底本无卷末校勘记、无方括号编号。
  4. 本纪、志有篇名（高祖／礼仪一），列传一律只有序号。
  5. 论赞（史臣曰 151 处全在段首；论曰 14、赞曰 12 处夹在段中）须切出独立段，
     否则黑体标目不生效。

输出字段（与 build_quanben.py 一致）：
  no      段序号 1..214（= 册内排序键，非卷号）
  juanstr 卷N<上下中>
  bu      部类第N<上下中>
  title   部类第N<上下中>[　篇名]
  short   书口／目录用短名：本紀一／志五／列傳一百五十
  paras   正文段落
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "C:/git/daizhigev20/史藏/正史/旧唐书.txt"

CN = "〇零一二三四五六七八九十百"
# 目录部类名须显式列举：`\S+第?` 贪婪会把「本纪第十一」吃成「本纪第」+「一」
TOC_RE = re.compile(r"^卷([%s]+)([上下中]?)\s+(本纪|志|列传|列伟|列传卷)第?([%s]+)([上下中]?)$"
                    % (CN, CN))
HEAD_RE = re.compile(r"^(本纪|志|列传|列伟|列传卷)第?([%s]+)([上下中]?)[　 ]*(.*)$" % CN)
LUN_KW = r"史臣曰|论曰|赞曰"
LUN_SPLIT = re.compile(r"(?=%s)" % LUN_KW)

# 底本篇名错字 → 正字（仅改解析产物，底本留档不动）
CLS_FIX = {"列伟": "列传", "列传卷": "列传"}
# 底本篇名缺失，据史文补（本纪第十五＝宪宗下，底本夺题）
TITLE_FILL = {"本纪第十五": "宪宗下"}


def cn2int(s):
    d = {c: i for i, c in enumerate("〇一二三四五六七八九")}
    d["零"] = 0
    if not s:
        return 0
    if s == "十":
        return 10
    if "百" in s:
        a, _, b = s.partition("百")
        h = (d.get(a, 0) if a else 1) * 100
        return h + (cn2int(b) if b else 0)
    if "十" in s:
        a, _, b = s.partition("十")
        t = (d.get(a, 1) if a else 1) * 10
        return t + (d.get(b, 0) if b else 0)
    return d.get(s, 0)


def int2cn(n):
    """阿拉伯 → 中文（无「第」，用于书口短名）。"""
    d = "〇一二三四五六七八九"
    if n < 10:
        return d[n]
    if n < 20:
        return "十" + (d[n % 10] if n % 10 else "")
    if n < 100:
        return d[n // 10] + "十" + (d[n % 10] if n % 10 else "")
    if n < 1000:
        s = d[n // 100] + "百"
        r = n % 100
        if r == 0:
            return s
        if r < 10:
            return s + "〇" + d[r]
        return s + int2cn(r)
    return str(n)


def parse():
    lines = open(SRC, encoding="utf-8").read().split("\n")

    # ---- 总目 ----
    toc, last = [], -1
    for i, l in enumerate(lines):
        m = TOC_RE.match(l.strip())
        if m:
            toc.append(m.groups())
            last = i
        elif toc and i > last + 1:
            break

    # ---- 正文卷首 ----
    heads = []
    for i in range(last + 1, len(lines)):
        t = lines[i].strip()
        if not t or len(t) > 60:
            continue
        m = HEAD_RE.match(t)
        if m:
            heads.append((i, m.group(1), m.group(2), m.group(3), m.group(4).strip()))
    assert len(heads) == len(toc), "目录 %d 条 vs 正文 %d 段" % (len(toc), len(heads))

    vols = []
    for k, (i, cls, seq, sub, name) in enumerate(heads):
        juan, jsub, tcls, tseq, tsub = toc[k]
        # 目录与正文序号须严格一致，不一致即结构异常，直接报错
        if (cn2int(seq), sub) != (cn2int(tseq), tsub):
            raise SystemExit("第 %d 段序号不符：目录 第%s%s / 正文 第%s%s"
                             % (k + 1, tseq, tsub, seq, sub))
        # 目录侧也有笔误（卷九十六作「列伟」、卷一百六十作「列传卷第」），一并归正
        tcls = CLS_FIX.get(tcls.rstrip("第"), tcls.rstrip("第"))
        cls = CLS_FIX.get(cls, cls)
        if cls != tcls:
            raise SystemExit("第 %d 段部类不符：目录 %s / 正文 %s" % (k + 1, tcls, cls))

        nxt = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        raw = lines[i + 1:nxt]
        # 段：以全角空格缩进起行的为正文段；其余（空行、附录行）丢弃
        paras = []
        for l in raw:
            t = l.strip()
            if not t:
                continue
            paras.append(t)
        # 底本 2 处用「###」（卷187 一处前带杂字 b）作段分隔，切开并清掉杂字
        fixed = []
        for p in paras:
            for seg in re.split(r"b?#{2,}", p):
                seg = seg.strip()
                if seg:
                    fixed.append(seg)
        paras = fixed
        # 论赞切段：论曰／赞曰 夹在段中时单独成段
        cut = []
        for p in paras:
            idx = [m.start() for m in LUN_SPLIT.finditer(p)]
            if len(idx) <= 1:
                cut.append(p)
                continue
            for a, b in zip(idx, idx[1:] + [len(p)]):
                cut.append(p[a:b].strip())
        paras = [p for p in cut if p]

        # 底本两处「●」标记行须特别处理（底本原貌留档，仅改解析产物）：
        #   ① 卷十五「●宪宗下」＝卷题分卷标记，篇题已由 TITLE_FILL 补足，此行删重复；
        #   ② 卷二百下「●附 录」以下为明嘉靖重刻旧唐书序、重刊唐书序、重刻旧唐书序三篇，
        #      系明人序跋，非刘昫史文，正文不收（字数另计，见校勘表与交付说明）。
        cleaned = []
        for p in paras:
            if p.startswith("●宪宗下"):
                continue
            if p.startswith("●附"):
                break
            cleaned.append(p)
        paras = cleaned

        nb = cls + "第" + seq + sub
        title = nb + ("　" + name if name else "")
        title_fix = TITLE_FILL.get(nb)
        if title_fix and not name:
            title = nb + "　" + title_fix
        short = cls + int2cn(cn2int(seq))       # 书口短名，不带「第」与上下
        vols.append({
            "no": k + 1,
            "juanstr": "卷" + juan + jsub,
            "bu": nb,
            "title": title,
            "short": short,
            "paras": paras,
        })
    return vols


def main():
    vols = parse()
    json.dump(vols, open(os.path.join(HERE, "vols.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    han = re.compile(r"[\u4e00-\u9fff]")
    tot = sum(len(han.findall("".join(v["paras"]))) for v in vols)
    print("段数", len(vols), "首", vols[0]["juanstr"], vols[0]["title"],
          "末", vols[-1]["juanstr"], vols[-1]["title"])
    print("正文汉字", tot)
    print("空段卷", [(v["no"], v["juanstr"]) for v in vols if not v["paras"]])
    mx = max(len(v["short"]) for v in vols)
    print("短名最长", mx, [v["short"] for v in vols if len(v["short"]) == mx][:3])
    jw = max(len(v["juanstr"]) for v in vols)
    print("卷str最长", jw, [v["juanstr"] for v in vols if len(v["juanstr"]) == jw][:3])
    # 论赞切段检查
    lun = sum(1 for v in vols for p in v["paras"] if re.match(r"^(%s)" % LUN_KW, p))
    print("论赞独立段", lun)


if __name__ == "__main__":
    main()
