"""示例订单库的表结构和数据。修改后要删除 data/orders.db，下次运行时会重新生成。"""

SCHEMA = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price INTEGER NOT NULL -- 当前标价，单位：元，可能和下单时的成交价不同
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    created_at TEXT NOT NULL, -- 下单时间，格式 YYYY-MM-DD HH:MM
    status TEXT NOT NULL, -- paid 已支付, pending 待支付, cancelled 已取消, refunded 已退款。销售额只统计 paid
    amount INTEGER NOT NULL -- 整个订单的金额，单位：元
);
CREATE TABLE order_items (
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price INTEGER NOT NULL, -- 下单时的成交单价，单位：元
    PRIMARY KEY (order_id, product_id)
);
"""

# (id, 姓名, 城市)
CUSTOMERS = [
    (1, "张三", "北京"),
    (2, "李四", "上海"),
    (3, "王五", "广州"),
    (4, "赵六", "深圳"),
    (5, "孙七", "北京"),
    (6, "周八", "上海"),
    (7, "吴九", "杭州"),
    (8, "郑十", "成都"),
    (9, "陈晨", "北京"),
    (10, "林琳", "深圳"),
]

# (id, 名称, 分类, 当前标价)
PRODUCTS = [
    (1, "机械键盘", "外设", 300),
    (2, "无线鼠标", "外设", 100),
    (3, "显示器", "显示设备", 1200),
    (4, "USB数据线", "配件", 20),
    (5, "笔记本支架", "配件", 80),
    (6, "降噪耳机", "音频", 600),
    (7, "摄像头", "外设", 200),
]

# (id, 客户 id, 下单时间, 状态, [(商品 id, 数量, 成交单价), ...])
ORDERS = [
    (1, 1, "2026-10-03 10:20", "paid", [(1, 1, 300), (2, 1, 100)]),
    (2, 2, "2026-10-05 14:05", "paid", [(3, 1, 1200)]),
    (3, 3, "2026-10-08 09:30", "cancelled", [(6, 1, 600)]),
    (4, 1, "2026-10-15 20:10", "paid", [(4, 3, 20)]),
    (5, 4, "2026-10-20 11:45", "paid", [(2, 2, 100), (5, 1, 80)]),
    (6, 5, "2026-10-28 16:00", "refunded", [(3, 1, 1200)]),
    (7, 2, "2026-11-01 08:15", "paid", [(4, 5, 20)]),
    (8, 6, "2026-11-03 13:25", "paid", [(6, 1, 600), (4, 2, 20)]),
    (9, 3, "2026-11-11 00:05", "paid", [(1, 2, 240)]),
    (10, 1, "2026-11-11 00:12", "paid", [(6, 1, 480)]),
    (11, 4, "2026-11-11 09:40", "paid", [(3, 1, 960), (4, 1, 20)]),
    (12, 7, "2026-11-11 22:30", "cancelled", [(1, 1, 240)]),
    (13, 5, "2026-11-15 17:20", "paid", [(2, 1, 100)]),
    (14, 2, "2026-11-20 12:00", "pending", [(6, 1, 600)]),
    (15, 6, "2026-11-30 21:40", "paid", [(5, 2, 80)]),
    (16, 1, "2026-12-01 10:00", "paid", [(3, 1, 1200)]),
    (17, 3, "2026-12-05 15:35", "paid", [(4, 10, 20)]),
    (18, 4, "2026-12-12 00:20", "refunded", [(1, 1, 300)]),
    (19, 2, "2026-12-12 10:50", "paid", [(1, 1, 300), (2, 1, 100), (4, 2, 20)]),
    (20, 5, "2026-12-18 19:05", "paid", [(6, 1, 600)]),
    (21, 6, "2026-12-24 20:30", "pending", [(3, 1, 1200)]),
    (22, 8, "2026-12-25 11:11", "cancelled", [(2, 1, 100)]),
    (23, 1, "2026-12-28 09:00", "paid", [(5, 1, 80), (4, 1, 20)]),
    (24, 3, "2026-12-31 18:30", "paid", [(2, 3, 100)]),
]
