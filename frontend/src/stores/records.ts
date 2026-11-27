/**
 * 本机单据台账。
 *
 * 后端 46 个接口里只有 4 个查询接口（用户、产品目录、对账结果、审计日志），
 * 挂牌 / 订单 / 合同 / 交付 / 结算 / 分账规则 / 审查单都只有写接口，
 * 没有对应的查询接口，前端无法从服务端拉回历史单据。
 *
 * 这里把本工作台在本机创建过的单据按业务主键登记到 localStorage，
 * 使操作员在同一个浏览器里能看到自己这一轮跑出来的单据与状态流转。
 * 这不是后端的数据来源，仅用于操作留痕与演示。
 */

import { ref, watch } from 'vue'
import { defineStore } from 'pinia'

const STORAGE_KEY = 'decp.localRecords'

export interface LocalRecord {
  /** 业务主键（单号 / 编号），台账内唯一。 */
  id: string
  /** 归属业务域，分组展示用。 */
  domain: string
  /** 展示标题。 */
  title: string
  /** 创建时间戳（毫秒）。 */
  ts: number
  /** 业务状态，展示用。 */
  status?: string
  /** 状态中文名，避免各页面重复映射。 */
  statusLabel?: string
  /** 其余业务字段，页面自行渲染。 */
  [key: string]: unknown
}

function readAll(): Record<string, LocalRecord[]> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Record<string, LocalRecord[]>) : {}
  } catch {
    return {}
  }
}

function writeAll(all: Record<string, LocalRecord[]>): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(all))
  } catch {
    /* 超出配额时忽略，台账只是辅助信息 */
  }
}

export const useRecordsStore = defineStore('records', () => {
  const items = ref<Record<string, LocalRecord[]>>(readAll())

  watch(
    items,
    (v) => {
      writeAll(v)
    },
    { deep: true },
  )

  /** 按业务域取单据列表，最新的在前。 */
  function list(domain: string): LocalRecord[] {
    return items.value[domain] ?? []
  }

  /** 登记一张单据；同主键覆盖（用于状态流转）。 */
  function put(record: LocalRecord): void {
    const domain = record.domain
    const current = items.value[domain] ?? []
    const idx = current.findIndex((r) => r.id === record.id)
    const next = idx >= 0 ? current.map((r, i) => (i === idx ? { ...r, ...record } : r)) : [record, ...current]
    items.value = { ...items.value, [domain]: next }
  }

  /** 就地更新已有单据的状态。 */
  function patch(domain: string, id: string, changes: Partial<LocalRecord>): void {
    const current = items.value[domain] ?? []
    items.value = {
      ...items.value,
      [domain]: current.map((r) => (r.id === id ? { ...r, ...changes } : r)),
    }
  }

  /** 清空某个业务域的台账。 */
  function clear(domain: string): void {
    items.value = { ...items.value, [domain]: [] }
  }

  return { items, list, put, patch, clear }
})
