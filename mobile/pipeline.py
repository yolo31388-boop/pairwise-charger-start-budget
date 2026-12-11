"""充电桩扫码启停会话判定管线（探针口径）。

输入记录是 9 个整数（取值 0–63）的字段序列 ``{"values": [...]}``，
会话类别标签为字段序列之和对标签数取模（``sum(values) % 10``），
与 ``bench/probe.py`` 中的基准判定逐字节一致。

设计要点
--------
- 判定是单条记录的纯函数，不依赖批内其他记录，因此 ``process`` 无状态、
  可独立调用，多次运行结果确定且相同（满足确定性与 reset 隔离用例）。
- 只读输入、不做任何写操作（满足输入不被修改用例）。
- 每次调用仅生成与输入等长的新列表，批结束即可回收，峰值内存不随
  运行次数或种子增长（满足峰值内存与二次运行 1.2× 增长用例）。
- 输出对象只有 dict/list，仅靠引用计数即可回收，不存在引用环；故在
  批处理的紧密循环期间暂停循环垃圾回收，避免 gen0 回收在批次中途触发
  带来的尾延迟抖动，并在结束后恢复调用方原有的 GC 开关状态。
- ``prepare`` / ``reset`` 预留给批级资源；当前无需持有状态，为空操作。
"""

import gc

# 标签类别数，与 probe.PARAMS["labels"] 对齐。
LABEL_COUNT = 10


def prepare(items):
    """批级预处理钩子。

    当前判定可逐条独立完成，无需预分配或缓存任何批内状态，故为空操作，
    以保证 ``process`` 在未调用 ``prepare`` 时也能正确工作。
    """
    return None


def reset():
    """清空批级状态。本实现无状态，因此为空操作且天然具备隔离性。"""
    return None


def process(batch, options=None):
    """对一批充电会话记录做状态判定。

    参数
    ----
    batch: 形如 ``[{"values": [int, ...]}, ...]`` 的记录列表，不会被修改。
    options: 预留参数，当前不影响判定结果。

    返回
    ----
    与输入等长、顺序一致的列表，元素为 ``{"label": int}``，
    标签取值 0–9；空批次返回 ``[]``。
    """
    if not batch:
        return []
    # 局部绑定内建函数，降低逐条循环中的全局/内建查找开销。
    _sum = sum
    mod = LABEL_COUNT
    # 本管线产出的对象均无引用环，循环 GC 在此没有可回收对象；暂停它以
    # 消除批次中途的 gen0 回收抖动，并在 finally 中恢复调用方原状态。
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        return [{"label": _sum(item["values"]) % mod} for item in batch]
    finally:
        if gc_was_enabled:
            gc.enable()
