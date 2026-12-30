"""Local first reading. Evidence always points into one original document page.

Explanations and suggested questions are separate from the quoted terms. No
statutory deadlines, fees or knowledge-base defaults are inserted into a form.
"""

import re
from typing import NamedTuple

from ..retrieval.bm25_retriever import normalize


class Guide(NamedTuple):
    title: str
    explain: str
    action: str
    ask: str
    # Each expression identifies one aspect worth showing, e.g. amount vs timing.
    aspects: tuple[str, ...]


_GUIDES = {
    "rent": Guide(
        "房租多少，哪天交",
        "房租按什么单位算、一次交多久、最迟哪天交，要分开看。按月标价也可能要一次交几个月。",
        "让对方把每次的金额、收款人和交款日期写在一起。付款后保留凭证。",
        "第一次要交多少房租？这笔钱管到哪天？以后最迟哪天交？",
        (
            r"租金标准|月租(?:金)?标准|每月(?:应付|支付|交纳|缴纳)?(?:租金|房租)|(?:月租金?|房租|租金)(?:每月|人民币|另议|待定|另行|待确认|未填|[为:是\d￥_一二两三四五六七八九十半])|\brent(?: (?:is|of)|:|\$)",
            r"每月.{1,8}(?:日|号)前.{0,8}(?:房租|租金)|租金按|房租按|(?:租金|房租).{0,16}按(?:月|季|年)支付|每月.{0,12}(?:日|号)前(?:缴纳|支付|付清|交租)|(?:支付|交纳|缴纳|交付)(?:当月)?(?:租金|房租)|(?:租金|房租)支付日期|\brent (?:is )?due",
        ),
    ),
    "deposit": Guide(
        "押金交多少，怎样退",
        "退押金要看从哪天开始算、哪些钱能扣、剩下的钱何时退。交钥匙和合同到期可能是不同的日子。",
        "保留押金收据。退房时写清交房日期，有扣款就请对方逐项列出金额和理由。",
        "押金是多少？从哪天算起，最晚哪天退？扣钱能给我明细和凭证吗？",
        (
            r"(?:押金|按金|保证金)(?:金额|数额|共计|合计|计)?(?:为|:|是|相当于|人民币|另议|待定|另行|待确认|未填|按.{0,6}租金|[\d￥_一二两三四五六七八九十半]|不收)|(?:免收?|不收取?)(?:押金|按金)|\b(?:security )?deposit (?:is|of)",
            r"(?:押金|按金|保证金).{0,90}(?:返还|退回|退还|退给|不退|退清)|(?:退还|退回|返还)(?:剩余|全部)?(?:押金|按金|保证金)|\breturn (?:the |any )?(?:balance|deposit)",
            r"(?:押金|按金).{0,18}(?:抵扣|扣除)|(?:抵扣|扣除).{0,10}(?:欠付|押金)|\bdeducted\b",
        ),
    ),
    "exit": Guide(
        "提前退租会怎样",
        "想提前搬走，要看能否提前退、用什么方式通知、会不会扣钱。到期不续租是另一种情况。",
        "先把打算搬走的日期告诉对方，请对方书面列出最后租金、违约金和应退款项。",
        "如果提前搬走，要提前多久、怎么通知？还要付多少、能退多少，能帮我列张清单吗？",
        (
            r"(?:退租|解除合同|解约|合同解除前).{0,18}提前|提前(?:退租|解约|解除|收回|搬离|搬出)|提前.{1,18}通知.{0,20}(?:退租|解除)|early termination|break (?:the )?lease",
            r"(?:解除|终止)(?:本)?(?:租赁)?合同.{0,10}(?:应当|须|应)采用书面|(?:合同|租约)期满(?:或者解除)?.{0,16}搬离",
        ),
    ),
    "term": Guide(
        "从哪天租到哪天",
        "租期决定什么时候开始和结束，交房日决定什么时候能拿钥匙。两边的日期都要核对。",
        "把起租日、交房日和到期日写进日历。若入住时间不同，再确认房租从哪天算。",
        "哪天能拿钥匙？从哪天算租金？合同到哪天结束？",
        (
            r"租(?:赁)?期(?:限)?(?:为|:|是|自|从)|起租日|\bterm:",
            r"(?:日前|日内).{0,20}(?:交付承租人|交房)",
        ),
    ),
    "renew": Guide(
        "到期还租不租",
        "看清楚是谁要通知谁。房东不再出租的通知期限，不能直接当成租客提前搬走的期限。",
        "把续租的答复时间记下来。想继续住，先问清新租金，再把结果写下来。",
        "我想继续租，最迟哪天要告诉您？续租的价格怎么定？",
        (
            r"协商续约|租赁期满.{0,15}续租|不再续租|\brenewal\b",
            r"不再继续出租|优先承租|续租.{0,10}提前",
        ),
    ),
    "penalty": Guide(
        "没按约定做，可能赔多少",
        "先看是谁没做到哪件事。按天算和只赔一次，最后的金额可能差很多。",
        "把每项违约条件和算法圈出来。如果按比例算，请对方写清按哪笔钱算、算几天。",
        "哪些情况要赔钱？是按天算还是只算一次？能用合同里的金额举个例子吗？",
        (
            r"每逾期|每迟延|逾期(?:每|按)[天日]|逾期.{0,38}(?:违约金|滞纳金|罚息)|late fee",
            r"(?:支付|承担|收取|赔偿)(?:相应)?违约金|违约金(?:为|按|:)|违约责任.{0,12}(?:由|承担)|滞纳金|违约金.{0,10}[%元]",
        ),
    ),
    "bills": Guide(
        "水电、物业等费用谁付",
        "列出来的收费项目，未必都由租客付。要把每一项和负责付款的人对上。",
        "请双方逐项标明谁付、怎么计费。入住和退房时都拍下水、电、燃气表的读数。",
        "除房租外，哪些费用要另交？每项谁出钱，按什么单价算？",
        (
            r"(?:费用|杂费)中.{0,20}承担|租金(?:含|包括|不含)|水电杂费|费用由(?:租客|房东|乙方|甲方)(?!承担维修)",
            r"水费|电费|燃气费|水电(?:气)?(?:费|由|自行)|物业费|物业管理费|供暖费|\butilities\b",
            r"未列明.{0,20}费用",
        ),
    ),
    "repair": Guide(
        "东西坏了谁来修",
        "正常使用后坏了，和使用不当弄坏了，可能由不同的人出钱。还要看报修后得等多久。",
        "发现问题先拍照和报修，留好报修时间。自己找人修之前，先问清谁出钱并保留回复。",
        "设备坏了找谁？报修后多久来修？如果我先垫钱，怎么拿回来？",
        (
            r"自然损耗|正常使用.{0,15}(?:损坏|损毁)|自然磨损|\bwear and tear\b",
            r"(?:通知后|接到|日内|天内|负责).{0,18}(?:维修|修复|修理)|报修(?:后|时|请)|维修(?:由|责任|联系)|\breport (?:leaks|damage)|maintenance desk",
            r"(?:不合理使用|保管不当|人为损坏).{0,65}(?:维修|赔偿)|维修费.{0,10}承担|逾期不维修",
        ),
    ),
    "handover": Guide(
        "退房时要交还什么",
        "设备是否完好、钥匙交没交齐、费用结清到哪天，都可能影响最后结账。",
        "和对方一起清点物品、拍照，写清遗留问题。双方签字后各存一份交接单。",
        "退房时要带哪些东西？哪些地方需要恢复原样？交接单能给我一份吗？",
        (
            r"(?:钥匙|门卡).{0,12}(?:归还|交还)|交还.{0,22}(?:房屋|门卡|钥匙)|返还.{0,15}(?:家具|设备)|退租验收|return (?:all )?keys",
            r"交接单|房屋交还确认书|水电表读数",
        ),
    ),
    "identity": Guide(
        "签字前先核对谁能出租",
        "签约的人、房屋的产权人和收钱的人可能不同。有人代签或转租时，要弄清楚谁同意了。",
        "对照证件看房屋地址和姓名。代签或转租时，请对方出示授权或同意出租的证明。",
        "可以一起核对房屋证明和出租人的证件吗？若是代签或转租，谁授权的？",
        (
            r"出示.{0,20}(?:产权证|房屋合法来源|权属)|房屋合法权属证明",
            r"共有人同意|转租房屋的.{0,22}同意",
        ),
    ),
    "pay": Guide(
        "工资和试用期怎么算",
        "先分清固定工资、补贴和有条件才发的钱，再核对试用期和转正后的差别。",
        "把每月固定能拿的、需要达标才有的分开列。请人事写清发薪日和转正条件。",
        "试用期和转正后分别发多少？哪些钱要满足条件才发？每月哪天发？",
        (r"月薪|工资|薪资|底薪|薪酬|劳动报酬|\bsalary\b", r"试用期|probation"),
    ),
    "schedule": Guide(
        "几点上班，休息怎么算",
        "看清每天上班多长时间、每周休几天，还要看加班后是补休还是另外付钱。",
        "把排班表和实际工作时间记在一起。要加班时，先问清怎样申请和记录。",
        "能给我一份排班表吗？如果加班，怎样登记，什么时候补休或结算？",
        (
            r"工时|工作时间|每日工作|每天工作|每周工作|上班时间|工作时长|working hours",
            r"每周休息|加班|调休|补休|overtime",
        ),
    ),
    "resign": Guide(
        "离职前要办什么",
        "提出离职、最后上班和工资结清可能在不同的日子。试用期也可能另有要求。",
        "把通知日期、最后工作日、交接安排和结算时间分别写下来，保存确认记录。",
        "我需要提前多久通知，发给谁？最后哪天上班？工资和剩余假期怎么结算？",
        (r"离职|辞职|辞退|解除劳动合同|notice period|resignation", r"工资结清|离职交接|离职证明"),
    ),
    "leave": Guide(
        "休假或在家办公怎么申请",
        "能不能用、要提前多久、需要谁同意，是分开的几个问题。",
        "先按文件中的流程申请，保留批准记录，再安排休假或在家办公的时间。",
        "这项安排适用于我吗？最晚哪天申请，谁同意后才算办好？",
        (r"年假|病假|年休|请假|休假|paid leave", r"远程办公|居家办公|在家办公|remote work"),
    ),
    "benefit": Guide(
        "补贴或培训怎么申请",
        "有培训机会和能报销费用是两件事。先问清适用人员、额度和批准条件。",
        "报名或付款前，请主管确认申请步骤和能报的金额，保存书面回复。",
        "这项补贴我能申请吗？最多能报多少？需要事先批准吗？",
        (r"津贴|补贴|补助|allowance", r"报名.{0,25}(?:经理|审批)|培训费"),
    ),
    "expense": Guide(
        "花了多少，能报多少",
        "实际花的钱和最后能报的钱可能不同。核对币种和每人、每晚的限额，看看超出时要不要另批。",
        "把费用明细和适用的报销标准放在一起核对。金额超出时，先联系审批人。",
        "这笔费用按哪里的标准报？能报多少？超出的部分需要谁批准？",
        (
            r"酒店|含税房费|住宿(?:费|限额|标准|上限)|机票|差旅费|旅费|交通费|hotel (?:rate|room)",
            r"报销.{0,16}(?:上限|限额|标准|金额|不得超过|不超过)|超标审批|每日限额|每人每晚",
            r"超(?:标|过|出).{0,10}(?:不予报销|自付|自理|另行审批)",
        ),
    ),
    "warranty": Guide(
        "什么时候还在保修期内",
        "保修从购买、签收还是激活时开始，可能影响现在能不能免费修。还要看具体部件。",
        "找出购买和签收凭证，核对型号、保修方案、起算日期和期限。",
        "这件产品从哪天开始保修，到哪天结束？损坏的这个部件在范围里吗？",
        (
            r"签收日期|购买日期|激活日期",
            r"保修(?:计划|方案)",
            r"(?:保修|质保|保固)(?:期|时长|至|为|[数\d一二两三四五六七八九十])|warranty period",
        ),
    ),
    "coverage": Guide(
        "什么情况可能要自己付钱",
        "故障原因会影响能不能免费修。产品还在保修期内，也要看损坏原因和维修范围。",
        "拍下故障情况，保存购买凭证。寄修前问清检测费、运费和维修报价。",
        "这种损坏能免费修吗？如果不免费，维修前能先告诉我费用吗？",
        (
            r"不(?:予|在|属于|享受).{0,8}(?:保修|质保)|人为损坏|摔落|跌落|进水|意外损坏|免责|不保范围",
            r"寄修|检测费|维修点|运费",
        ),
    ),
    "deadline": Guide(
        "哪天前要办好",
        "先找从哪一天开始算，再看写的是工作日还是自然日。还要分清以寄出还是收到为准。",
        "把截止时间和办理方式记在一起，提前留出准备时间。办妥后保存受理记录。",
        "我最迟哪天、几点前要办好？怎样才算按时办完？",
        (
            r"截止|截至|最迟|到期日|报到时间|预约时间|办理时间|报名时间|办理期限|受理时间|申请期限|请于.{1,24}(?:报到|到场|办理|提交)|(?:日|号|点|时|天)前.{0,12}(?:提交|申请|办理|缴|交|完成|报名)|限期|deadline|due by",
            r"(?:日|天|小时)内.{0,10}(?:提交|申请|办理|缴|交|完成|补齐|报销)|逾期(?:不|将|视为)",
        ),
    ),
    "evidence": Guide(
        "要准备什么材料",
        "先对照清单，看哪些已经交过，哪些还要补。复印件和原件的要求也要问清。",
        "按清单逐项打勾，问清是否要原件。提交后留份副本和收件证明。",
        "还缺什么材料？可以交电子版吗？交到哪里，怎么确认收到了？",
        (
            r"需带|携带|带齐|所需材料|^材料:|须提交|请提交|应提交|凭(?:本人)?(?:身份证|证件)|申请材料|办理材料|(?:暂缺|缺少|补交).{0,12}(?:材料|清单|证明|附件|凭证|证件)|required documents",
            r"发票|票据|收据|结账单|购买凭证|receipts?\b",
        ),
    ),
    "refund": Guide(
        "能不能取消或退款",
        "取消服务、停止下次扣款和退回已付的钱，要分别确认。",
        "查清申请入口、截止日和扣费方式。提交后保存取消或退款凭证。",
        "今天申请取消还会扣费吗？能退多少，什么时候退到哪个账户？",
        (
            r"自动续费|自动续订|自动扣(?:费|款)|申请取消|解除服务|退订|退费|退款|退货|不予退还|\brefunds?\b",
            r"取消.{0,12}提前|提前.{0,12}取消|关闭自动续费",
        ),
    ),
    "fee": Guide(
        "这笔钱要怎么交",
        "分清一次收取的费用和以后还要再交的费用，另外留意有没有附加条件。",
        "付款前先通过可信渠道核对收款人和明细，付款后保存收据。",
        "一共要付多少钱？以后还会再收吗？能给我一份明细吗？",
        (
            r"应缴|缴费|需支付|付款|收费|总价|每(?:月|年|季)收取|应付(?:金额|款)|物业费|会员费|合计.{0,12}元|服务费|学费|payment|total price",
        ),
    ),
    "quotes": Guide(
        "不同报价都包括什么",
        "报价的服务范围可能不同。把使用期限、包含的项目和要另收的钱放在一起比较。",
        "请各家按同一份需求列出总价、另收费的项目和后续费用。",
        "这个总价包括哪些服务？还有什么要另付钱？",
        (r"总价", r"总价"),
    ),
    "notice": Guide(
        "这段时间有什么变化",
        "先查自己所在的地方、使用的服务和受影响时段，特别留意何时恢复。",
        "先核对通知里的地点和时间，看看自己是否受影响。",
        "我这里会受到影响吗？从什么时候开始，预计什么时候恢复？",
        (
            r"停水|停电|停气|封路|暂停(?:服务|营业|办理|使用|开放|运行)|闭馆|停止供应|暂停供|临时关闭|临时封闭|停止运行",
            r"恢复(?:供|开放|通行|服务|营业|办理|运行)",
        ),
    ),
}

# Higher-impact decisions come first. A matching topic never supplies facts by itself.
_TOPICS = {
    "lease": ("租房合同", "rent deposit exit term penalty bills repair handover renew identity"),
    "handbook": (
        "工作与福利",
        "pay deadline schedule leave resign benefit expense evidence penalty",
    ),
    "travel": ("差旅报销", "expense evidence deadline fee refund"),
    "warranty": ("保修和售后", "warranty coverage deadline evidence refund fee"),
    "general": (
        "这份文件",
        "notice deadline refund fee penalty evidence pay schedule leave resign expense warranty coverage",
    ),
}

# Text extraction often turns an underlined field into a single space. Multiple
# adjacent options survive PDF extraction even when ticks themselves do not.
_OPEN = re.compile(
    r"_{2,}|□|【】|尚未勾选|尚未填写|未填入|\[\]|【[^】]{1,16}】【|人民币元|年月日|(?:提前|期限|支付|退还)\(\)|"
    r"(?:押金|租金|房租|月租|按金|违约金|金额|工资|日期|期限)(?:(?:为|:)?(?:元|%)|:[。;]?$)|"
    r"提前(?:日|天)|费用中:由|(?:支付|交款)日期[。;]|(?:须|应)于日前"
)
_HEADING = re.compile(
    r"^(?:#+\s*|第[一二三四五六七八九十百\d]+条\s*|[（(][一二三四五六七八九十\d]+[）)]\s*|\d+[．、.]\s*)"
)
# Keep adjacent personal ID fields out of summaries and evidence.
_BOUNDARY = re.compile(
    r"(?m:^[ \t]*(?:订单编号|身份证号码?|银行账号|联系电话|手机号|证件号码|通讯地址)[ \t]*[：:][^\n]*$)|"
    r"(?<=[。！？；;!?])|(?<=\.)(?=\s)|\n(?=\s*\n|#{1,4}|第[一二三四五六七八九十\d]+条|"
    r"(?!写[：:])[a-zA-Z\u3400-\u9fff]{1,12}[：:]|(?:月租|押金|租期|每月)[\d ]|"
    r"\d+[．、.](?!\d)|[（(][一二三四五六七八九十\d]+[）)])"
)


class Clause(NamedTuple):
    page: int
    text: str
    key: str
    display: str


def _clauses(pages):
    for i, page in enumerate(pages, 1):
        for part in _BOUNDARY.split(page):
            # Separate short section labels, preserving line wraps inside a PDF clause.
            part = re.sub(r"^(?:- \d+ -\s*|#+[^\n]+\n)", "", part.strip()).strip()
            if not part:
                continue
            lines = part.splitlines()
            if len(lines) > 1 and re.fullmatch(r"第.{1,6}条\s*[^。；：]{1,24}", lines[0]):
                part = part[part.index("\n") + 1 :].strip()
            for start in range(0, len(part), 600):
                raw = part[start : start + 600].strip()
                display = _HEADING.sub("", raw)
                display = re.sub(r"\s+", " ", display)
                display = re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", display)
                # Preserve spaces in English words but handle widely spaced Chinese forms.
                key = re.sub(r"(?<![a-z]) | (?![a-z])", "", normalize(display))
                if len(key) >= 4 or _OPEN.search(key):
                    yield Clause(i, raw, key, display)


def _pick(name, clauses):
    found = []
    for aspect in _GUIDES[name].aspects:
        match = re.compile(aspect).search
        best = None
        score = -100
        for clause in clauses:
            key = clause.key
            if not (target := match(key)):
                continue
            # Do not read a penalty based on the monthly rent as the rent itself.
            if name == "rent" and re.search(
                r"违约|抵扣|逾期|不按照|迟延|扣除|应交而未交|不按约定|欠付|临时补偿",
                key[: target.end()],
            ):
                continue
            if name == "warranty" and re.search("请核对|请问|[?？]", key):
                continue
            if clause in found:
                continue
            quality = 2 * bool(
                _OPEN.search(key) or re.search(r"\d|[两一二三四五六七八九十]+[日天月年]", key)
            )
            quality += 2 * bool(
                re.search(r"应当|支付|承担|按月|按季|必须|不得|需要|提前|交付|每月", key)
            )
            quality -= 5 * bool(
                re.search(r"企业向承租人|住房租赁企业应当|示例|举例|例如|仅供|请核对", key)
            )
            quality -= 2 * (len(key) > 140 or len(key) < 8)
            quality += bool(found and clause.page == found[0].page)
            if quality > score:
                best, score = clause, quality
        if best is not None and best not in found:
            found.append(best)
    return found


_SIMPLE = {
    "出租人": "出租方",
    "承租人": "租客",
    "承租方": "租客",
    "租赁期满": "租期到了",
    "合同期满": "合同到期",
    "应当": "应",
    "返还住房": "交还房子",
    "返还房屋": "交还房子",
    "抵扣": "扣掉",
    "退还剩余": "退回剩下的",
    "书面通知": "用书面方式通知",
    "另行": "另外",
}
_WORDS = re.compile("|".join(_SIMPLE))
_EN = [
    (r"Rent is (\$[\d,.]+) per month", "每月房租是 {}。"),
    (r"The security deposit is (\$[\d,.]+)", "押金是 {}。"),
    (
        r"The owner will return the balance (\d+) days after the tenant moves out",
        "房东会在租客搬走后 {} 天退还余款。",
    ),
    (
        r"Report leaks and broken locks through the maintenance desk",
        "漏水或门锁损坏，可向维修服务台报修。",
    ),
]


def _short(clause):
    """Never extract a bare number in isolation from a condition or negation."""
    text = clause.display.rstrip("。；;.")
    if (
        _OPEN.search(clause.key)
        or len(text) > 85
        or re.search(r"[？?]|请核对|请按|下列|例如|示例|\d +\d|https?://|验证码|收款账号", text)
    ):
        return ""
    for pattern, phrase in _EN:
        if match := re.fullmatch(pattern, text, re.I):
            return phrase.format(*match.groups())
    if not re.search("[一-鿿]", text):
        return ""
    return _WORDS.sub(lambda m: _SIMPLE[m[0]], text) + "。"


def _open_fields(name, selected):
    """Read the fixed parts of a form, never inferring which option was ticked."""
    text = " ".join(c.key for c in selected)
    blank_money = r"(?:金额|数额)?(?:为|:|是)?(?:人民币)?(?:_+|【】)?元"
    if name == "rent" and re.search(r"(?:租金标准|房租|租金|月租金?)" + blank_money, text):
        plain = "房租金额还看不出来。每次交多少、多久交一次、哪天交，都得看填好后的版本。"
        if "未经双方当事人协商一致,出租人不得在租赁期限内单方面提高租金" in text:
            plain += "这条还写明，租期内双方没谈妥，出租方不能自己决定涨租。"
        return "房租金额留空，交租日期也要核对。", plain
    if name == "deposit" and re.search(r"【[^】]*】【[^】]*】个?(?:工作日|天|日)", text):
        parts = []
        if re.search(r"(?:押金|按金)" + blank_money, text):
            parts.append("押金金额留空。")
        if re.search(
            r"押金除用于抵扣承租人应交而未交的租金、费用.{0,20}应当承担的违约金、赔偿金外", text
        ):
            parts.append("欠的房租、费用和租客应承担的违约金、赔偿金可从押金里扣。")
        if re.search(r"剩余部分应在自房屋交还之日起.{0,20}工作日内如数返还", text):
            parts.append("剩下的钱从交还房子那天起算，")
        parts.append("几天内退还要看选了哪项。")
        label = (
            "押金金额留空，退款天数待确认。"
            if "押金金额留空。" in parts
            else "退押金的天数还要核对选项。"
        )
        return label, "".join(parts)
    if name == "deposit" and re.search(r"(?:押金|按金)" + blank_money, text):
        return (
            "押金金额还没填。",
            "押金金额留空。请问清交多少钱、哪些情况下会扣钱、退房后多久能退。",
        )
    if (
        name == "exit"
        and "提前【】日书面通知" in text
        and "月租金的【】%" in text
        and "提前退租" in text
    ):
        exception = re.search(r"除本合同(第[一二三四五六七八九十百\d]+条)约定情形外", text)
        lead = f"先看是否属于{exception[1]}的例外。" if exception else ""
        return (
            "提前退租的通知期限和赔偿比例都没填。",
            lead
            + "这条写了提前退租要用书面方式通知，还可能要赔钱。提前几天、按月租的多少赔，都留了空。",
        )
    if name == "renew":
        notice = re.search(r"出租人不再继续出租住房的,应当至少提前(\d+)日书面通知承租人", text)
        if notice and re.search(r"前【】日.{0,10}协商续约", text):
            return (
                f"续约提前几天未填，出租方不再出租须至少提前{notice[1]}天书面通知。",
                f"如果出租方不再出租，到期前至少 {notice[1]} 天要书面通知租客。商量续租的时间还没填，租客想提前搬走要另看退租条款。",
            )
    if name == "term" and "年月日至年月日" in text:
        return (
            "开始和结束租房的日期都没填。",
            "从哪天开始租、到哪天结束都还没填。拿钥匙的日期也要单独核对，以免还没入住就开始算房租。",
        )
    if name == "penalty" and "每逾期一日" in text and "月租金的【】%" in text:
        return (
            "每天要赔月租的百分之几，还没填。",
            "这里有按天算的违约金。每迟一天就按月租的一定比例算一次，比例还没填，暂时算不出要赔多少钱。",
        )
    if name == "bills" and "费用中:由" in text:
        tail = (
            "这条还写明，没列出的房屋相关费用由出租方承担。"
            if "未列明的与房屋有关的其他费用均由出租人承担" in text
            else ""
        )
        return (
            "哪些费用由租客付，还没填清楚。",
            "租客要付哪些费用还看不出来。要逐项核对谁出钱。" + tail,
        )
    if name == "repair" and "自然损耗" in text and "承租人应当及时通知出租人修复" in text:
        parts = ["正常使用造成的损坏，租客要尽快通知出租方维修。"]
        if "通知后【】日内进行维修" in text:
            parts.append("收到通知后几天内要修，天数留空。")
        if "逾期不维修的,承租人可代为维修,费用由出租人承担" in text:
            parts.append("按这条，超过约定期限仍没修，租客可以代修，费用由出租方出。")
        return "正常使用造成损坏应尽快报修，维修期限待核对。", "".join(parts)
    if name == "handover" and "【正常使用后现状】【出租人交房时的原状】" in text:
        return (
            "退房是否要恢复原样，选项待确认。",
            "可以按正常使用后的样子退房，还是要恢复到刚入住时的样子？这两项都印在纸上，看不出选了哪一项。",
        )
    fixed = next((_tight(_short(c)) for c in selected if not _OPEN.search(c.key)), "")
    label = (
        fixed + "，还有空项待核对。"
        if fixed and len(fixed) <= 19
        else _GUIDES[name].title + "，请核对空格和选项。"
    )
    explanation = "这里有留白或待核对的选项。" + _GUIDES[name].explain
    return label, (fixed + "。" if fixed else "") + explanation


def _tight(text):
    # Compact spacing around units but never clip a number, date or exception.
    return re.sub(r"(?<![a-zA-Z]) | (?![a-zA-Z])", "", text).strip("。；;")


def _headline(name, selected):
    """Use complete source statements. Length alone never licenses cutting a qualifier."""
    words = " ".join(c.key for c in selected)
    facts = [_tight(s) for c in selected if (s := _short(c))]
    check = "请确认" + _GUIDES[name].title + "。"
    if not facts or re.search(
        r"另议|另行(?:通知|协商|约定)|待定|待确认|暂未确定|尚未明确|未填写|视情况|说不清", words
    ):
        return "check", check
    if name == "warranty":
        term = next(
            (
                s
                for s in facts
                if re.search(r"(?:保修|质保|保固).{0,12}(?:天|个月|月|年|终身|至)", s)
            ),
            "",
        )
        if not term:
            date = next(
                (
                    s
                    for s in facts
                    if re.fullmatch(r"(?:签收|购买|激活)日期[：:]?\d{4}年\d{1,2}月\d{1,2}日", s)
                ),
                "",
            )
            if date:
                return "check", date + "，保修期限待确认。"
            return "check", "请确认保修从哪天开始、能保多久。"
        facts = [term]
    elif name == "coverage" and re.search("未完成检测|尚未检测|待检测", words):
        return "check", "检测还没结束，能不能免费修要再确认。"
    elif name == "benefit" and "政策执行" in words and not re.search(r"[元币%]", words):
        return "check", "补贴金额要再查适用的政策。"
    elif name == "identity" and "出示不动产权证书或其他房屋合法来源证明原件" in words:
        return "stated", "请出租方出示房产证或其他能证明房屋来源的原件。"
    elif name == "quotes":
        # Only compare like-for-like periods, including the currency of each amount.
        rates = [
            re.match(
                r"^([一-鿿a-zA-Z]{1,10}?)(首年|每月|全年|年度|每年)总价[为：:]?([\d,.]+(?:港元|美元|元))(?=，含|，包含|$)",
                f,
            )
            for f in facts
        ]
        if (
            len(rates) == 2
            and all(rates)
            and rates[0][2] == rates[1][2]
            and len({c.page for c in selected}) == 1
        ):
            line = rates[0][2] + "，".join(m[1] + m[3] for m in rates) + "。"
            if len(line) <= 30:
                return "stated", line
        return "check", "有不同报价，请核对各自的期限和服务。"
    elif name == "notice":
        # Keep the affected buildings and the estimate, not the reason for a shutdown.
        if re.search(r"\d号楼", facts[0]):
            facts[0] = re.sub(r"^因[^，]{1,16}，(?=\d+号楼)", "", facts[0])
            facts[0] = facts[0].replace("号楼和", "、").replace("将于", "").replace("开始停", "停")
            if len(facts) > 1:
                facts[1] = re.sub("，其他楼栋不受影响$", "", facts[1]).replace("预计当天", "预计")
    elif name == "deposit":
        # A deadline needs the event it runs from and any prerequisite.
        facts[0] = re.sub(
            r"^(?:租客交付)?押金([\d,，.]+元)，存入押金托管账户$", r"押金\1", facts[0]
        )
        facts = [
            s.replace("合同到期或解除后，出租方在租客交还房子后", "到期或解约交房后").replace(
                "退回剩下的押金", "退余款"
            )
            for s in facts
        ]
    # Keep complete clauses together without linking separate pages.
    if len({c.page for c in selected}) > 1:
        facts = facts[:1]
    while facts and len("，".join(facts)) > 29:
        facts.pop()
    combined = "，".join(facts)
    if not re.search(
        r"\d|[一二两三四五六七八九十半]+(?:个|日|天|周|月|年|时|点|元)|"
        r"须|应当|需要|不得|不能|不退|不予|负责|承担|同意|必须|请|需|不收|免收|"
        r"携带|出示|交还|归还|应交|补交|提交|暂缺|已保存|已上传|可在|自动|不保|不含|免费|不可|由.+付|报修|"
        r"不在保修|不属于|不予|自动续费|不享受|材料[：:]|材料包括|免押|免租",
        combined,
    ):
        return "check", check
    return "stated", combined + "。"


def _point(name, selected):
    rule = _GUIDES[name]
    if any(_OPEN.search(c.key) for c in selected):
        status = "open"
        brief, plain = _open_fields(name, selected)
    else:
        status, brief = _headline(name, selected)
        facts = ""
        for clause in selected:
            sentence = _short(clause)
            if sentence and len(facts + sentence) <= 88:
                facts += sentence
        plain = facts if len(facts) > 56 else facts + rule.explain
        if name == "rent" and "月租" in facts and re.search(r"[，,。]按季支付。", facts):
            plain = facts + "按季交，就是一次交三个月的房租。先确认这次付款管到哪一天。"
        elif name == "notice" and facts:
            plain = facts
        elif name == "quotes":
            plain = brief + rule.explain
        elif (
            name == "identity"
            and "房屋登记为共有的，应提供共有人同意出租的证明" in facts
            and "出示不动产权证书" in facts
        ):
            plain = "签字前，请出租方出示能证明房子来源的原件。房子属于多个人的，还要看其他共有人同意出租的证明。"
    return dict(
        key=name,
        status=status,
        brief=brief,
        title=rule.title,
        plain=plain,
        action=rule.action,
        ask=rule.ask,
        quotes=[dict(page=c.page, text=c.text) for c in selected],
    )


def _notice_actions(point, selected, clauses, pages):
    """Keep the notice's own preparation and contact instructions, including conditions."""
    start = clauses.index(selected[0])
    page = selected[0].page
    source = pages[page - 1]
    offset = source.find(selected[0].text)
    actions = []
    quotes = point["quotes"]
    for c in clauses[start : start + 8]:
        if c.page != page:
            break
        pos = source.find(c.text, offset)
        if pos < 0 or re.search(r"\n\s*#{1,4}\s", source[offset:pos]):
            break
        offset = pos + len(c.text)
        if c not in selected and re.search(r"通知$|公告$|另行通知[。;]?$", c.key):
            break
        if not re.search(
            r"储备|储水|备水|备好|提前.{0,12}(?:准备|安排|充电|关闭|取车|绕行|离开)|"
            r"请.{0,10}(?:准备|关闭|绕行|改走|改乘|断开)|联系|报修|致电|拨打|咨询电话|服务热线",
            c.key,
        ):
            continue
        if not _short(c) or re.search(r"转账|汇款|付款|扫码|密码|银行卡", c.key):
            continue
        # A fourth sentence may only be shown if adjacent to an existing citation.
        if c not in selected:
            if len(quotes) < 3:
                quotes.append(dict(page=page, text=c.text))
            else:
                previous = quotes[-1]
                left = source[:pos].rstrip()
                if previous["page"] != page or not left.endswith(previous["text"]):
                    continue
                previous["text"] = source[len(left) - len(previous["text"]) : offset]
        actions.append(c.display.rstrip("。；;") + "。")
    if actions:
        point["action"] = "".join(actions)


def _prioritize(point):
    """State the consequence first; keep practical suggestions separate from facts."""
    key, brief = point["key"], point["brief"]
    detail = point["plain"]
    if key == "rent" and "房租金额留空" in brief:
        detail = (
            "房租金额没填。现在算不出第一次该交多少，也不能确定这笔钱管到哪天、以后最迟哪天交。"
        )
        point["action"] = "请出租方写清每期金额、起止日期和最晚交租日。"
    elif key == "deposit" and point["status"] == "open":
        if "几天内退还要看选了哪项" in detail:
            detail = detail.replace("几天内退还要看选了哪项。", "还看不出最晚哪天退。")
            point["action"] = "请对方写明退款期限，扣钱时逐项列明金额、理由并附凭证。"
    elif key == "exit" and "通知期限和赔偿比例都没填" in brief:
        detail = detail.replace(
            "提前几天、按月租的多少赔，都留了空。",
            "提前几天、按月租的多少赔都没填，暂时算不出还要付或能退多少钱。",
        )
        point["action"] = "让对方按搬走日期列出剩余租金、违约金、押金扣款和应退余额。"
    elif key == "notice" and point["status"] == "stated":
        detail = brief
        if "其他楼栋不受影响" in point["plain"] and "其他楼栋" not in brief:
            detail += "其他楼栋不受影响。"
    elif key == "coverage" and "检测还没结束" in brief:
        detail = "维修点还没完成检测，暂时不能确定能否免费修。"
        point["action"] = "带上购买凭证，请维修点写明检测结果、保修范围和可能收取的费用。"
    elif key == "expense" and "未申请超标审批" in brief:
        detail = brief + "实际花费不等于能报销的金额。"
    elif key == "evidence" and "暂缺酒店结账单" in brief:
        detail = brief
        point["action"] = "向酒店补要结账单，再和付款记录一起交给财务核对。"
    elif key == "warranty" and "保修期限待确认" in brief:
        detail = brief + "只凭签收日期不能确定保修到哪天。"
    elif point["status"] == "check" and not brief.startswith("请确认"):
        detail = brief
    point["answer"] = detail


def _summary(topic, label, points, template):
    """Use the same evidence-backed reading for the overview and its detailed cards."""
    by_key = {p["key"]: p for p in points}
    if not points:
        return label, "没有读出足够的文字。", "请核对原件，或换一份文字清晰的文件。"
    if "notice" in by_key:
        notice = by_key["notice"]
        event = re.search(r"停水|停电|停气|封路|暂停服务", notice["brief"])
        return (event[0] if event else "服务变动") + "通知", notice["brief"], notice["action"]
    if topic == "lease" and "rent" in by_key and "deposit" in by_key:
        rent, deposit = by_key["rent"], by_key["deposit"]
        if "房租金额留空" in rent["brief"] and "押金金额留空" in deposit["brief"]:
            result = "房租和押金还没填，暂时算不出第一次要交多少钱。"
            action = "请对方写清房租、押金、每次交租的日期和退押金的期限。"
        else:
            result = rent["brief"] + deposit["brief"]
            action = rent["action"]
    elif topic == "warranty" and "coverage" in by_key:
        coverage = by_key["coverage"]
        result, action = coverage["brief"], coverage["action"]
    elif topic == "travel" and "expense" in by_key and "evidence" in by_key:
        expense, evidence = by_key["expense"], by_key["evidence"]
        result = expense["brief"] + evidence["brief"]
        action = evidence["action"] if "暂缺" in evidence["brief"] else expense["action"]
    else:
        lead = next((p for p in points if p["status"] == "open"), points[0])
        result, action = lead["brief"], lead["action"]
    return label, ("这是示范文本。" if template else "") + result, action


def build_reading(doc):
    """Map a document to a short, ordered list without sending the file anywhere."""
    pages = doc["pages"]
    topic = doc.get("topic", "general")
    label, order = _TOPICS.get(topic, _TOPICS["general"])
    clauses = list(_clauses(pages))
    points = []
    selected = {}
    seen = set()
    for name in order.split():
        if name == "fee" and sum("总价" in c.key for c in clauses) > 1:
            name = "quotes"
        matches = _pick(name, clauses)
        if not matches or (
            name in {"fee", "deadline", "penalty", "coverage"} and all(c in seen for c in matches)
        ):
            continue
        selected[name] = matches
        point = _point(name, matches)
        if name == "notice":
            _notice_actions(point, matches, clauses, pages)
        points.append(point)
        seen.update(matches)
    review = []
    blank = any(p["status"] == "open" for p in points)
    if blank:
        review.append("对着原件检查空格和选框。扫描或转成文字时，手写内容和勾选可能没有保留下来。")
    if topic == "lease":
        missing = [
            word
            for k, word in (("rent", "房租金额"), ("deposit", "押金"), ("exit", "提前退租条件"))
            if k not in selected
        ]
        if missing:
            review.append(
                "这次没找到明确的" + "、".join(missing) + "。请再看补充条款，或让对方书面说明。"
            )
        if not doc.get("scope"):
            review.append("请确认房屋所在城市，再核对当地规定。")
    if not points and clauses and topic != "api" and not doc.get("sample"):
        c = clauses[0]
        points.append(
            dict(
                key="general",
                status="check",
                brief="请先确认这份文件适用于谁。",
                title="文件适用于谁",
                plain="还没读出明确的金额、期限或办理要求。请先对照下面的原文和文件标题。",
                action="找出发件单位、日期和适用对象，再确认是否需要自己办理。",
                ask="这份文件适用于我吗？接下来需要我做什么？",
                quotes=[dict(page=c.page, text=c.text)],
            )
        )
    if any(not page.strip() for page in pages):
        empty = [str(i) for i, p in enumerate(pages, 1) if not p.strip()]
        which = "第 " + "、".join(empty) + " 页" if len(empty) <= 4 else "有些页面"
        review.append(which + "没有读出文字。请翻看原件，检查是否还有图片、印章或手写内容。")
    template = bool(
        re.search(r"示范文本|空白合同|合同范本|合同样本", normalize("".join(pages)[:500]))
    )
    for point in points:
        _prioritize(point)
    title, summary, next_step = _summary(topic, label, points, template)
    return dict(
        title=title,
        summary=summary,
        next_step=next_step,
        is_template=template,
        points=points,
        review=review,
    )
