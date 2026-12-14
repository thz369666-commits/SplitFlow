# SplitFlow 2.0 · PDF 拆分工具

**Windows 64 位便携版 · 自动拆分与自定义拆分**

**2.0 默认使用简体中文。** 右上角可切换到 English，下次启动会记住你的选择。拆分和对比运行期间，语言选择会暂时锁定。

## 中文快速上手

1. 完整解压下载的 ZIP，双击 `SplitFlow.exe`。请保留同目录的 `_internal` 文件夹。
2. 点击 **选择 PDF 文件**。默认进入 **自动拆分**，可按大小或页数拆分。要自己指定每份的首尾页，请切换到 **自定义拆分**。
3. 检查输出文件夹，点击 **拆分 PDF**。切换模式时会保留源文件、自动参数和自定义页码。

### 自定义拆分

右侧可连续滚动预览原文件，底部可翻页或跳到指定页。左侧每一行生成一份 PDF，输入首尾页时预览会跳到对应页面。首尾页均包含在内。

每份文件的大小显示在页数旁。调整页码后，程序在内存中生成这份 PDF 并更新大小。鼠标悬停可查看精确字节数。拆分完成后显示实际写入的大小。

例如打开 `讲义.pdf` 后，将第一份改为第 1 到 5 页，再点击 **增加拆分文件**，第二份会从第 6 页开始。可以把第二份改成第 3 到 8 页。这样会得到 `讲义-part01.pdf` 和 `讲义-part02.pdf`，两份中都包含第 3 到 5 页。进度和页面校验按实际输出的 11 页计算。没有选择的页不会导出。若上一份已到末页，新增行留空，等待填写。用 × 可移除多余的行。

默认在输出位置新建独立文件夹。取消勾选后直接保存到所选位置。重名的文件和文件夹会自动追加 ` (2)`、` (3)` 等编号，已有内容不会被替换。完成后可点击 **打开输出文件夹** 查看结果。

### 自动拆分

顶部进度条显示已处理页数、总页数和百分比。写入结束后，程序会重新打开文件校验页面。进度达到 100% 表示任务结束，是否有文件超限请查看结果表。

| 拆分算法 | 适用情况 |
| --- | --- |
| 按大小拆分（逐页实测） | 每份有大小上限。逐页测量实际大小，优先保证文件达标。 |
| 固定页数 | 需要每份页数一致。最后一份可能较少，文件大小不限。 |
| 平均大小估算 | 根据平均每页大小估算每份页数，个别文件可能超限。 |

如果网站要求每个附件不超过 2 MB，选择 **按大小拆分（逐页实测）**，把上限设为 **2 MB**，再点击 **拆分 PDF**。程序会按原顺序保留所有页面，并显示每个文件的实际大小。整个过程在本机完成，PDF 不会上传到服务器。

如果某一页单独保存后仍然超限，程序会保留该页并标记 **超限**。这时可以先压缩该页，或调高上限后重试。

在 **算法对比** 中设置统一的评估上限，点击 **开始对比**。图表和 CSV 的表头、状态等随界面语言切换。需要沿用原来的英文字段时，请先切换到 English 再导出。命令行参数与 1.0 相同。

## English

SplitFlow 2.0 opens in Simplified Chinese by default. Select **English** in the upper-right corner to switch languages. Your choice is saved for the next launch.

Choose **Custom split** to preview the PDF and set one inclusive page range per output. Click **Add output file** to add ranges. You can repeat pages or leave pages out. Each range produces a file named `name-part01.pdf`, `name-part02.pdf` and so on. The progress bar and verification count repeated pages each time they appear. A separate folder is created by default. Collisions are resolved by numbering new files and folders.

Each custom range shows its output size next to the page count. Editing the range measures the PDF in memory. Hover over the size for the exact byte count. After splitting, the size reflects the saved file.

The progress bar tracks processed pages and shows when verification starts. Check the results table for oversized files once the run finishes.

SplitFlow splits a PDF into smaller files on Windows. It works offline and keeps pages in their original order. Use **Split by size (measured)** when an upload form limits the size of each attachment.

## Windows 下载与运行 · Windows download

1. Locate the **SplitFlow-win64.zip** portable build.
2. Extract the entire ZIP. Keep the `_internal` folder beside `SplitFlow.exe`.
3. Open **SplitFlow.exe**. The portable build includes Python and its dependencies.

## Choose a split method

| Method | Setting | How it works |
| --- | --- | --- |
| **Split by size (measured)** | Maximum file size | Measures each candidate PDF in memory and saves the last version that fits. |
| **Fixed-page** | Pages per file | Starts a new file after the chosen number of pages. File sizes vary. |
| **Average-size estimate** | Target file size | Estimates a page count using the original file's average bytes per page. Individual files may exceed the target. |

For a 2 MB attachment limit, select **Split by size (measured)**, enter **2 MB**, choose an output folder and click **Split PDF**. The results show page ranges, actual sizes and the page integrity check. SplitFlow uses 1 MB = 1,024 KB.

If a single page exceeds the limit, SplitFlow writes it separately and flags the run as unsuccessful. Increase the limit or reduce that page's size before retrying.

The **Algorithm comparison** tab evaluates all three methods against one size limit. You can export results as CSV and charts as PNG.

## Run from source

Install Python 3.10 or later with the Windows Python launcher. Run these scripts from the project directory. The first step downloads dependencies into a local virtual environment.

```bat
setup_env.bat
run_app.bat
```

Run `run_tests.bat` to test the splitting core and bilingual interface. The tests generate their own PDFs.

### Command line

After setup, open Command Prompt in the project directory and replace `input.pdf` with your file path.

```bat
set "PYTHONPATH=src"
.venv\Scripts\python.exe -m pdfsplit.cli split input.pdf --limit 2MB --out parts
.venv\Scripts\python.exe -m pdfsplit.cli compare input.pdf --limit 2MB --fixed-pages 10 --out comparison
```

### Build the portable Windows app

```bat
.venv\Scripts\python.exe -m pip install pyinstaller
packaging\build_exe.bat
```

The build writes `dist\SplitFlow-win64.zip`.
