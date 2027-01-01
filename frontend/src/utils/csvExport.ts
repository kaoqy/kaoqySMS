/**
 * 纯前端 CSV 导出：只导出页面上已加载/已显示的数据，不发请求、不发明接口。
 * buildCsv 为纯逻辑（tests/sort.test.cjs 覆盖），downloadCsv 才碰 DOM。
 */

export type CsvCell = string | number | boolean | null | undefined

function csvCell(value: CsvCell): string {
  if (value === null || value === undefined) return ''
  let text = String(value)
  // 公式注入防护：字符串以 = + - @ 或制表/回车开头时，Excel/Sheets 会当公式执行。
  // 数字类型不处理，负数金额保持原样。
  if (typeof value === 'string' && /^[=+\-@\t\r]/.test(text)) text = `'${text}`
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** RFC 4180：CRLF 行尾、含逗号/引号/换行的单元格加引号并双写引号。 */
export function buildCsv(headers: readonly string[], rows: readonly (readonly CsvCell[])[]): string {
  const lines = [headers.map(csvCell).join(',')]
  for (const row of rows) lines.push(row.map(csvCell).join(','))
  return lines.join('\r\n')
}

/** 带日期后缀的导出文件名，如 numbers-20270101.csv（本机日期）。 */
export function csvFilename(base: string, now = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${base}-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}.csv`
}

export function downloadCsv(filename: string, headers: readonly string[], rows: readonly (readonly CsvCell[])[]): void {
  // BOM 让 Excel 正确识别 UTF-8 中文；其余工具忽略它。
  const blob = new Blob([`\uFEFF${buildCsv(headers, rows)}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 立即 revoke 在部分浏览器会取消下载，延后一拍再释放。
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
