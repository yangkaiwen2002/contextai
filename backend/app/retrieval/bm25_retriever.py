"""BM25 with a shared, inspectable analyzer for Chinese and English."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from ..models.schemas import Chunk

# Common variants in the supported subjects. Not a general conversion of Chinese.
_VARIANT_PAIRS = (
    "於于 灣湾 簽签 賃赁 產产 還还 時时 戶户 間间 費费 規规 則则 補补 償偿 額额 證证 點点 "
    "標标 續续 報报 處处 檢检 錢钱 賬账 線线 傳传 誰谁 環环 輔辅 隻只 銷销 資资 單单 適适 號号 縣县 張张 職职 遲迟 個个 條条 錄录 "
    "審审 請请 發发 歸归 亞亚 鎖锁 頁页 學学 損损 訓训 備备 須须 門门 閱阅 實实 對对 內内 員员 辦办 "
    "國国 萬万 驗验 釋释 變变 動动 錯错 誤误 級级 數数 應应 併并 檔档 屬属 "
    "賠赔 會会 無无 險险 該该 顯显 權权 類类 鑰钥 認认 談谈 執执 "
    "務务 臺台 斷断 違违 廣广 餘余 紀纪 裝装 際际 繳缴 連连 設设 訊讯 與与 "
    "隨随 約约 裡里 過过 總总 遠远 當当 欄栏 機机 誌志 護护 維维 說说 "
    "壞坏 遞递 購购 寫写 領领 圍围 懷怀 冊册 兩两 幾几 麼么 畢毕 關关 "
    "據据 開开 計计 劃划 議议 質质 專专 轉转 訪访 暫暂 題题 後后 憑凭 詢询 "
    "終终 夠够 優优 勞劳 階阶 區区 調调 換换 製制 稅税 盡尽 離离 響响 舊旧"
)
_VARIANTS = str.maketrans({pair[0]: pair[1] for pair in _VARIANT_PAIRS.split()})


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().translate(_VARIANTS)


# Aliases share document frequency, rather than adding a separate vote per alias.
_GROUPS = (
    "押金 按金 deposit deposits",
    "退还 返还 归还 退款 退回 退押 退钱 refund refunds refunded return returned returning",
    "退租 搬离 搬出 vacate vacating",
    "租金 房租 rent rental",
    "扣除 扣款 抵扣 deduction deductions deduct deducted withholding",
    "期限 时限 限期 deadline deadlines",
    "发票 收据 receipt receipts invoice invoices",
    "材料 证明 凭证 单据 资料 documents documentation evidence proof",
    "出差 差旅 travel",
    "报销 reimbursement reimburse reimbursements",
    "审批 批准 approval approve",
    "酒店 住宿 hotel lodging",
    "机票 airfare flights flight",
    "年假 年休 休假 请假 pto leave vacation",
    "病假 sick sickness",
    "保修 质保 warranty warranties",
    "标准 standard",
    "换货 更换 replacement",
    "维修 修理 修复 repair repairs",
    "损坏 破损 摔坏 damage damaged",
    "跌落 摔落 drop drops",
    "明细 清单 itemized statement",
    "磨损 损耗 wear",
    "锁具 门锁 lock locks",
    "损毁 故障 broken",
    "报修 report reporting",
    "租赁 租约 lease tenancy",
    "办公 office",
    "远程 居家 remote",
    "培训 training",
    "津贴 补贴 allowance",
    "订单 order orders",
    "限制 limit limits",
    "接口 api endpoint endpoints",
    "请求 调用 calls call request requests",
    "限流 频率 配额 限额 quota throttle throttling",
    "重试 retry retries",
    "分页 pagination",
    "鉴权 认证 authentication auth",
    "密钥 key keys",
    "令牌 token tokens",
    "超时 timeout",
)
_CANON = {word: group.split()[0] for group in _GROUPS for word in group.split()}
_STOP_WORDS = """
a an and as at be by can could did do does for from had has have how i if in into is
it its may me my of on or our should that the their these they this to us was we what
when where which who why will with would you your are been please tell explain give
什么 么时 时候 怎么 怎样 如何 可以 是否 请问 哪些 哪个 是什 为什 我的 我们 一下 这个
需要 如果 多少 有什 的吗 能否 还有 再看 看一 哪儿 哪种 提供 有没 没有 多久 几天 哪里 做什
"""
_STOP = set(_STOP_WORDS.split())
_FILLER = re.compile("|".join(sorted(w for w in _STOP if w[0] >= "\u3400")))
_PARTICLES = set("吗呢么嘛呀了的着啊和或与及在我你他该为是到")
_WORD = re.compile(r"[\u3400-\u9fff]+|[A-Za-z0-9Ａ-Ｚａ-ｚ０-９]+", re.UNICODE)


def analyze(text: str, singles=frozenset()) -> tuple[Counter, dict[str, set[str]]]:
    """Chinese bigrams, standalone keyword characters, and alphanumeric words.

    Keep original surface forms for the UI even when a synonym or script variant
    triggered a hit. Only include unigrams for an explicit one-character query.
    """
    counts, forms = Counter(), {}
    for match in _WORD.finditer(text):
        word = match.group()
        if "\u3400" <= word[0] <= "\u9fff":
            # Do not create overlapping junk tokens across fillers such as
            # “押金什么时候退还” → “押金”, “退还”.
            cleaned = _FILLER.sub(lambda m: " " * len(m[0]), normalize(word))
            parts = [
                word[i : i + 2]
                for i in range(len(word) - 1)
                if " " not in cleaned[i : i + 2]
            ]
            if singles:
                parts.extend(ch for ch in word if normalize(ch) in singles)
        else:
            parts = [word]
        for part in parts:
            norm = normalize(part)
            if norm in _STOP or (len(norm) == 2 and any(c in _PARTICLES for c in norm)):
                continue
            token = _CANON.get(norm, norm)
            counts[token] += 1
            forms.setdefault(token, set()).add(part)
    return counts, forms


def bm25(query: str, texts: list[str]) -> list[tuple[float, float, list[str]]]:
    """Return raw BM25, query token coverage and matched surface forms per text."""
    stripped = normalize(query.strip())
    singles = {stripped} if re.fullmatch(r"[\u3400-\u9fff]", stripped) else set()
    wanted = analyze(query, singles)[0].keys()
    if not wanted:
        return [(0.0, 0.0, []) for _ in texts]
    docs = [analyze(text, singles) for text in texts]
    n = len(docs)
    df = Counter(k for counts, _ in docs for k in counts if k in wanted)
    # Positive IDF also works with a single paragraph or ubiquitous keywords.
    idf = {k: math.log1p((n - v + 0.5) / (v + 0.5)) for k, v in df.items()}
    avg_len = sum(counts.total() for counts, _ in docs) / max(n, 1) or 1.0
    k1, b = 1.5, 0.75
    results = []
    for counts, forms in docs:
        penalty = k1 * (1 - b + b * counts.total() / avg_len)
        hits = sorted(wanted & counts.keys())
        raw = sum(idf[k] * counts[k] * (1 + k1) / (counts[k] + penalty) for k in hits)
        terms = sorted({f for k in hits for f in forms[k]}, key=lambda s: (-len(s), s))
        results.append((raw, len(hits) / len(wanted), terms))
    return results


class BM25Retriever:
    """Normalized score interface for the original agent."""

    def __init__(self, chunks: list[Chunk]):
        self._chunks = chunks

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
        scores = bm25(query, [c.text for c in self._chunks])
        best = max((score[0] for score in scores), default=0)
        order = sorted(range(len(scores)), key=lambda i: -scores[i][0])
        return [
            (self._chunks[i].chunk_id, round(scores[i][0] / best, 6))
            for i in order[:top_k]
            if scores[i][0] > 0
        ]
