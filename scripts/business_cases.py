"""Fixed business rules. Each fixture has a legacy expression and four independently specified I/O pairs."""

INT = {"type": "integer"}
STR = {"type": "string"}
NUM = {"type": "number"}


def obj(**fields):
    return {"type": "object", "properties": fields, "additionalProperties": False}


def rows(**fields):
    return {"type": "array", "items": obj(**fields)}


def array(item):
    return {"type": "array", "items": item}


# Single parameter x. The production service only receives the known example and calls on the failure.
# The two final examples are scored in the benchmark process after promotion.
DEV = [
    ("invoice_alloc", "合并付款，返回发票列表 x 中所有未结金额之和，空列表返回 0", array(INT),
     "x[0] + x[1]", ([12], 12), ([250, 250], 500), ([], 0), ([5, 7, 8], 20)),
    ("cart_net", "购物车 x 每行 qty 件，单价 cents 分，减整行可选减免 off 分，单行最低 0，返回合计整数分",
     rows(qty=INT, cents=INT, off=INT), "sum(max(0,r['qty']*r['cents']-r['off']) for r in x)",
     ([{"qty": 2, "cents": 90}], 180), ([{"qty": 1, "cents": 50, "off": 5}], 45),
     ([{"qty": 2, "cents": 13, "off": 30}, {"qty": 1, "cents": 7}], 7), ([], 0)),
    ("reconcile_qty", "盘点对象 x 中 counted 缺失则沿用 book。返回实盘减账面整数差值，实盘零有效",
     obj(book=INT, counted=INT), "x['counted']-x['book']",
     ({"book": 20}, 0), ({"book": 50, "counted": 25}, -25),
     ({"book": 13, "counted": 0}, -13), ({"book": 1, "counted": 8}, 7)),
    ("voucher_line", "订单 x 包含单价分 cents、数量 qty 和可选整行折扣百分比 pct（缺省0），返回折扣金额分，四舍五入",
     obj(cents=INT, qty=INT, pct=INT), "(x['cents']*x['qty']*x['pct']+50)//100",
     ({"cents": 200, "qty": 3}, 0), ({"cents": 960, "qty": 7, "pct": 3}, 202),
     ({"cents": 15, "qty": 1, "pct": 10}, 2), ({"cents": 99, "qty": 2, "pct": 100}, 198)),
    ("sku_labels", "按原顺序返回 SKU 字符串列表 x 去掉首尾空格、转大写、去空去重后的列表", array(STR),
     "[x[0].strip().upper(),x[1].strip().upper()]", ([" Ab "], ["AB"]), (["b", "a"], ["B", "A"]),
     (["ax", "AX", "  ", "Y"], ["AX", "Y"]), ([], [])),
    ("basket_min", "从非负报价 x 中选最小值，空列表表示无报价，返回 null", array(INT),
     "min(x)", ([], None), ([24, 12], 12), ([9, 0, 4], 0), ([7], 7)),
    ("delivery_ref", "物流单号 x 格式为承运商:单号，取首个冒号后的完整内容。无冒号则原样返回",
     STR, "x.split(':',1)[1]", ("AA-19", "AA-19"), ("A:56", "56"), ("X:A:1", "A:1"), ("Y:", "")),
    ("open_count", "返回工单列表 x 未关闭的数量。每行 closed 为布尔值，缺省表示未关闭",
     rows(closed={"type": "boolean"}), "sum(1 for r in x if not r['closed'])",
     ([{}, {"closed": True}], 1), ([{"closed": False}], 1), ([], 0), ([{}, {}, {"closed": False}], 3)),
    ("lead_rate", "x 中 won 是成交数、total 是线索总数。返回成交百分比向下取整的整数，分母为零返回0",
     obj(won=INT, total=INT), "100*x['won']//x['total']", ({"won": 0, "total": 0}, 0),
     ({"won": 1, "total": 3}, 33), ({"won": 2, "total": 3}, 66), ({"won": 7, "total": 7}, 100)),
    ("warehouse_total", "各仓可用库存为 stock 减可选 reserved（缺省0），每仓最低为0，返回 x 各仓可用库存之和",
     rows(stock=INT, reserved=INT), "sum(max(0,r['stock']-r['reserved']) for r in x)",
     ([{"stock": 9}, {"stock": 2, "reserved": 3}], 9), ([{"stock": 11, "reserved": 2}], 9),
     ([{"stock": 0, "reserved": 3}, {"stock": 4}], 4), ([], 0)),
    ("invoice_import", "发票行金额字符串 x 可含英文千分位逗号和首尾空格，去除后返回整数，空串返回0",
     STR, "int(x)", ("1,200", 1200), ("45", 45), ("", 0), (" 12,345 ", 12345)),
    ("tier_label", "会员分级，整数积分 x 小于100返回字符串 basic，100至499为 plus，500及以上为 pro",
     INT, "['basic','plus','plus','plus','plus','pro'][x//100]",
     (780, "pro"), (120, "plus"), (99, "basic"), (500, "pro")),
    ("event_duration", "工时字符串 x 为 H:MM 或纯整数分钟，返回总分钟数",
     STR, "int(x.split(':')[0])*60+int(x.split(':')[1])",
     ("45", 45), ("1:40", 100), ("2:01", 121), ("0", 0)),
    ("reorder_units", "补货记录 x：低于 min 时补至 target，返回补货数。available 缺失按0处理，否则不补货时返回0",
     obj(min=INT, target=INT, available=INT), "x['target']-x['available'] if x['available']<x['min'] else 0",
     ({"min": 2, "target": 10}, 10), ({"min": 5, "target": 20, "available": 3}, 17),
     ({"min": 5, "target": 20, "available": 5}, 0), ({"min": 3, "target": 6, "available": 9}, 0)),
    ("order_channels", "按出现顺序返回订单列表 x 中唯一的渠道编号 channel，缺少该字段则跳过",
     rows(channel=INT), "list(dict.fromkeys(r['channel'] for r in x))",
     ([{"channel": 7}, {}], [7]), ([{"channel": 3}], [3]), ([{"channel": 0}, {"channel": 0}], [0]), ([{}], [])),
    ("sku_suffix", "产品规格 x 按最后一个斜杠拆分，返回末段字符串。无斜杠时返回整个字符串",
     STR, "x.rsplit('/',1)[1]", ("Small", "Small"), ("P/Red", "Red"), ("a/b/c", "c"), ("", "")),
]
