"""Simplified Chinese UI and export labels. The core API stays language-neutral."""
from __future__ import annotations

from ..core.export import PART_COLUMNS, SUMMARY_COLUMNS, part_rows, summary_rows, write_csv
from ..core.models import SplitResult, SplitStatus, format_bytes

ALGORITHMS = {"fixed": "固定页数", "average": "平均大小估算", "adaptive": "按大小拆分（逐页实测）", "custom": "自定义拆分"}
METHODS = {"marker": "页面标记", "content-hash": "内容哈希", "none": "未校验"}
STATUS = {"ok": "完成", "oversize_parts": "部分超限", "unsplittable": "单页超限",
          "integrity_failed": "页面校验失败", "error": "出错"}
HINTS = {
    "fixed": "每份按指定页数拆分，最后一份可能较少。此模式不限制文件大小。",
    "average": "根据原文件的平均每页大小估算每份页数，部分文件可能超限。",
    "adaptive": "逐页测量实际文件大小，保留上限内能放下的页面。单页超限时会单独保存并标记。",
}
CRITERIA = ("达标率是未超限的文件占比。三种算法共用上方的评估上限。固定页数使用左侧设置，另外两种方法分别按平均大小估算和逐页实测。")
ZH = {
    "Auto split": "自动拆分", "Custom split": "自定义拆分",
    "Create a separate folder": "自动创建独立文件夹",
    "Please specify the pages for each file.": "请填写每份文件的页码。",
    "Invalid page range.": "页码范围无效。",
    "Existing names will be numbered automatically.": "如有重名，将自动编号，不覆盖原文件。",
    "Split by page count or file size while keeping every page in order": "按文件大小或页数拆分 PDF，保留原始页序",
    "Source PDF": "源文件", "Choose PDF file…": "选择 PDF 文件…", "No file loaded": "尚未选择文件",
    "Split settings": "拆分设置", "Max file size": "每份大小上限", "Algorithm": "拆分算法",
    "Pages per file": "每份页数", "Used by the Fixed-page algorithm only.": "仅用于固定页数模式。",
    "Fixed-page uses Pages per file.": "请在下方设置每份页数。",
    "Output folder": "输出文件夹", "Browse": "浏览", "Run": "执行拆分",
    "Split PDF": "拆分 PDF", "Load a PDF to begin.": "请先选择 PDF 文件。",
    "Split result": "拆分结果", "Algorithm comparison": "算法对比", "Activity log": "操作日志",
    "Files written by the selected algorithm": "本次拆分生成的文件", "Export CSV": "导出 CSV",
    "Open output folder": "打开输出文件夹", "Output files": "输出文件数",
    "Files within limit": "达标文件数", "Runtime": "耗时", "Page integrity": "页面完整性",
    "File": "文件名", "Pages": "页码", "Size": "大小", "Limit": "上限", "Usage": "上限使用率",
    "Status": "状态", "Files": "文件数", "Over limit": "超限", "Compliance": "达标率",
    "Mean limit use": "平均使用率", "Run comparison": "开始对比", "Save charts (PNG)": "保存图表 (PNG)",
    "Size limit": "评估上限",
    "Load a PDF, set the selected algorithm's parameter and press “Split PDF”.": "选择 PDF 文件，设置拆分参数，然后点击“拆分 PDF”。",
    "Press “Split PDF” to run the selected algorithm.": "设置好参数后，点击“拆分 PDF”。",
    "&File": "文件(&F)", "&Open PDF…": "打开 PDF(&O)…", "E&xit": "退出(&X)",
    "&Help": "帮助(&H)", "&About": "关于(&A)", "Choose a PDF file": "选择 PDF 文件",
    "PDF files (*.pdf);;All files (*)": "PDF 文件 (*.pdf);;所有文件 (*)",
    "Ready to split.": "可以开始拆分。", "Choose an output folder": "选择输出文件夹",
    "Please choose an output folder.": "请选择输出文件夹。", "Splitting…": "正在拆分…",
    "Working…": "正在处理…", "Failed.": "处理失败。", "OK": "达标", "OVER LIMIT": "超限",
    "Written": "已保存", "PDF files written": "已保存的 PDF 文件",
    "Run uses a fixed page count": "按固定页数拆分", "n/a": "未校验", "Verified": "通过",
    "Failed": "失败", "Running all three algorithms…": "正在对比三种算法…",
    "Complete": "完成", "Page too large": "单页超限", "Page check failed": "页面校验失败",
    "Error": "出错", "Comparison finished.": "对比完成。",
    "Save split data as CSV": "保存拆分明细", "CSV files (*.csv)": "CSV 文件 (*.csv)",
    "Cannot write CSV": "无法保存 CSV", "Save comparison as CSV": "保存算法对比结果",
    "Save charts as PNG": "保存图表", "PNG images (*.png)": "PNG 图片 (*.png)",
    "Cannot write image": "无法保存图片", "Folder missing": "文件夹不存在",
    "Cannot open folder": "无法打开文件夹", "Something went wrong": "处理失败",
    "Invalid parameter": "参数无效", "Cannot open file": "无法打开文件",
    "Damaged or unreadable PDF": "PDF 已损坏或无法读取", "Password protected PDF": "PDF 受密码保护",
    "PDF has no pages": "PDF 内容为空", "Cannot write output files": "无法写入输出文件",
    "Unexpected error": "意外错误", "The size limit must be a whole number of bytes.": "大小上限必须是整数个字节。",
    "The size limit is unrealistically large (over 4 GB).": "大小上限不能超过 4 GB。",
    "Pages per file must be at least 1.": "每份至少需要 1 页。",
}


def error_text(message: str) -> str:
    if message in ZH:
        return ZH[message]
    if message.startswith("The size limit must be at least"):
        return "文件大小上限不能小于 1 KB。"
    if message.endswith("is password protected. Please remove the password and try again."):
        return "此 PDF 需要密码才能打开。请先解除密码保护，再重新选择文件。"
    if message.endswith(" contains no pages."):
        return "此 PDF 不包含任何页面，请选择其他文件。"
    for prefix, label in (
        ("File not found: ", "找不到文件"), ("Expected a PDF file but got a folder: ", "请选择文件而非文件夹"),
        ("Not a PDF file: ", "请选择 PDF 文件"), ("The file is empty: ", "文件内容为空"),
        ("Cannot create the output folder: ", "无法创建输出文件夹"),
        ("Cannot read the pages of ", "无法读取页面"), ("Cannot parse ", "无法解析文件"),
        ("Cannot write ", "无法写入文件"), ("Unknown splitting strategy: ", "未知拆分算法"),
    ):
        if message.startswith(prefix):
            return label + "　" + message[len(prefix):]
    if " was written with " in message:
        return "写入文件的大小与测量结果不一致，请检查磁盘并重试。"
    return "处理时发生错误。\n" + message


def describe(result: SplitResult) -> str:
    count = result.output_count
    if result.status == SplitStatus.UNSPLITTABLE:
        pages = "、".join(map(str, result.unsplittable_pages[:8]))
        if len(result.unsplittable_pages) > 8:
            pages += "…"
        return f"第 {pages} 页单独保存后仍超限。已保留这些页面，请提高大小上限或先压缩超限页面。"
    if result.status == SplitStatus.INTEGRITY_FAILED:
        return "页面校验失败，可能有页面缺失、重复或顺序错误。请检查输出文件。"
    if result.status == SplitStatus.OVERSIZE_PARTS:
        largest = max(result.parts, key=lambda part: part.size_bytes)
        return (f"{count} 份中有 {result.oversize_count} 份超限，最大为 {format_bytes(largest.size_bytes)}。"
                "建议改用“按大小拆分（逐页实测）”。")
    if result.status == SplitStatus.ERROR:
        return error_text(" ".join(result.messages))
    if result.strategy == "custom":
        return f"已按所选页码生成 {count} 份 PDF，页面校验通过。"
    note = f"，每份均未超过 {format_bytes(result.limit_bytes)}" if result.limit_bytes else ""
    return f"已生成 {count} 份 PDF{note}。所有页面均已按原顺序保留。"


def summary(result: SplitResult) -> str:
    extra = f"，{result.oversize_count} 份超限" if result.limit_bytes is not None else ""
    return (f"{ALGORITHMS[result.strategy]} · {STATUS[result.status.value]} · "
            f"共 {result.output_count} 份{extra} · 耗时 {result.elapsed_seconds:.2f} 秒")


COLUMNS = {
    "strategy": "算法", "source_file": "源文件", "limit_bytes": "大小上限（字节）",
    "part_index": "序号", "file_name": "文件名", "first_page": "起始页", "last_page": "结束页",
    "page_count": "页数", "size_bytes": "文件大小（字节）", "within_limit": "是否达标",
    "utilization": "上限使用率", "elapsed_seconds": "耗时（秒）", "status": "任务状态",
    "output_files": "输出文件数", "oversize_files": "超限文件数", "compliance_rate": "达标率",
    "mean_utilization": "平均上限使用率", "pages_found": "实际页数", "order_preserved": "页序正确",
    "identity_preserved": "页面一致", "identity_method": "校验方法", "valid": "结果有效",
    "comparable": "可比较文件数",
}


def export_zh(path, results, *, comparison=False):
    columns, rows = ((SUMMARY_COLUMNS, summary_rows(results)) if comparison
                     else (PART_COLUMNS, part_rows(results)))
    labels = {"strategy": ALGORITHMS, "status": STATUS, "identity_method": METHODS}
    for key in ("within_limit", "order_preserved", "identity_preserved", "valid", "comparable"):
        labels[key] = {"yes": "是", "no": "否"}
    translated = [
        {COLUMNS[k]: labels.get(k, {}).get(v, v) for k, v in row.items()}
        for row in rows
    ]
    return write_csv(path, translated, [COLUMNS[key] for key in columns])

